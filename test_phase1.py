import asyncio
from typing import Type
import uuid

from directorai.agents.base import ILLMClient, T
from directorai.pipeline.project_brain import ProjectBrain
from directorai.agents.story_analyst import StoryAnalysisOutput, NarrativeChunk
from directorai.agents.director import DirectorOutput

class MockLLMClient(ILLMClient):
    """A mock LLM client to test the pipeline without burning API credits."""
    async def generate_json(self, system_prompt: str, user_prompt: str, pydantic_model: Type[T]) -> T:
        if pydantic_model == StoryAnalysisOutput:
            return StoryAnalysisOutput(
                chunks=[
                    NarrativeChunk(order_index=1, narrative_text="The Amazon rainforest is burning.", summary="Intro to fire."),
                    NarrativeChunk(order_index=2, narrative_text="Millions of species face extinction.", summary="Consequences.")
                ]
            )
        elif pydantic_model == DirectorOutput:
            return DirectorOutput(
                visual_concepts=[
                    "Drone shot pulling back over a massive forest fire with thick black smoke.",
                    "Slow-motion close up of a terrified jaguar looking at flames."
                ]
            )
        raise ValueError("Unknown model")

async def main():
    project_id = str(uuid.uuid4())
    print(f"Starting Project: {project_id}")
    
    mock_llm = MockLLMClient()
    brain = ProjectBrain(project_id, mock_llm)
    
    script_text = "The Amazon rainforest is burning. Millions of species face extinction."
    script = await brain.initialize_project(script_text, title="Amazon Crisis")
    
    beats = await brain.generate_shot_list(script)
    
    print("\n--- PHASE 1 COMPLETE ---")
    for b in beats:
        print(f"Beat {b.order_index}:")
        print(f"  Narrative: {b.narrative_text}")
        print(f"  Visual Concept: {b.visual_concept}")

if __name__ == "__main__":
    asyncio.run(main())
