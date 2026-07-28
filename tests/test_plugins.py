import asyncio
import unittest
from unittest.mock import patch, MagicMock

from directorai.core.models import SearchQuery
from directorai.plugins.pexels import PexelsPlugin
from directorai.plugins.pixabay import PixabayPlugin
from directorai.plugins.wikimedia import WikimediaPlugin
from directorai.plugins.utils import BaseAPIPlugin, RateLimitExceededException

class TestPlugins(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.query = SearchQuery(id="test_id", beat_id="test_beat", level="exact_brand", query_text="forest fire", keywords=["forest", "fire"])

    @patch("directorai.plugins.utils.BaseAPIPlugin._fetch_json")
    async def test_pexels_mapping(self, mock_fetch):
        # Mock Pexels JSON response
        mock_fetch.return_value = {
            "videos": [
                {
                    "id": 123,
                    "url": "https://pexels.com/video/123",
                    "user": {"name": "TestUser"},
                    "duration": 15,
                    "video_files": [
                        {"quality": "sd", "link": "sd.mp4"},
                        {"quality": "hd", "link": "hd.mp4"}
                    ]
                }
            ]
        }
        
        plugin = PexelsPlugin()
        plugin.api_key = "mock"
        results = await plugin.search(self.query)
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].source_id, "123")
        self.assertEqual(results[0].download_url, "hd.mp4") # Prioritized HD
        self.assertEqual(results[0].duration_seconds, 15)

    @patch("directorai.plugins.utils.BaseAPIPlugin._fetch_json")
    async def test_pixabay_mapping(self, mock_fetch):
        mock_fetch.return_value = {
            "hits": [
                {
                    "id": 456,
                    "pageURL": "https://pixabay.com/video/456",
                    "user": "TestUser",
                    "duration": 10,
                    "tags": "forest, fire, smoke",
                    "videos": {
                        "large": {"url": "large.mp4"},
                        "medium": {"url": "medium.mp4"}
                    }
                }
            ]
        }
        
        plugin = PixabayPlugin()
        plugin.api_key = "mock"
        results = await plugin.search(self.query)
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].source_id, "456")
        self.assertEqual(results[0].download_url, "large.mp4") # Prioritized large
        self.assertEqual(results[0].tags, ["forest", "fire", "smoke"])

    @patch("directorai.plugins.utils.BaseAPIPlugin._fetch_json")
    async def test_wikimedia_mapping(self, mock_fetch):
        # Wikimedia requires two API calls (search then imageinfo). 
        # We mock side_effect to return sequentially.
        mock_fetch.side_effect = [
            # Search response
            {"query": {"search": [{"title": "File:ForestFire.webm"}]}},
            # Imageinfo response
            {
                "query": {
                    "pages": {
                        "789": {
                            "title": "File:ForestFire.webm",
                            "imageinfo": [
                                {
                                    "url": "https://upload.wikimedia.org/ForestFire.webm",
                                    "extmetadata": {
                                        "length": {"value": "12.5"},
                                        "Categories": {"value": "Forests|Fires"}
                                    }
                                }
                            ]
                        }
                    }
                }
            }
        ]
        
        plugin = WikimediaPlugin()
        results = await plugin.search(self.query)
        
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].source_id, "789")
        self.assertEqual(results[0].title, "ForestFire")
        self.assertEqual(results[0].download_url, "https://upload.wikimedia.org/ForestFire.webm")
        self.assertEqual(results[0].duration_seconds, 12)
        self.assertEqual(results[0].tags, ["Forests", "Fires"])

if __name__ == "__main__":
    unittest.main()
