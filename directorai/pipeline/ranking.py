from typing import List
import logging

from directorai.core.models import VideoCandidate, SearchQuery, Beat

logger = logging.getLogger(__name__)

class RankingService:
    """
    Ranks VideoCandidates based on metadata matching against the original Beat and Query.
    """
    
    def __init__(self):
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

    def rank_candidates(self, beat: Beat, query: SearchQuery, candidates: List[VideoCandidate], limit: int = 5) -> List[VideoCandidate]:
        """
        Calculates a relevance score for each candidate and returns the Top N.
        Matches against the actual beat's visual concept with bonus signals for
        ideal B-roll characteristics (duration, thumbnail presence, tag richness).
        """
        query_tokens = self._tokenize(query.query_text)
        keyword_tokens = set([k.lower() for k in query.keywords])
        visual_tokens = self._tokenize(beat.visual_concept)
        narrative_tokens = self._tokenize(beat.narrative_text)
        
        target_tokens = query_tokens.union(keyword_tokens)
        
        # Extract high-value subject nouns from narrative + visual concept for bonus scoring
        subject_tokens = keyword_tokens.union(visual_tokens).union(narrative_tokens)
        
        for candidate in candidates:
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
                
            candidate.score = score
            
        # Sort descending by score
        candidates.sort(key=lambda c: c.score, reverse=True)
        
        # De-duplicate by source_id
        seen = set()
        unique_candidates = []
        for c in candidates:
            if c.source_id not in seen:
                seen.add(c.source_id)
                unique_candidates.append(c)
                if len(unique_candidates) == limit:
                    break
                    
        return unique_candidates
