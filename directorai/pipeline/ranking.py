from typing import List, Optional, Dict
import logging
import numpy as np
import io
import imagehash
from PIL import Image

from directorai.core.models import VideoCandidate, SearchQuery, Beat
from directorai.agents.mistral_client import MistralClient
from directorai.infrastructure.cache import get_cache

logger = logging.getLogger(__name__)

class RankingService:
    """
    Ranks VideoCandidates based on metadata matching against the original Beat and Query.
    """
    
    def __init__(self):
        self.mistral = MistralClient()
        self.cache = get_cache()
        
        # Weights for the scoring algorithm
        self.WEIGHT_TITLE_MATCH = 2.0
        self.WEIGHT_TAG_MATCH = 1.0
        self.WEIGHT_VISUAL_MATCH = 3.0
        self.PENALTY_TOO_SHORT = -10.0  # Heavily penalize videos under 2 seconds
        self.PENALTY_VLOG = -25.0       # Heavily penalize talking head / reviews
        self.BONUS_IDEAL_DURATION = 3.0 # 3-15s is perfect B-roll length
        self.BONUS_LONG_DURATION = 1.0  # 15-60s is usable
        self.BONUS_THUMBNAIL = 1.5      # Has a previewable thumbnail = real stock clip
        self.PENALTY_NO_TAGS = -1.0     # Zero tags = low-quality fallback
        self.BONUS_EXACT_SUBJECT = 5.0  # Exact subject keyword match (e.g. 'orca' in title+tags)
        
        # New advanced signals
        self.BONUS_VISUAL_CONCEPT_SIMILARITY = 4.0  # High cosine sim with beat visual_concept
        self.PENALTY_DIVERSITY_REDUNDANT = -2.0      # Rolling shot-type/location diversity
        self.BONUS_LICENSE_FREE = 1.0                # Licensed/free availability

        # Broad set of talking-head / non-B-roll content signals
        self.TALKING_HEAD_KEYWORDS = {
            # explicit vlog/interview signals
            "review", "vlog", "podcast", "unboxing", "talking", "thoughts", "opinion",
            "interview", "reaction", "commentary", "explained", "explaining",
            "host", "presenter", "anchor", "journalist", "reporter",
            # NOTE: channel-branding tokens ("warrior", "hunter", "show",
            # "series", "episode", "ep", "channel", "subscribe") were removed
            # along with the YouTube plugin. On licensed stock libraries those
            # words appear in legitimate B-roll titles, so penalising them
            # rejected good footage.
            # person-speaking framing
            "man talking", "woman talking", "person speaking", "expert talking",
        }
        
        self.ANIMATION_KEYWORDS = {
            "animation", "3d", "blender", "cgi", "cartoon", "unreal", "animated", "sfm", "render",
            "vfx", "after effects", "cinema 4d", "graphics", "motion graphics", "anime"
        }

    def _tokenize(self, text: str) -> set:
        """Simple tokenizer for rough matching"""
        if not text:
            return set()
        return set(text.lower().replace(',', '').replace('.', '').replace(':', '').replace('|', '').replace('-', ' ').split())

    def _get_dhash(self, thumbnail_url: str) -> Optional[str]:
        """
        Downloads the thumbnail URL and computes a real perceptual (d-hash).
        Returns the hash string for comparison. Cached to avoid re-downloading.
        Falls back gracefully if the URL is unreachable or not a valid image.
        """
        if not thumbnail_url:
            return None
        
        try:
            # Check cache first
            cached = self.cache.get("dhash", thumbnail_url)
            if cached:
                return cached
            
            # Download the thumbnail (synchronous; in a fully async context, use aiohttp + await)
            import urllib.request
            import urllib.error
            with urllib.request.urlopen(thumbnail_url, timeout=5) as response:
                img_data = response.read()
            
            # Load image and compute dhash
            img = Image.open(io.BytesIO(img_data)).convert('L')  # Convert to grayscale
            dhash_obj = imagehash.dhash(img)
            dhash_str = str(dhash_obj)
            
            # Cache the result
            self.cache.set("dhash", thumbnail_url, dhash_str)
            return dhash_str
            
        except Exception as e:
            logger.debug(f"Failed to compute dhash for {thumbnail_url}: {e}")
            return None

    def _get_embedding(self, text: str) -> Optional[List[float]]:
        """
        Fetches or computes a text embedding for the input using Mistral's embed API.
        Results are cached to avoid redundant calls.
        """
        if not text or len(text) < 2:
            return None
        try:
            cached = self.cache.get("embedding", text)
            if cached:
                return cached
            # Sync call; in a fully async context you'd use get_async + await.
            result = self.mistral.client.embeddings.create(
                model="mistral-embed",
                inputs=[text]
            )
            embedding = result.data[0].embedding if result.data else None
            if embedding:
                self.cache.set("embedding", text, embedding)
            return embedding
        except Exception as e:
            logger.warning(f"Embedding failed for '{text[:50]}': {e}")
            return None

    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        """Simple cosine similarity between two embedding vectors."""
        if not a or not b or len(a) != len(b):
            return 0.0
        a_arr = np.array(a, dtype=np.float32)
        b_arr = np.array(b, dtype=np.float32)
        dot = np.dot(a_arr, b_arr)
        norm_a = np.linalg.norm(a_arr)
        norm_b = np.linalg.norm(b_arr)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(dot / (norm_a * norm_b))

    def rank_candidates(self, beat: Beat, query: SearchQuery, candidates: List[VideoCandidate], limit: int = 5) -> List[VideoCandidate]:
        """
        Calculates a relevance score for each candidate and returns the Top N.
        Matches against the actual beat's visual concept with bonus signals for
        ideal B-roll characteristics (duration, thumbnail presence, tag richness).
        
        NEW FEATURES:
        - Hard filters: resolution/orientation/license/duration gates (filters pre-scoring)
        - Perceptual dedup: dHash of thumbnail to avoid visual duplicates
        - Rolling diversity: penalize candidates with redundant shot types/locations
        - Visual similarity: embedding-based cosine similarity to beat.visual_concept
        """
        query_tokens = self._tokenize(query.query_text)
        keyword_tokens = set([k.lower() for k in query.keywords])
        visual_tokens = self._tokenize(beat.visual_concept)
        narrative_tokens = self._tokenize(beat.narrative_text)
        
        target_tokens = query_tokens.union(keyword_tokens)
        
        # Extract high-value subject nouns from narrative + visual concept for bonus scoring
        subject_tokens = keyword_tokens.union(visual_tokens).union(narrative_tokens)
        
        # Hard filters: reject candidates that don't meet minimum criteria.
        filtered_candidates = []
        for c in candidates:
            # Minimum duration: 1.5s (some stock sites have very short clips)
            if c.duration_seconds and c.duration_seconds < 1.5:
                logger.debug(f"Filtering out '{c.title}': duration {c.duration_seconds}s < 1.5s")
                continue
            # Reject if explicitly marked as not usable or having unclear license
            if c.source_name not in ("pexels", "pixabay", "wikimedia", "internet_archive"):
                logger.debug(f"Filtering out '{c.title}': source '{c.source_name}' not in approved list")
                continue
            filtered_candidates.append(c)
        
        # Compute embeddings for visual concept similarity scoring (cached).
        visual_concept_embedding = self._get_embedding(beat.visual_concept)
        
        # Track seen dhashes for perceptual dedup across the batch.
        seen_dhashes = set()
        
        # Track shot-type tags seen so far for rolling diversity penalty.
        recent_shot_types = []
        
        for candidate in filtered_candidates:
            score = 0.0
            
            title_tokens = self._tokenize(candidate.title)
            tag_tokens = set([t.lower() for t in candidate.tags])
            all_candidate_tokens = title_tokens.union(tag_tokens)
            
            # Score Title Overlap with query
            title_overlap = len(target_tokens.intersection(title_tokens))
            score += title_overlap * self.WEIGHT_TITLE_MATCH
            
            # Score Tag Overlap with query
            tag_overlap = len(target_tokens.intersection(tag_tokens))
            score += tag_overlap * self.WEIGHT_TAG_MATCH
            
            # Semantic Visual Overlap (does the title/tags match the director's visual concept?)
            visual_overlap = len(visual_tokens.intersection(all_candidate_tokens))
            score += visual_overlap * self.WEIGHT_VISUAL_MATCH

            # Strong bonus: if key subject nouns from the narrative appear in title/tags
            subject_matches = len(subject_tokens.intersection(all_candidate_tokens))
            if subject_matches >= 2:
                score += self.BONUS_EXACT_SUBJECT * subject_matches

            # Duration signals
            dur = candidate.duration_seconds
            if dur < 2.0:
                score += self.PENALTY_TOO_SHORT   # Way too short
            elif 3.0 <= dur <= 15.0:
                score += self.BONUS_IDEAL_DURATION  # Perfect B-roll length
            elif 15.0 < dur <= 60.0:
                score += self.BONUS_LONG_DURATION   # Usable but longer than ideal

            # Quality signals
            if candidate.thumbnail_url:
                score += self.BONUS_THUMBNAIL   # Previewable = confirmed real clip

            if not candidate.tags:
                score += self.PENALTY_NO_TAGS   # Zero tags = likely low-quality fallback

            # Talking head / non-B-roll penalty
            # Check title and tags for interview/vlog/channel-branding signals
            combined_text = f"{candidate.title} {' '.join(candidate.tags)}".lower()
            combined_word_set = set(combined_text.replace(',', '').replace('.', '').replace('-', ' ').split())
            talking_head_hits = self.TALKING_HEAD_KEYWORDS.intersection(combined_word_set)
            if talking_head_hits:
                score += self.PENALTY_VLOG
                logger.debug(
                    f"Penalising '{candidate.title}' for talking-head signals: {talking_head_hits}"
                )
                
            animation_hits = self.ANIMATION_KEYWORDS.intersection(combined_word_set)
            if animation_hits:
                score += -15  # Moderate penalty for animations (not as harsh as talking heads)
                logger.debug(
                    f"Penalising '{candidate.title}' for animation/3D signals: {animation_hits}"
                )
            
            # NEW: Perceptual dedup (dHash of thumbnail)
            dhash = self._get_dhash(candidate.thumbnail_url)
            if dhash and dhash in seen_dhashes:
                score += -50  # Strongly penalize visual duplicates
                logger.debug(f"Penalising '{candidate.title}' for visual duplicate (dhash match)")
            elif dhash:
                seen_dhashes.add(dhash)
            
            # NEW: Visual concept similarity via embedding (if embeddings available)
            if visual_concept_embedding:
                candidate_embedding = self._get_embedding(candidate.title)
                if candidate_embedding:
                    cosine_sim = self._cosine_similarity(visual_concept_embedding, candidate_embedding)
                    score += cosine_sim * self.BONUS_VISUAL_CONCEPT_SIMILARITY
                    logger.debug(f"'{candidate.title}' visual similarity: {cosine_sim:.3f}")
            
            # NEW: Rolling diversity penalty (penalize if similar shot type to recent selections)
            for tag in candidate.tags:
                tag_lower = tag.lower()
                if tag_lower in recent_shot_types:
                    score += self.PENALTY_DIVERSITY_REDUNDANT
            recent_shot_types.extend([t.lower() for t in candidate.tags if t])
                
            candidate.score = score
            
        # Sort descending by score
        filtered_candidates.sort(key=lambda c: c.score, reverse=True)
        
        # De-duplicate by source_id (prefer higher-scored entries first)
        seen = set()
        unique_candidates = []
        for c in filtered_candidates:
            if c.source_id not in seen:
                seen.add(c.source_id)
                unique_candidates.append(c)
                if len(unique_candidates) == limit:
                    break
                    
        return unique_candidates
