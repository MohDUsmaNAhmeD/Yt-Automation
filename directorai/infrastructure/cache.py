import json
import os
import hashlib
import asyncio
from typing import Optional, Any
from directorai.infrastructure.config import get_settings

class LocalFileCache:
    """
    A simple file-based cache for storing API responses (e.g., Mistral, Pexels).
    Prevents redundant network calls during development and retries.
    """
    def __init__(self, cache_dir: str = None):
        if cache_dir is None:
            settings = get_settings()
            self.cache_dir = os.path.join(settings.workspace_dir, ".global_cache")
        else:
            self.cache_dir = cache_dir
            
        os.makedirs(self.cache_dir, exist_ok=True)

    def _generate_key(self, namespace: str, key: str) -> str:
        """Generates a safe filename based on a hash of the key."""
        raw_key = f"{namespace}:{key}".encode('utf-8')
        hashed = hashlib.sha256(raw_key).hexdigest()
        return os.path.join(self.cache_dir, f"{hashed}.json")

    def get(self, namespace: str, key: str) -> Optional[Any]:
        """Retrieves a value from the cache."""
        file_path = self._generate_key(namespace, key)
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError):
                return None
        return None

    def set(self, namespace: str, key: str, value: Any) -> None:
        """Stores a JSON-serializable value in the cache."""
        file_path = self._generate_key(namespace, key)
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(value, f)
        except IOError as e:
            # Non-fatal, just log in a real system
            pass

    async def get_async(self, namespace: str, key: str) -> Optional[Any]:
        """Async wrapper around get() — runs in executor so it doesn't block the event loop."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self.get, namespace, key)

    async def set_async(self, namespace: str, key: str, value: Any) -> None:
        """Async wrapper around set() — runs in executor so it doesn't block the event loop."""
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self.set, namespace, key, value)

# Global cache instance
_cache_instance = None

def get_cache() -> LocalFileCache:
    """Dependency injection provider for the cache."""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = LocalFileCache()
    return _cache_instance
