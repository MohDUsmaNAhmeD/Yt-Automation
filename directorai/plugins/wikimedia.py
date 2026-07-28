import logging
import urllib.parse
from typing import List
import aiohttp
import uuid

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.utils import BaseAPIPlugin

logger = logging.getLogger(__name__)

class WikimediaPlugin(BaseAPIPlugin):
    """
    Wikimedia Commons API integration.
    No API key required.
    """
    def __init__(self):
        super().__init__(requests_per_minute=60, max_retries=1)
        
    @property
    def source_name(self) -> str:
        return "wikimedia"

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        url = "https://commons.wikimedia.org/w/api.php"
        
        # Step 1: Search for files
        search_params = {
            "action": "query",
            "format": "json",
            "list": "search",
            "srsearch": f"{query.query_text} filetype:video",
            "srnamespace": "6", # File namespace
            "srlimit": 15
        }
        
        candidates = []
        import socket
        try:
            headers = {"User-Agent": "DirectorAI/1.0 (your-email@example.com)"}
            connector = aiohttp.TCPConnector(family=socket.AF_INET, use_dns_cache=False)
            async with aiohttp.ClientSession(headers=headers, connector=connector) as session:
                search_data = await self._fetch_json(session, url, search_params)
                
                titles = [item["title"] for item in search_data.get("query", {}).get("search", [])]
                if not titles:
                    return []
                    
                # Step 2: Get imageinfo (which contains the actual file URLs for videos)
                info_params = {
                    "action": "query",
                    "format": "json",
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|size",
                    "titles": "|".join(titles)
                }
                
                info_data = await self._fetch_json(session, url, info_params)
                
                pages = info_data.get("query", {}).get("pages", {})
                for page_id, page in pages.items():
                    if page_id == "-1":
                        continue
                        
                    title = page.get("title", "")
                    imageinfo = page.get("imageinfo", [])
                    if not imageinfo:
                        continue
                        
                    info = imageinfo[0]
                    download_url = info.get("url")
                    if not download_url:
                        continue
                        
                    extmetadata = info.get("extmetadata", {})
                    # Try to parse duration if available, otherwise 0
                    duration_str = extmetadata.get("length", {}).get("value", "0")
                    try:
                        duration = float(duration_str)
                    except ValueError:
                        duration = 0.0
                        
                    # Extract categories as tags
                    tags = []
                    categories_str = extmetadata.get("Categories", {}).get("value", "")
                    if categories_str:
                        tags = [t.strip() for t in categories_str.split("|") if t.strip()]
                        
                    # Build Wikipedia page URL
                    encoded_title = urllib.parse.quote(title.replace(" ", "_"))
                    page_url = f"https://commons.wikimedia.org/wiki/{encoded_title}"
                    
                    candidates.append(
                        VideoCandidate(
                            id=str(uuid.uuid4()),
                            query_id=query.id,
                            width=1920,
                            height=1080,
                            source_name=self.source_name,
                            source_id=page_id,
                            title=title.replace("File:", "").split(".")[0],
                            url=page_url,
                            download_url=download_url,
                            duration_seconds=int(duration),
                            tags=tags
                        )
                    )
        except Exception as e:
            logger.error(f"Wikimedia search failed: {e}")
            
        return candidates
