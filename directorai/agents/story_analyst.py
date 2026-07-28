from typing import List, Optional
from pydantic import BaseModel, Field

from directorai.core.models import Script
from directorai.agents.base import ILLMClient

class NarrativeChunk(BaseModel):
    order_index: int = Field(description="Sequential order of this chunk")
    narrative_text: str = Field(description="The exact text from the script for this chunk")
    summary: str = Field(description="A brief 1-sentence summary of what is happening in this chunk")

class StoryAnalysisOutput(BaseModel):
    chunks: List[NarrativeChunk] = Field(description="The script broken down into sequential narrative chunks")
    story_context: Optional[str] = Field(default="", description="A compact story synopsis including main subject, recurring entities, locations, and overall tone (~100-300 words)")

class StoryAnalystAgent:
    """
    Analyzes a raw script, understands its pacing, and breaks it down into logical narrative chunks.
    Also produces a compact story context for downstream query generation.
    """
    def __init__(self, llm_client: ILLMClient):
        self.llm = llm_client
        
        self.system_prompt = """
        You are a Master Story Analyst for a premium documentary production company.
        Your job is to read a raw documentary or video essay script and break it down into logical "visual beats" or narrative chunks.
        Additionally, generate a compact `story_context` (a short synopsis containing the main topic, recurring entities/locations, and tone in a few hundred tokens).
        
        Rules:
        1. Every single word of the input script MUST be included in exactly one chunk. Do not skip or drop any text.
        2. A chunk should represent a short, fast-paced visual shot (usually 10-15 words max, or roughly 3-5 seconds of spoken dialogue).
        3. Break chunks frequently where you would naturally cut to a new B-roll angle, ensuring a fast-paced, modern edit.
        4. Maintain the exact chronological order of the script.
        5. Generate a concise `story_context` summarizing the overall project topic, entities, and visual tone.
        """

    async def analyze(self, script: Script) -> StoryAnalysisOutput:
        """
        Processes the script through the LLM to get narrative chunks.
        """
        user_prompt = f"Here is the raw script for the project '{script.title or 'Untitled'}':\n\n{script.raw_text}"
        
        # Dependency Inversion in action: we don't care if it's Mistral, OpenAI, or a Mock.
        result = await self.llm.generate_json(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            pydantic_model=StoryAnalysisOutput
        )
        
        return result
