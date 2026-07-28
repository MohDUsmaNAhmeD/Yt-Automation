import uuid
import asyncio
from typing import List

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.base import ISourcePlugin

class MockSourcePlugin(ISourcePlugin):
    """
    A dummy source plugin for testing the Retrieval & Ranking pipeline 
    without hitting real APIs.
    """
    @property
    def source_name(self) -> str:
        return "mock_source"

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        # Simulate network latency
        await asyncio.sleep(0.5)
        
        # Return 3 fake results for every query
        candidates = []
        for i in range(3):
            candidates.append(
                VideoCandidate(
                    id=str(uuid.uuid4()),
                    source_name=self.source_name,
                    source_id=f"mock_{query.level.value}_{i}",
                    query_id=query.id,
                    title=f"Mock Video {i} for {query.query_text}",
                    description=f"This is a simulated video matching {query.query_text}",
                    url="https://mocksource.local/video",
                    duration_seconds=10.0 + i, # 10, 11, 12 seconds
                    width=1920,
                    height=1080,
                    tags=query.keywords + ["mock", "test"]
                )
            )
        return candidates
