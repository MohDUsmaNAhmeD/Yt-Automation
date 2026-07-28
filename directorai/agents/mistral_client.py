import asyncio
import json
import logging
from typing import Type
import aiohttp
from pydantic import ValidationError

from directorai.agents.base import ILLMClient, T
from directorai.infrastructure.config import get_settings
from directorai.infrastructure.cache import get_cache

logger = logging.getLogger(__name__)


class MistralClient(ILLMClient):
    """
    Concrete Mistral LLM client using the REST API directly via aiohttp.
    Handles caching and Pydantic validation.
    """

    def __init__(self, model: str = "mistral-large-latest"):
        settings = get_settings()
        self.api_key = settings.mistral_api_key
        self.model = model
        self.cache = get_cache()

    async def generate_json(self, system_prompt: str, user_prompt: str, pydantic_model: Type[T]) -> T:
        """
        Calls Mistral Large in JSON mode and validates the output against a Pydantic model.
        """
        # 1. Cache check
        cache_key = f"{self.model}:{system_prompt}:{user_prompt}"
        cached_result = self.cache.get("mistral_json", cache_key)
        if cached_result:
            logger.debug("Cache hit for mistral generate_json")
            try:
                return pydantic_model.model_validate(cached_result)
            except ValidationError as e:
                logger.warning(f"Cached result failed validation, re-fetching: {e}")

        if not self.api_key:
            raise ValueError("Mistral API key is not configured.")

        # 2. Build augmented system prompt with JSON schema
        schema = pydantic_model.model_json_schema()
        augmented_system_prompt = (
            f"{system_prompt}\n\n"
            f"You MUST return ONLY valid JSON.\n"
            f"The JSON must strictly conform to the following JSON schema:\n"
            f"{json.dumps(schema, indent=2)}"
        )

        logger.info(f"Calling Mistral API (model={self.model})...")

        url = "https://api.mistral.ai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": augmented_system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }

        raw_content = None
        # Retry up to 5 times with exponential backoff for rate-limit (429) responses
        max_retries = 5
        for attempt in range(max_retries):
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as session:
                    async with session.post(url, headers=headers, json=payload) as response:
                        if response.status == 429:
                            retry_after = int(response.headers.get("Retry-After", 0))
                            wait_sec = retry_after if retry_after > 0 else (2 ** attempt) * 5
                            logger.warning(f"Mistral rate limited (429). Waiting {wait_sec}s before retry {attempt + 1}/{max_retries}...")
                            await asyncio.sleep(wait_sec)
                            continue
                        response.raise_for_status()
                        data = await response.json()

                raw_content = data["choices"][0]["message"]["content"]

                # 3. Parse and validate
                parsed_json = json.loads(raw_content)
                validated_model = pydantic_model.model_validate(parsed_json)

                # 4. Cache the result
                self.cache.set("mistral_json", cache_key, parsed_json)

                return validated_model

            except json.JSONDecodeError as e:
                logger.error(f"Mistral did not return valid JSON: {raw_content}")
                raise RuntimeError(f"Mistral JSON decode failed: {e}")
            except ValidationError as e:
                logger.error(f"Mistral JSON does not match schema: {raw_content}")
                raise RuntimeError(f"Pydantic validation failed on Mistral output: {e}")
            except Exception as e:
                logger.error(f"Mistral API call failed: {e}")
                raise

        raise RuntimeError(f"Mistral API failed after {max_retries} retries due to rate limiting.")
