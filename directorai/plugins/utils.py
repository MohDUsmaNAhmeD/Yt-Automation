import asyncio
import logging
import json
import urllib.parse
from abc import abstractmethod
from typing import List, Dict, Any, Optional

import aiohttp
from aiolimiter import AsyncLimiter
from tenacity import retry, wait_exponential, stop_after_attempt, retry_if_exception, RetryCallState

from directorai.core.models import SearchQuery, VideoCandidate
from directorai.plugins.base import ISourcePlugin
from directorai.infrastructure.cache import get_cache

logger = logging.getLogger(__name__)

class RateLimitExceededException(Exception):
    pass

def _is_transient_error(exc: BaseException) -> bool:
    """
    Only retry on transient network errors (rate limits, server errors).
    Do NOT retry on DNS failures, SSL errors, or connection refused —
    those are configuration/environment issues that retrying won't fix.
    """
    if isinstance(exc, RateLimitExceededException):
        return True
    if isinstance(exc, aiohttp.ClientResponseError):
        # Retry on 429 Too Many Requests and any 5xx server error
        return exc.status == 429 or exc.status >= 500
    if isinstance(exc, aiohttp.ServerDisconnectedError):
        return True
    if isinstance(exc, aiohttp.ServerTimeoutError):
        return True
    # Do NOT retry DNS errors (ClientConnectorDNSError),
    # SSL errors (ClientConnectorCertificateError), or refused connections
    return False

class BaseAPIPlugin(ISourcePlugin):
    """
    Abstract base class for robust API communication.
    Features:
    - Token bucket rate limiting (aiolimiter)
    - Exponential backoff retries on transient errors only (tenacity)
    - Disk-based caching of responses to avoid duplicate API hits
    """
    def __init__(self, requests_per_minute: int = 60, max_retries: int = 3):
        self.limiter = AsyncLimiter(requests_per_minute, 60)
        self.max_retries = max_retries
        self.cache = get_cache()
        
    def _get_cache_key(self, endpoint: str, params: dict) -> str:
        """Generates a stable cache key from the endpoint and query params."""
        query_string = urllib.parse.urlencode(sorted(params.items()))
        return f"{self.source_name}_{endpoint}?{query_string}"
        
    @retry(
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        retry=retry_if_exception(_is_transient_error),
        before_sleep=lambda rs: None,
    )
    async def _fetch_json(self, session: aiohttp.ClientSession, url: str, params: dict, headers: dict = None) -> Dict[str, Any]:
        """
        Fetches JSON from an API with rate limiting, retries (transient only), and caching.
        """
        cache_key = self._get_cache_key(url, params)
        cached = self.cache.get("api_responses", cache_key)
        if cached:
            logger.debug(f"[{self.source_name}] Cache hit: {url}")
            return cached
            
        async with self.limiter:
            logger.debug(f"[{self.source_name}] Requesting: {url}")
            try:
                async with session.get(url, params=params, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as response:
                    if response.status == 429:
                        logger.warning(f"[{self.source_name}] Rate limit exceeded (HTTP 429)")
                        raise RateLimitExceededException("Too many requests")
                        
                    response.raise_for_status()
                    data = await response.json()
                    
                    # Cache successful response
                    self.cache.set("api_responses", cache_key, data)
                    return data
            except (aiohttp.ClientConnectorError, aiohttp.ClientConnectorDNSError,
                    aiohttp.ClientConnectorCertificateError, aiohttp.ClientConnectorSSLError) as e:
                # Non-recoverable connection errors — raise immediately without retrying
                logger.error(f"[{self.source_name}] Non-recoverable connection error: {type(e).__name__}: {e}")
                raise

    @abstractmethod
    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        """
        Subclasses must implement this to map their specific API response
        to our VideoCandidate domain model.
        """
        pass
