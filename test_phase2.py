import asyncio
import sys
from typing import Type
import uuid

sys.stdout.reconfigure(encoding="utf-8")

from directorai.agents.base import ILLMClient, T
from directorai.pipeline.project_brain import ProjectBrain
from directorai.agents.story_analyst import StoryAnalysisOutput, NarrativeChunk
from directorai.agents.director import DirectorOutput
from directorai.agents.researcher import ResearcherOutput, QueryOutput

class MockLLMClient(ILLMClient):
    async def generate_json(self, system_prompt: str, user_prompt: str, pydantic_model: Type[T]) -> T:
        if pydantic_model == StoryAnalysisOutput:
            return StoryAnalysisOutput(
                chunks=[
                    NarrativeChunk(order_index=1, narrative_text="The Amazon rainforest is burning.", summary="Intro to fire.")
                ]
            )
        elif pydantic_model == DirectorOutput:
            return DirectorOutput(
                visual_concepts=[
                    "Drone shot pulling back over a massive forest fire with thick black smoke."
                ]
            )
        elif pydantic_model == ResearcherOutput:
            return ResearcherOutput(
                exact_brand=QueryOutput(query_text="Amazon rainforest fire drone", keywords=["drone", "smoke"]),
                exact_product=QueryOutput(query_text="forest fire canopy", keywords=["fire", "canopy"]),
                industry=QueryOutput(query_text="wildfire destruction", keywords=["wildfire", "black smoke"]),
                related_concept=QueryOutput(query_text="climate change fire", keywords=["climate change", "disaster"]),
                generic=QueryOutput(query_text="fire smoke", keywords=["fire", "smoke"])
            )
        raise ValueError(f"Unknown model: {pydantic_model}")

async def main():
    project_id = str(uuid.uuid4())
    print(f"Starting Project Phase 1 & 2: {project_id}")
    
    mock_llm = MockLLMClient()
    brain = ProjectBrain(project_id, mock_llm)
    
    # Phase 1
    script_text = "The Amazon rainforest is burning."
    script = await brain.initialize_project(script_text, title="Amazon Crisis")
    beats = await brain.generate_shot_list(script)
    
    # Phase 2
    candidates_by_beat = await brain.execute_search_phase(beats)
    
    # We won't prompt for input to avoid blocking the automated test, 
    # but we will simulate the user picking index 0.
    # To test prompt_top_5_review non-interactively, we can mock `input`
    # but here we just print the candidates.
    print("\n--- PHASE 2 CANDIDATES ---")
    for beat in beats:
        print(f"Beat {beat.order_index} Top Candidates:")
        for c in candidates_by_beat[beat.id]:
            print(f"  [{c.score:.2f}] {c.title} (Source: {c.source_name})")

if __name__ == "__main__":
    asyncio.run(main())
