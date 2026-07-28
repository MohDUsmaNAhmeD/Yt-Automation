import logging
from typing import List
import aiohttp
import uuid

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.utils import BaseAPIPlugin
from directorai.infrastructure.config import get_settings

logger = logging.getLogger(__name__)

class PexelsPlugin(BaseAPIPlugin):
    """
    Pexels Video API integration.
    Rate limit: 200 requests per hour (approx 3 per minute)
    """
    def __init__(self):
        super().__init__(requests_per_minute=200, max_retries=3)
        self.api_key = get_settings().pexels_api_key
        
    @property
    def source_name(self) -> str:
        return "pexels"

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        if not self.api_key:
            logger.warning("Pexels API key missing. Skipping Pexels search.")
            return []
            
        url = "https://api.pexels.com/videos/search"
        params = {
            "query": query.query_text,
            "per_page": 80, # Increased from 15 to get better variety
            "orientation": "landscape"
        }
        headers = {
            "Authorization": self.api_key
        }
        
        candidates = []
        try:
            async with aiohttp.ClientSession() as session:
                data = await self._fetch_json(session, url, params, headers)
                
            for video in data.get("videos", []):
                # Find the best quality video file (prefer HD)
                video_files = video.get("video_files", [])
                best_file = next((f for f in video_files if f.get("quality") == "hd"), None)
                if not best_file and video_files:
                    best_file = video_files[0]
                    
                if best_file:
                    # Use query keywords as tags (Pexels API doesn't expose video tags)
                    candidates.append(
                        VideoCandidate(
                            id=str(uuid.uuid4()),
                            query_id=query.id,
                            width=best_file.get("width", 1920),
                            height=best_file.get("height", 1080),
                            source_name=self.source_name,
                            source_id=str(video.get("id")),
                            title=f"Pexels Video {video.get('id')} by {video.get('user', {}).get('name', 'Unknown')}",
                            url=video.get("url"),
                            download_url=best_file.get("link"),
                            thumbnail_url=video.get("image"),  # Pexels provides a still-frame thumbnail
                            duration_seconds=video.get("duration", 0),
                            tags=list(query.keywords)
                        )
                    )
        except Exception as e:
            logger.error(f"Pexels search failed: {e}")
            
        return candidates
