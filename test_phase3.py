import asyncio
import sys
from typing import Type
import uuid
import os
import shutil

sys.stdout.reconfigure(encoding="utf-8")

from directorai.agents.base import ILLMClient, T
from directorai.pipeline.project_brain import ProjectBrain
from directorai.agents.story_analyst import StoryAnalysisOutput, NarrativeChunk
from directorai.agents.director import DirectorOutput
from directorai.agents.researcher import ResearcherOutput, QueryOutput

class MockLLMClient(ILLMClient):
    async def generate_json(self, system_prompt: str, user_prompt: str, pydantic_model: Type[T]) -> T:
        if pydantic_model == StoryAnalysisOutput:
            return StoryAnalysisOutput(chunks=[NarrativeChunk(order_index=1, narrative_text="Test.", summary=".")])
        elif pydantic_model == DirectorOutput:
            return DirectorOutput(visual_concepts=["Test concept"])
        elif pydantic_model == ResearcherOutput:
            return ResearcherOutput(
                exact_brand=QueryOutput(query_text="Test", keywords=["test"]),
                exact_product=QueryOutput(query_text="Test", keywords=["test"]),
                industry=QueryOutput(query_text="Test", keywords=["test"]),
                related_concept=QueryOutput(query_text="Test", keywords=["test"]),
                generic=QueryOutput(query_text="Test", keywords=["test"])
            )
        raise ValueError("Unknown model")

async def mock_download_http(self, url: str, dest_path: str):
    print(f"  [Mock] Simulating download to {dest_path}")
    with open(dest_path, "wb") as f:
        f.write(b"fake video data")
        
async def mock_ffmpeg(*cmd, stdout=None, stderr=None):
    print(f"  [Mock] Simulating FFmpeg: {' '.join(cmd)}")
    output_path = cmd[-1]
    with open(output_path, "wb") as f:
        f.write(b"trimmed fake data")
        
    class MockProcess:
        returncode = 0
        async def communicate(self):
            return b"", b""
    return MockProcess()

async def main():
    import directorai.pipeline.download as dl
    import directorai.pipeline.ffmpeg as ff
    
    # Patch the real methods for testing
    dl.DownloadManager._download_http_with_resume = mock_download_http
    ff.asyncio.create_subprocess_exec = mock_ffmpeg

    project_id = str(uuid.uuid4())
    print(f"Starting Project Phase 1, 2 & 3: {project_id}")
    
    brain = ProjectBrain(project_id, MockLLMClient())
    
    # Phase 1 & 2
    script = await brain.initialize_project("Test.", title="Test")
    beats = await brain.generate_shot_list(script)
    candidates_by_beat = await brain.execute_search_phase(beats)
    
    # Simulate user selection
    selected_clips = {beats[0].id: candidates_by_beat[beats[0].id][0]}
    # Give the mock candidate a download URL
    selected_clips[beats[0].id].download_url = "https://mock.com/video.mp4"
    
    # Phase 3
    download_results = await brain.execute_download_phase(selected_clips)
    
    print("\n--- PHASE 3 COMPLETE ---")
    for cand_id, path in download_results.items():
        print(f"Candidate ID: {cand_id}")
        print(f"  Local Path: {path}")
        print(f"  File Exists: {os.path.exists(path) if path else False}")

if __name__ == "__main__":
    asyncio.run(main())
