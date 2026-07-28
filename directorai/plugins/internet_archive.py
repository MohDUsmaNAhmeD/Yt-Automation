import asyncio
import logging
import urllib.parse
from typing import List, Optional, Dict, Any
import aiohttp
import uuid

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.utils import BaseAPIPlugin

logger = logging.getLogger(__name__)

# Preference order for IA derivatives. IA stores multiple encodings of the same
# item; h.264 MP4 is directly playable by ffmpeg without a remux, so it wins.
_FORMAT_PREFERENCE = [
    "h.264",
    "h.264 ia",
    "mpeg4",
    "512kb mpeg4",
    "hivid mp4",
    "ogg video",
]

_VIDEO_EXTENSIONS = (".mp4", ".m4v", ".mpeg", ".mpg", ".ogv", ".webm", ".avi", ".mkv")

# Guard against pulling a multi-gigabyte film scan onto a small worker disk.
_MAX_FILE_BYTES = 600 * 1024 * 1024


class InternetArchivePlugin(BaseAPIPlugin):
    """
    Internet Archive API integration.
    No API key required.

    Search is a two-stage process: advancedsearch.php returns matching item
    identifiers, then the metadata API is consulted per item to resolve an
    actual downloadable video file plus its real dimensions. Items with no
    usable video derivative are dropped rather than returned with a null
    download_url.
    """

    def __init__(self):
        super().__init__(requests_per_minute=60, max_retries=3)
        # archive.org is happy to serve metadata concurrently, but we stay
        # polite: the rate limiter in BaseAPIPlugin is shared across these.
        self._metadata_concurrency = 5

    @property
    def source_name(self) -> str:
        return "internet_archive"

    @staticmethod
    def _parse_duration(length_str: Any) -> float:
        """Parses IA's inconsistent length field ('01:23:45', '83.4', 83)."""
        if length_str is None:
            return 0.0
        text = str(length_str).strip()
        if not text:
            return 0.0
        try:
            if ":" in text:
                parts = [float(p) for p in text.split(":")]
                if len(parts) == 3:
                    return parts[0] * 3600 + parts[1] * 60 + parts[2]
                if len(parts) == 2:
                    return parts[0] * 60 + parts[1]
                return 0.0
            return float(text)
        except (ValueError, TypeError):
            return 0.0

    @staticmethod
    def _parse_int(value: Any) -> Optional[int]:
        try:
            if value is None or value == "":
                return None
            return int(float(value))
        except (ValueError, TypeError):
            return None

    def _pick_best_file(self, files: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        Selects the best downloadable video derivative from an item's file list.

        Ranks by our format preference, then by largest size under the cap
        (larger derivative = higher bitrate for the same item).
        """
        scored = []
        for f in files:
            name = f.get("name") or ""
            if not name.lower().endswith(_VIDEO_EXTENSIONS):
                continue

            size = self._parse_int(f.get("size")) or 0
            if size > _MAX_FILE_BYTES:
                continue

            fmt = (f.get("format") or "").strip().lower()
            try:
                rank = _FORMAT_PREFERENCE.index(fmt)
            except ValueError:
                # Unknown format but a video extension — usable, lowest priority.
                rank = len(_FORMAT_PREFERENCE)

            scored.append((rank, -size, f))

        if not scored:
            return None

        scored.sort(key=lambda item: (item[0], item[1]))
        return scored[0][2]

    async def _resolve_item(
        self,
        session: aiohttp.ClientSession,
        doc: Dict[str, Any],
        query: SearchQuery,
        semaphore: asyncio.Semaphore,
    ) -> Optional[VideoCandidate]:
        """
        Fetches an item's metadata and builds a fully-resolved VideoCandidate.
        Returns None when no usable video file exists.
        """
        identifier = doc.get("identifier")
        if not identifier:
            return None

        async with semaphore:
            try:
                metadata = await self._fetch_json(
                    session, f"https://archive.org/metadata/{identifier}", {}
                )
            except Exception as e:
                logger.warning(f"[{self.source_name}] Metadata fetch failed for {identifier}: {e}")
                return None

        if not metadata:
            return None

        files = metadata.get("files") or []
        best = self._pick_best_file(files)
        if not best:
            logger.debug(
                f"[{self.source_name}] Dropping {identifier}: no usable video derivative"
            )
            return None

        filename = best.get("name")
        # IA filenames can contain spaces and unicode; quote the path segment
        # but leave the slash structure intact.
        download_url = (
            f"https://archive.org/download/{identifier}/"
            f"{urllib.parse.quote(filename)}"
        )

        # Real dimensions from the derivative, falling back to the item's
        # top-level metadata. Only when both are absent do we assume 16:9 HD —
        # and we log it, because ranking's resolution filter depends on this.
        item_meta = metadata.get("metadata") or {}
        width = self._parse_int(best.get("width")) or self._parse_int(item_meta.get("width"))
        height = self._parse_int(best.get("height")) or self._parse_int(item_meta.get("height"))
        if not width or not height:
            logger.debug(
                f"[{self.source_name}] {identifier}/{filename} has no dimension metadata; "
                "assuming 1280x720 so downstream resolution filters stay conservative"
            )
            width, height = 1280, 720

        duration = (
            self._parse_duration(best.get("length"))
            or self._parse_duration(doc.get("length"))
            or self._parse_duration(item_meta.get("runtime"))
        )

        fps = None
        try:
            if best.get("fps"):
                fps = float(best["fps"])
        except (ValueError, TypeError):
            fps = None

        subjects = doc.get("subject") or item_meta.get("subject") or []
        if isinstance(subjects, str):
            tags = [s.strip() for s in subjects.replace(";", ",").split(",") if s.strip()]
        else:
            tags = [str(s) for s in subjects]

        description = doc.get("description") or item_meta.get("description")
        if isinstance(description, list):
            description = " ".join(str(d) for d in description)

        license_type = (
            item_meta.get("licenseurl")
            or item_meta.get("rights")
            or doc.get("licenseurl")
        )
        if isinstance(license_type, list):
            license_type = license_type[0] if license_type else None

        return VideoCandidate(
            id=str(uuid.uuid4()),
            query_id=query.id,
            source_name=self.source_name,
            source_id=identifier,
            title=str(doc.get("title") or item_meta.get("title") or identifier),
            description=str(description) if description else None,
            url=f"https://archive.org/details/{identifier}",
            download_url=download_url,
            thumbnail_url=f"https://archive.org/services/img/{identifier}",
            duration_seconds=duration,
            width=width,
            height=height,
            fps=fps,
            tags=tags,
            license_type=str(license_type) if license_type else None,
        )

    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        url = "https://archive.org/advancedsearch.php"

        ia_query = (
            f"{query.query_text} AND mediatype:movies "
            f"AND format:(h.264 OR \"512Kb MPEG4\" OR MPEG4)"
        )

        params = {
            "q": ia_query,
            "fl[]": "identifier,title,description,subject,downloads,length,licenseurl",
            "sort[]": "downloads desc",
            "rows": 15,
            "page": 1,
            "output": "json",
        }

        candidates: List[VideoCandidate] = []
        try:
            # archive.org uses a self-signed cert chain that fails on some systems;
            # ssl=False disables verification for this non-sensitive read-only API call.
            connector = aiohttp.TCPConnector(ssl=False)
            async with aiohttp.ClientSession(connector=connector) as session:
                data = await self._fetch_json(session, url, params)

                docs = (data or {}).get("response", {}).get("docs", [])
                if not docs:
                    return []

                semaphore = asyncio.Semaphore(self._metadata_concurrency)
                results = await asyncio.gather(
                    *[self._resolve_item(session, doc, query, semaphore) for doc in docs],
                    return_exceptions=True,
                )

            for result in results:
                if isinstance(result, Exception):
                    logger.warning(f"[{self.source_name}] Item resolution failed: {result}")
                elif result is not None:
                    candidates.append(result)

            logger.info(
                f"[{self.source_name}] Resolved {len(candidates)}/{len(docs)} items "
                f"to downloadable files for '{query.query_text}'"
            )
        except Exception as e:
            logger.error(f"Internet Archive search failed: {e}")

        return candidates
