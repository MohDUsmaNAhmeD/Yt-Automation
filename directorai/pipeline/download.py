import asyncio
import os
import logging
from typing import List, Dict, Optional, Callable
import aiohttp
import yt_dlp

from directorai.core.models import VideoCandidate
from directorai.infrastructure.config import get_settings

logger = logging.getLogger(__name__)


class DownloadManager:
    """
    Manages asynchronous, queued downloading of video candidates.

    Supports caching, HTTP range-resume, retry backoff, and per-source-id
    locking to prevent WinError 32 races when multiple beats select the same
    video simultaneously.
    """

    def __init__(self, progress_callback: Optional[Callable] = None):
        self.settings = get_settings()
        self.cache_dir = os.path.join(self.settings.workspace_dir, ".global_cache", "videos")
        self.thumb_dir = os.path.join(self.settings.workspace_dir, ".global_cache", "thumbnails")
        os.makedirs(self.cache_dir, exist_ok=True)
        os.makedirs(self.thumb_dir, exist_ok=True)
        self.queue: asyncio.Queue = asyncio.Queue()
        self.max_concurrent = self.settings.max_concurrent_downloads
        self.results: Dict[str, Optional[str]] = {}
        self.progress_callback = progress_callback

        # Per-source-id locks: prevents two coroutines from downloading the
        # same source video at the same time (fixes WinError 32 on yt-dlp
        # .part file rename when two beats select identical source videos).
        self._source_locks: Dict[str, asyncio.Lock] = {}
        self._source_locks_mutex = asyncio.Lock()

    async def _get_source_lock(self, source_key: str) -> asyncio.Lock:
        """Returns (creating if necessary) the lock for a given source key."""
        async with self._source_locks_mutex:
            if source_key not in self._source_locks:
                self._source_locks[source_key] = asyncio.Lock()
            return self._source_locks[source_key]

    def _get_cache_path(self, candidate: VideoCandidate) -> str:
        """Returns the deterministic local path for the full cached video."""
        safe_id = "".join(
            c for c in f"{candidate.source_name}_{candidate.source_id}"
            if c.isalnum() or c in "_-"
        )
        return os.path.join(self.cache_dir, f"{safe_id}.mp4")

    async def _download_http_with_resume(self, url: str, dest_path: str):
        """Downloads a direct URL with Range header resume support."""
        headers = {}
        file_mode = "wb"
        existing_size = 0

        if os.path.exists(dest_path):
            existing_size = os.path.getsize(dest_path)
            headers["Range"] = f"bytes={existing_size}-"
            file_mode = "ab"
            logger.info(f"Resuming HTTP download from byte {existing_size}: {dest_path}")

        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=300)) as response:
                if response.status == 416:  # Range Not Satisfiable = already complete
                    return
                elif response.status not in (200, 206):
                    raise RuntimeError(f"HTTP download failed with status {response.status}")

                total = int(response.headers.get("Content-Length", 0)) + existing_size
                downloaded = existing_size

                with open(dest_path, file_mode) as f:
                    async for chunk in response.content.iter_chunked(65536):
                        f.write(chunk)
                        downloaded += len(chunk)
                        if self.progress_callback and total > 0:
                            pct = int(downloaded / total * 100)
                            await self.progress_callback("download_progress", {"percent": pct, "path": dest_path})

    async def _download_youtube(self, url: str, dest_path: str, candidate: 'VideoCandidate'):
        """Downloads via YouTubePlugin with rate-limiting, retries, and caching."""
        from directorai.plugins.youtube import YouTubePlugin

        loop = asyncio.get_running_loop()

        def ytdl_hook(d):
            if d["status"] == "downloading" and self.progress_callback:
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes", 0)
                speed = d.get("speed") or 0
                eta = d.get("eta") or 0
                pct = int(downloaded / total * 100) if total > 0 else 0
                total_mb = round(total / (1024 * 1024), 1) if total else 0
                speed_kb = round(speed / 1024, 1) if speed else 0
                asyncio.run_coroutine_threadsafe(
                    self.progress_callback("download_progress", {
                        "candidate_id": candidate.id,
                        "title": candidate.title,
                        "percent": pct,
                        "total_mb": total_mb,
                        "speed_kbs": speed_kb,
                        "eta_seconds": eta,
                        "status": "downloading"
                    }),
                    loop
                )
            elif d["status"] == "finished" and self.progress_callback:
                asyncio.run_coroutine_threadsafe(
                    self.progress_callback("download_progress", {
                        "candidate_id": candidate.id,
                        "title": candidate.title,
                        "percent": 100,
                        "status": "merging"
                    }),
                    loop
                )

        yt_plugin = YouTubePlugin()
        await yt_plugin.download_youtube(url, dest_path, candidate, ytdl_hook=ytdl_hook)

    async def _process_download(self, candidate: VideoCandidate) -> Optional[str]:
        """
        Downloads a single candidate behind a per-source-id lock.

        The lock guarantees that if two beats reference the same source video,
        the second coroutine waits for the first to finish, then finds the
        cached file and returns immediately — no race on .part files.
        """
        dest_path = self._get_cache_path(candidate)
        source_key = f"{candidate.source_name}_{candidate.source_id}"
        lock = await self._get_source_lock(source_key)

        async with lock:
            # Fast-path: already cached (either pre-existing or just downloaded
            # by a sibling coroutine holding this same lock).
            if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
                logger.info(f"Cache hit for video: {dest_path}")
                if self.progress_callback:
                    await self.progress_callback("download_progress", {
                        "candidate_id": candidate.id,
                        "title": candidate.title,
                        "percent": 100,
                        "status": "cached"
                    })
                return dest_path

            # Signal start
            if self.progress_callback:
                await self.progress_callback("download_progress", {
                    "candidate_id": candidate.id,
                    "title": candidate.title,
                    "percent": 0,
                    "status": "downloading"
                })

            max_retries = 3
            base_delay = 2.0

            for attempt in range(max_retries):
                try:
                    if candidate.source_name in ("youtube", "internet_archive"):
                        await self._download_youtube(candidate.url, dest_path, candidate)
                    elif candidate.download_url:
                        await self._download_http_with_resume(candidate.download_url, dest_path)
                    else:
                        logger.error(f"Cannot download {candidate.id}: no download_url and not a yt-dlp source.")
                        if self.progress_callback:
                            await self.progress_callback("download_progress", {
                                "candidate_id": candidate.id,
                                "title": candidate.title,
                                "percent": 0,
                                "status": "failed"
                            })
                        return None

                    logger.info(f"Download complete: {dest_path}")
                    if self.progress_callback:
                        await self.progress_callback("download_progress", {
                            "candidate_id": candidate.id,
                            "title": candidate.title,
                            "percent": 100,
                            "status": "complete"
                        })
                    # Fire-and-forget thumbnail generation — runs in background
                    asyncio.ensure_future(self._generate_thumbnail(candidate, dest_path))
                    return dest_path

                except Exception as e:
                    logger.warning(f"Download attempt {attempt + 1}/{max_retries} failed for {candidate.id}: {e}")
                    if attempt == max_retries - 1:
                        logger.error(f"All {max_retries} download attempts failed for {candidate.id}")
                        if self.progress_callback:
                            await self.progress_callback("download_progress", {
                                "candidate_id": candidate.id,
                                "title": candidate.title,
                                "percent": 0,
                                "status": "failed"
                            })
                        return None
                    await asyncio.sleep(base_delay ** attempt)

    async def _generate_thumbnail(self, candidate: VideoCandidate, video_path: str):
        """
        Extracts a thumbnail from the middle of the video using FFmpeg.
        Runs asynchronously and silently fails if FFmpeg is unavailable.
        This is fire-and-forget — it must never crash the download pipeline.
        """
        import shutil
        thumb_path = os.path.join(self.thumb_dir, f"{candidate.id}.jpg")

        if os.path.exists(thumb_path):
            return  # Already cached

        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            return

        try:
            # Probe duration with ffprobe to seek to middle frame
            ffprobe_bin = shutil.which("ffprobe")
            duration = 0.0
            if ffprobe_bin:
                probe_cmd = [
                    ffprobe_bin, "-v", "error", "-show_entries",
                    "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
                    video_path
                ]
                loop = asyncio.get_running_loop()
                result = await loop.run_in_executor(
                    None,
                    lambda: __import__("subprocess").run(
                        probe_cmd, capture_output=True, text=True, timeout=10
                    )
                )
                try:
                    duration = float(result.stdout.strip())
                except (ValueError, AttributeError):
                    duration = 0.0

            seek_time = max(0.0, duration / 2.0)

            cmd = [
                ffmpeg_bin,
                "-ss", str(seek_time),
                "-i", video_path,
                "-vframes", "1",
                "-vf", "scale=320:-1",
                "-q:v", "3",
                "-y", thumb_path
            ]

            loop = asyncio.get_running_loop()
            await loop.run_in_executor(
                None,
                lambda: __import__("subprocess").run(
                    cmd, capture_output=True, timeout=30
                )
            )
            if os.path.exists(thumb_path) and os.path.getsize(thumb_path) > 0:
                logger.info(f"Thumbnail generated: {thumb_path}")
            else:
                logger.warning(f"Thumbnail generation produced no output for {candidate.id}")
        except Exception as e:
            logger.warning(f"Thumbnail generation failed for {candidate.id}: {e}")

    async def _worker(self):
        """Queue worker: pulls candidates and processes them one at a time."""
        while True:
            candidate = await self.queue.get()
            try:
                local_path = await self._process_download(candidate)
                self.results[candidate.id] = local_path
            finally:
                self.queue.task_done()

    async def download_all(self, candidates: List[VideoCandidate]) -> Dict[str, Optional[str]]:
        """
        Enqueues all candidates and processes them with a bounded worker pool.
        Returns candidate_id -> local_path mapping when all are complete.
        """
        self.results.clear()

        for c in candidates:
            await self.queue.put(c)

        workers = [asyncio.create_task(self._worker()) for _ in range(self.max_concurrent)]

        await self.queue.join()

        for w in workers:
            w.cancel()

        return self.results
