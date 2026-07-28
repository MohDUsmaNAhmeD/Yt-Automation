import logging
import asyncio
from typing import List, Dict

from directorai.core.models import SearchQuery, VideoCandidate, SearchProgressionLevel, Beat
from directorai.plugins.base import PluginManager
from directorai.pipeline.ranking import RankingService

logger = logging.getLogger(__name__)

class RetrievalService:
    """
    Orchestrates progressive search logic. It accumulates candidates across multiple queries
    so the RankingService has a diverse pool of visual matches to score.
    """
    def __init__(self, plugin_manager: PluginManager, ranking_service: RankingService):
        self.plugin_manager = plugin_manager
        self.ranking_service = ranking_service
        self.MIN_CANDIDATES_REQUIRED = 5
        self.GOOD_SCORE_THRESHOLD = 5.0 # Stop searching early only if we find highly relevant candidates

    async def retrieve_and_rank(self, beat: Beat, queries: List[SearchQuery]) -> List[VideoCandidate]:
        """
        Executes queries progressively.
        Order: Exact Brand + Exact Product (concurrent) -> Industry -> Related Concept -> Generic.
        """
        # Sort queries by progression level
        level_order = {
            SearchProgressionLevel.HYPER_SPECIFIC: 1,
            SearchProgressionLevel.PRIMARY_SUBJECT: 2,
            SearchProgressionLevel.SECONDARY_SUBJECT: 3,
            SearchProgressionLevel.THEMATIC_SETTING: 4,
            SearchProgressionLevel.GENERIC_FALLBACK: 5,
        }
        
        sorted_queries = sorted(queries, key=lambda q: level_order[q.level])
        
        all_candidates = []
        
        # Group queries into execution blocks
        # First block: concurrent execution for level 1 (Brand/Product)
        # Remaining blocks: sequential
        i = 0
        while i < len(sorted_queries):
            current_level = level_order[sorted_queries[i].level]
            batch = [q for q in sorted_queries if level_order[q.level] == current_level]
            
            logger.info(f"Executing search batch for level(s): {[q.level.value for q in batch]}")
            
            # Execute batch
            results = await asyncio.gather(*(self.plugin_manager.execute_search(q) for q in batch))
            for new_candidates in results:
                all_candidates.extend(new_candidates)
            
            # Rank what we have so far
            top_candidates = self.ranking_service.rank_candidates(beat, batch[-1], all_candidates, limit=self.MIN_CANDIDATES_REQUIRED)
            
            # Stop early only if we have 5 candidates that exceed a good score threshold
            if len(top_candidates) >= self.MIN_CANDIDATES_REQUIRED:
                if all(c.score >= self.GOOD_SCORE_THRESHOLD for c in top_candidates):
                    logger.info(f"Found highly relevant candidates. Stopping progression early.")
                    return top_candidates
                else:
                    logger.info(f"Candidates found, but scores are low (Top score: {top_candidates[0].score:.1f}). Continuing progression...")
            
            i += len(batch)
                
        # Exhausted all levels, return the best we have
        logger.info(f"Exhausted all search progressions. Ranking from {len(all_candidates)} total pool candidates.")
        fallback_query = sorted_queries[-1]
        return self.ranking_service.rank_candidates(beat, fallback_query, all_candidates, limit=self.MIN_CANDIDATES_REQUIRED)
