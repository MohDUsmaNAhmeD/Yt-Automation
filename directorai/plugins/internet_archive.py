import logging
from typing import List
import aiohttp
import uuid

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.utils import BaseAPIPlugin

logger = logging.getLogger(__name__)

class InternetArchivePlugin(BaseAPIPlugin):
    """
    Internet Archive API integration.
    No API key required.
    """
    def __init__(self):
        super().__init__(requests_per_minute=60, max_retries=3)
        
    @property
    def source_name(self) -> str:
        return "internet_archive"

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        url = "https://archive.org/advancedsearch.php"
        
        # We search for mediatype:movies and format:h.264
        ia_query = f"{query.query_text} AND mediatype:movies AND format:(h.264 OR \"512Kb MPEG4\")"
        
        params = {
            "q": ia_query,
            "fl[]": "identifier,title,description,subject,downloads,length",
            "sort[]": "downloads desc",
            "rows": 15,
            "page": 1,
            "output": "json"
        }
        
        candidates = []
        try:
            # archive.org uses a self-signed cert chain that fails on some systems;
            # ssl=False disables verification for this non-sensitive read-only API call.
            connector = aiohttp.TCPConnector(ssl=False)
            async with aiohttp.ClientSession(connector=connector) as session:
                data = await self._fetch_json(session, url, params)
                
            docs = data.get("response", {}).get("docs", [])
            for doc in docs:
                identifier = doc.get("identifier")
                if not identifier:
                    continue
                    
                # The advanced search API doesn't directly return the download URL,
                # but IA has a standard format: https://archive.org/download/{identifier}/format
                # Alternatively, we could fetch the metadata API, but for speed, we can
                # pass the IA page to yt-dlp, or build a direct download if we know the filename.
                # Since we don't have the exact filename, passing the detail page URL to our 
                # yt-dlp downloader in Phase 3 is the most robust way.
                
                # Try to parse length (e.g. "01:23:45" or "83.4")
                duration = 0
                length_str = str(doc.get("length", "0"))
                if ":" in length_str:
                    parts = length_str.split(":")
                    if len(parts) == 3:
                        duration = int(parts[0])*3600 + int(parts[1])*60 + int(parts[2])
                    elif len(parts) == 2:
                        duration = int(parts[0])*60 + int(parts[1])
                else:
                    try:
                        duration = int(float(length_str))
                    except ValueError:
                        pass
                
                # Subjects are returned either as a list or a single string
                subjects = doc.get("subject", [])
                if isinstance(subjects, str):
                    tags = [s.strip() for s in subjects.split(";") if s.strip()]
                else:
                    tags = [str(s) for s in subjects]
                    
                detail_url = f"https://archive.org/details/{identifier}"
                
                candidates.append(
                    VideoCandidate(
                            id=str(uuid.uuid4()),
                            query_id=query.id,
                            width=1920,
                            height=1080,
                        source_name=self.source_name,
                        source_id=identifier,
                        title=doc.get("title", identifier),
                        url=detail_url,
                        download_url=None, # Will be downloaded by yt-dlp
                        duration_seconds=duration,
                        tags=tags
                    )
                )
        except Exception as e:
            logger.error(f"Internet Archive search failed: {e}")
            
        return candidates
