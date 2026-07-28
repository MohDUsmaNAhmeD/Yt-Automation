import asyncio
import logging
import uuid
import os
import sys

# Force UTF-8 output to handle emoji/non-ASCII characters in video titles on Windows
sys.stdout.reconfigure(encoding="utf-8")

from directorai.infrastructure.config import get_settings
from directorai.agents.mistral_client import MistralClient
from directorai.pipeline.project_brain import ProjectBrain

logging.basicConfig(level=logging.INFO)

async def main():
    script_text = """
    A $1,500 revolver can cost less than $250 to manufacture. That markup isn't buying you a tighter cylinder gap. It's buying a legend, a logo, and a marketing department. Today, we're ranking 10 revolver brands. Five whose prices are built on heritage and hype, and five where your money actually goes into the steel. Starting at number 10 with a resurrected icon whose name now costs more than its lockwork.
    """
    
    project_id = str(uuid.uuid4())
    print(f"Starting E2E Run for Project: {project_id}")
    
    # Use real Mistral Large client
    llm = MistralClient()
    brain = ProjectBrain(project_id, llm)
    
    # Phase 1: Analyze & Plan Shots
    print("\n--- PHASE 1: STORY ANALYST & DIRECTOR ---")
    script = await brain.initialize_project(script_text, title="Revolver Ranking")
    beats = await brain.generate_shot_list(script)
    
    for beat in beats:
        print(f"\n[Beat {beat.order_index}] Narrative: {beat.narrative_text}")
        print(f"  Concept: {beat.visual_concept}")
        
    # Phase 2: Research & Retrieval
    print("\n--- PHASE 2: RESEARCH & RETRIEVAL ---")
    candidates_by_beat = await brain.execute_search_phase(beats)
    
    print("\nTop 5 Candidates per Beat:")
    for beat in beats:
        cands = candidates_by_beat.get(beat.id, [])
        print(f"\nBeat {beat.order_index} Top Candidates:")
        if not cands:
            print("  None found.")
        for i, c in enumerate(cands):
            print(f"  {i+1}. [{c.source_name}] {c.title} (Score: {c.score:.1f}, URL: {c.url})")
            
    # Phase 3: Download & Trimming
    print("\n--- PHASE 3: DOWNLOAD & FFMPEG ---")
    
    # Auto-select the top candidate for each beat for testing purposes
    selected_clips = {}
    for beat in beats:
        cands = candidates_by_beat.get(beat.id, [])
        if cands:
            selected_clips[beat.id] = cands[0]
            
    if not selected_clips:
        print("No clips found to download. Exiting.")
        return
        
    final_clips = await brain.execute_download_phase(selected_clips)
    
    for beat_id, clip in final_clips.items():
        print(f"\nBeat {beat_id}")
        print(f"  Status: {clip.status}")
        if clip.local_path:
            print(f"  Local Path: {clip.local_path}")
            print(f"  File Exists: {os.path.exists(clip.local_path)}")

if __name__ == "__main__":
    asyncio.run(main())
