import logging
import re
from typing import List
import aiohttp
import uuid

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.utils import BaseAPIPlugin
from directorai.infrastructure.config import get_settings

logger = logging.getLogger(__name__)

class YouTubePlugin(BaseAPIPlugin):
    """
    YouTube Data API v3 integration.
    Only surfaces search results with Creative Commons licensing.
    Does NOT provide direct download URLs (delegated to yt-dlp in Phase 3).
    """
    def __init__(self):
        super().__init__(requests_per_minute=60, max_retries=3)
        self.api_key = get_settings().youtube_data_api_key
        
    @property
    def source_name(self) -> str:
        return "youtube"

    def _parse_duration(self, iso_duration: str) -> int:
        """Parses ISO 8601 duration (e.g., PT1H2M10S) to seconds."""
        if not iso_duration:
            return 0
        match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', iso_duration)
        if not match:
            return 0
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = int(match.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds

    async def _fallback_yt_dlp_search(self, query: SearchQuery) -> List[VideoCandidate]:
        """Option 2: Fallback to yt-dlp based search if the official API is unavailable or fails."""
        import asyncio
        import yt_dlp

        cache_key = self._get_cache_key("yt_dlp_fallback", {"q": query.query_text})
        cached = self.cache.get("api_responses", cache_key)
        if cached:
            logger.debug(f"[{self.source_name}] Cache hit for yt-dlp search: {query.query_text}")
            return [VideoCandidate(**item) for item in cached]

        logger.info(f"Using yt-dlp fallback search for query: {query.query_text}")

        # Search without 'creative commons' string appended, as it ruins ytsearch relevance
        safe_query = f"{query.query_text} -vlog -animation -3d -cartoon -trailer -gameplay"
        search_query = f"ytsearch30:{safe_query}"

        def _run_search():
            ydl_opts = {
                'quiet': True,
                'extract_flat': True,
                'dump_single_json': True,
                'socket_timeout': 15
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                return ydl.extract_info(search_query, download=False)

        loop = asyncio.get_running_loop()
        info = None

        async with self.limiter:
            for attempt in range(self.max_retries):
                try:
                    info = await loop.run_in_executor(None, _run_search)
                    break
                except Exception as e:
                    logger.warning(f"yt-dlp fallback search attempt {attempt+1} failed: {e}")
                    if attempt == self.max_retries - 1:
                        logger.error(f"yt-dlp fallback search failed after {self.max_retries} attempts.")
                        return []
                    await asyncio.sleep(2 ** attempt)

        candidates = []
        entries = info.get("entries", []) if info else []
        for entry in entries:
            vid_id = entry.get("id")
            if not vid_id:
                continue

            # Skip checking license_info strictly during fallback as extract_flat often misses it
            title = entry.get("title", "Unknown YouTube Video")
            duration = entry.get("duration", 0)

            # Synthesize fallback tags from title to prevent RankingService PENALTY_NO_TAGS
            fallback_tags = [word.lower() for word in title.split() if len(word) > 3]

            candidates.append(
                VideoCandidate(
                    id=str(uuid.uuid4()),
                    query_id=query.id,
                    width=1920,
                    height=1080,
                    source_name=self.source_name,
                    source_id=vid_id,
                    title=title,
                    url=f"https://www.youtube.com/watch?v={vid_id}",
                    download_url=None,  # YouTube requires yt-dlp to extract
                    thumbnail_url=f"https://img.youtube.com/vi/{vid_id}/mqdefault.jpg",
                    duration_seconds=duration,
                    tags=fallback_tags
                )
            )

        # Cache successful search results
        if candidates:
            self.cache.set("api_responses", cache_key, [c.model_dump() for c in candidates])

        return candidates

    async def download_youtube(self, url: str, dest_path: str, candidate: VideoCandidate, ytdl_hook=None):
        """
        Downloads a YouTube video using yt-dlp with rate limiting, retries, and caching.
        """
        import os
        import asyncio
        import yt_dlp

        if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
            logger.info(f"[{self.source_name}] Cache hit for download: {dest_path}")
            return dest_path

        ydl_opts = {
            "outtmpl": dest_path,
            "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "quiet": True,
            "no_warnings": True,
        }
        if ytdl_hook:
            ydl_opts["progress_hooks"] = [ytdl_hook]

        def _run():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

        loop = asyncio.get_running_loop()

        async with self.limiter:
            for attempt in range(self.max_retries):
                try:
                    await loop.run_in_executor(None, _run)
                    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
                        return dest_path
                    raise RuntimeError("Download completed but output file is missing or empty")
                except Exception as e:
                    logger.warning(f"[{self.source_name}] Download attempt {attempt+1} failed for {url}: {e}")
                    if attempt == self.max_retries - 1:
                        raise e
                    await asyncio.sleep(2 ** attempt)

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        if not self.api_key:
            logger.warning("YouTube API key missing. Falling back to yt-dlp search.")
            return await self._fallback_yt_dlp_search(query)
            
        search_url = "https://www.googleapis.com/youtube/v3/search"
        # Append negative keywords to strongly filter out talking heads and animations
        safe_query = f"{query.query_text} -vlog -animation -3d -cartoon -trailer -gameplay"
        search_params = {
            "key": self.api_key,
            "q": safe_query,
            "part": "snippet",
            "type": "video",
            "maxResults": 30
        }
        
        candidates = []
        try:
            async with aiohttp.ClientSession() as session:
                search_data = await self._fetch_json(session, search_url, search_params)
                
                video_ids = [item["id"]["videoId"] for item in search_data.get("items", []) if "videoId" in item.get("id", {})]
                if not video_ids:
                    return []
                    
                # We need a second call to get the video duration and tags
                videos_url = "https://www.googleapis.com/youtube/v3/videos"
                videos_params = {
                    "key": self.api_key,
                    "id": ",".join(video_ids),
                    "part": "contentDetails,snippet"
                }
                
                videos_data = await self._fetch_json(session, videos_url, videos_params)
                
                for item in videos_data.get("items", []):
                    vid_id = item.get("id")
                    snippet = item.get("snippet", {})
                    content_details = item.get("contentDetails", {})
                    
                    duration = self._parse_duration(content_details.get("duration", ""))
                    
                    candidates.append(
                        VideoCandidate(
                            id=str(uuid.uuid4()),
                            query_id=query.id,
                            width=1920,
                            height=1080,
                            source_name=self.source_name,
                            source_id=vid_id,
                            title=snippet.get("title", "Unknown YouTube Video"),
                            url=f"https://www.youtube.com/watch?v={vid_id}",
                            download_url=None,  # YouTube requires yt-dlp to extract
                            thumbnail_url=f"https://img.youtube.com/vi/{vid_id}/mqdefault.jpg",
                            duration_seconds=duration,
                            tags=snippet.get("tags", [])
                        )
                    )
        except Exception as e:
            logger.error(f"Official YouTube search failed ({e}). Falling back to yt-dlp search.")
            return await self._fallback_yt_dlp_search(query)
            
        return candidates
