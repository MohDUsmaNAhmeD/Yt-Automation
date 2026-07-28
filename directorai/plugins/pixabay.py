import logging
from typing import List
import aiohttp
import uuid

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.utils import BaseAPIPlugin
from directorai.infrastructure.config import get_settings

logger = logging.getLogger(__name__)

class PixabayPlugin(BaseAPIPlugin):
    """
    Pixabay Video API integration.
    Rate limit: 100 requests per minute.
    """
    def __init__(self):
        super().__init__(requests_per_minute=100, max_retries=3)
        self.api_key = get_settings().pixabay_api_key
        
    @property
    def source_name(self) -> str:
        return "pixabay"

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        if not self.api_key:
            logger.warning("Pixabay API key missing. Skipping Pixabay search.")
            return []
            
        url = "https://pixabay.com/api/videos/"
        params = {
            "key": self.api_key,
            "q": query.query_text,
            "per_page": 15,
            "video_type": "all",
            "safesearch": "true"
        }
        
        candidates = []
        try:
            async with aiohttp.ClientSession() as session:
                data = await self._fetch_json(session, url, params)
                
            for video in data.get("hits", []):
                # Pixabay groups videos by resolution. Prefer large or medium.
                videos = video.get("videos", {})
                best_file = videos.get("large") or videos.get("medium") or videos.get("small")
                
                if best_file and best_file.get("url"):
                    # Pixabay thumbnail: use the 'picture' field at hit level
                    thumbnail = video.get("picture") or video.get("webformatURL")
                    candidates.append(
                        VideoCandidate(
                            id=str(uuid.uuid4()),
                            query_id=query.id,
                            width=best_file.get("width", 1920),
                            height=best_file.get("height", 1080),
                            source_name=self.source_name,
                            source_id=str(video.get("id")),
                            title=f"Pixabay {video.get('id')} by {video.get('user', 'Unknown')}",
                            url=video.get("pageURL"),
                            download_url=best_file.get("url"),
                            thumbnail_url=thumbnail,
                            duration_seconds=video.get("duration", 0),
                            tags=[t.strip() for t in video.get("tags", "").split(",") if t.strip()]
                        )
                    )
        except Exception as e:
            logger.error(f"Pixabay search failed: {e}")
            
        return candidates
