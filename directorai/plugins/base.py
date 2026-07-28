from abc import ABC, abstractmethod
from typing import List
import logging

from directorai.core.models import SearchQuery, VideoCandidate

logger = logging.getLogger(__name__)

class ISourcePlugin(ABC):
    """
    Abstract interface for all video source plugins (Pexels, Pixabay, etc.).
    Upholds the Open/Closed Principle.
    """
    
    @property
    @abstractmethod
    def source_name(self) -> str:
        """Returns the unique string identifier for this source (e.g., 'pexels')"""
        pass

    @abstractmethod
    async def search(self, query: SearchQuery) -> List[VideoCandidate]:
        """
        Executes a search against the provider's API.
        Must map the provider's specific JSON response to our domain VideoCandidate model.
        """
        pass

class PluginManager:
    """
    Discovers, registers, and manages execution across all active source plugins.
    """
    def __init__(self):
        self._plugins: List[ISourcePlugin] = []
        
    def register(self, plugin: ISourcePlugin):
        self._plugins.append(plugin)
        logger.info(f"Registered plugin: {plugin.source_name}")
        
    async def execute_search(self, query: SearchQuery) -> List[VideoCandidate]:
        """
        Executes the given query across all registered plugins concurrently.
        """
        import asyncio
        
        candidates = []
        # Run all plugin searches concurrently
        tasks = [plugin.search(query) for plugin in self._plugins]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for i, result in enumerate(results):
            plugin_name = self._plugins[i].source_name
            if isinstance(result, Exception):
                logger.error(f"Plugin '{plugin_name}' failed on query '{query.query_text}': {result}")
            else:
                candidates.extend(result)
                
        return candidates
