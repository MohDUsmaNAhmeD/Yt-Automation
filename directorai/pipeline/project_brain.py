import uuid
import logging
from typing import List, Optional

from directorai.core.models import Script, Beat
from directorai.infrastructure.database import setup_database, ProjectState
from directorai.agents.base import ILLMClient
from directorai.agents.story_analyst import StoryAnalystAgent
from directorai.agents.director import DirectorAgent
from directorai.agents.researcher import ResearchAgent
from directorai.plugins.base import PluginManager
from directorai.plugins.mock_source import MockSourcePlugin
from directorai.pipeline.ranking import RankingService
from directorai.pipeline.retrieval import RetrievalService
from directorai.pipeline.download import DownloadManager
from directorai.pipeline.ffmpeg import FFmpegService
from directorai.infrastructure.config import get_settings
from directorai.core.models import SelectedClip
from directorai.pipeline.audio_align import AudioAlignService
from directorai.pipeline.timeline_builder import TimelineBuilderService
from directorai.pipeline.xml_export import XMLExportService
import os

logger = logging.getLogger(__name__)

class ProjectBrain:
    """
    The orchestrator and state manager for a DirectorAI project.
    """
    def __init__(self, project_id: str, llm_client: ILLMClient):
        self.project_id = project_id
        self.SessionLocal = setup_database(project_id)
        self.llm_client = llm_client
        
        self.story_analyst = StoryAnalystAgent(self.llm_client)
        self.director_agent = DirectorAgent(self.llm_client)
        self.research_agent = ResearchAgent(self.llm_client)
        
        # Phase 2 setup
        self.plugin_manager = PluginManager()
        
        # Register production plugins
        from directorai.plugins.pexels import PexelsPlugin
        from directorai.plugins.pixabay import PixabayPlugin
        from directorai.plugins.wikimedia import WikimediaPlugin
        from directorai.plugins.internet_archive import InternetArchivePlugin
        
        self.plugin_manager.register(PexelsPlugin())
        self.plugin_manager.register(PixabayPlugin())
        self.plugin_manager.register(WikimediaPlugin())
        self.plugin_manager.register(InternetArchivePlugin())
        
        self.ranking_service = RankingService()
        self.retrieval_service = RetrievalService(self.plugin_manager, self.ranking_service)

    def _update_state(self, status: str, data_patch: dict = None):
        """
        Safely updates the project state in the database.

        IMPORTANT: SQLAlchemy does not detect in-place mutations on JSON columns.
        We must assign a completely new dict object so the ORM marks the column
        dirty and flushes it on commit.
        """
        with self.SessionLocal() as session:
            state = session.query(ProjectState).filter_by(id=self.project_id).first()
            if not state:
                state = ProjectState(id=self.project_id, data={})
                session.add(state)

            state.status = status

            if data_patch:
                # Build a brand-new dict — this guarantees SQLAlchemy detects
                # the column as modified regardless of JSON column tracking support.
                existing = state.data or {}
                state.data = {**existing, **data_patch}

            session.commit()

    async def initialize_project(self, raw_script_text: str, title: str = "Untitled") -> Script:
        """Step 1: Initializes the project and stores the raw script."""
        logger.info(f"Initializing project '{self.project_id}'")
        script = Script(id=self.project_id, raw_text=raw_script_text, title=title)
        
        # Wrap sync DB calls in run_in_executor to avoid blocking the event loop.
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._update_state, "initialized", {"script": script.model_dump()})
        return script

    async def generate_shot_list(self, script: Script) -> List[Beat]:
        """
        Executes Phase 1: 
        Passes the script through the Story Analyst, then the Director Agent.
        """
        logger.info(f"Phase 1: Starting Story Analysis for '{script.title}'...")
        self._update_state("analyzing")
        
        analysis_result = await self.story_analyst.analyze(script)
        logger.info(f"Story Analysis complete. Generated {len(analysis_result.chunks)} chunks.")
        
        logger.info("Phase 1: Starting Director Shot Planning...")
        self._update_state("planning")
        
        beats = await self.director_agent.plan_shots(script, analysis_result.chunks)
        logger.info(f"Shot Planning complete. Generated {len(beats)} visual beats.")
        
        story_context = getattr(analysis_result, "story_context", "") or ""
        
        # Persist the final Phase 1 output
        self._update_state("phase_1_completed", {
            "beats": [b.model_dump() for b in beats],
            "story_context": story_context
        })
        
        return beats

    async def execute_search_phase(self, beats: List[Beat], story_context: str = "", script_text: str = "") -> dict:
        """
        Executes Phase 2: Generates queries, retrieves candidates, and prepares for review.
        Beats are searched with a concurrency limit defined in settings (mistral_max_concurrency).
        """
        import asyncio
        max_concurrency = get_settings().mistral_max_concurrency
        logger.info(f"Phase 2: Starting Research & Retrieval for {len(beats)} beats (max {max_concurrency} concurrent)...")
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._update_state, "searching")

        semaphore = asyncio.Semaphore(max_concurrency)

        # Retrieve stored story_context if not passed explicitly
        if not story_context and not script_text:
            def _fetch_context():
                with self.SessionLocal() as session:
                    state = session.query(ProjectState).filter_by(id=self.project_id).first()
                    return state.data.get("story_context", "") if state and state.data else ""
            story_context = await loop.run_in_executor(None, _fetch_context)

        async def _search_one_beat(beat: Beat):
            async with semaphore:
                logger.info(f"Researching beat {beat.order_index}: {beat.visual_concept}")
                self._update_state("searching", {"current_search": beat.visual_concept})
                queries = await self.research_agent.generate_queries(
                    beat, 
                    story_context=story_context or None, 
                    full_script_text=script_text or None
                )
                top_candidates = await self.retrieval_service.retrieve_and_rank(beat, queries)
                return beat.id, top_candidates

        # Launch all tasks concurrently without artificial sleep stagger
        tasks = [_search_one_beat(beat) for beat in beats]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        candidates_by_beat = {}
        for item in results:
            if isinstance(item, Exception):
                logger.error(f"Beat search failed: {item}")
            else:
                beat_id, top_candidates = item
                candidates_by_beat[beat_id] = top_candidates

        # Wrap the final DB write in run_in_executor as well.
        def _persist_candidates():
            self._update_state("awaiting_review", {
                "candidates": {b_id: [c.model_dump() for c in cands] for b_id, cands in candidates_by_beat.items()}
            })
        await loop.run_in_executor(None, _persist_candidates)

        return candidates_by_beat


    def prompt_top_5_review(self, beats: List[Beat], candidates_by_beat: dict) -> dict:
        """
        Interactive CLI prompt for the user to select the final clip.
        """
        print("\n" + "="*50)
        print("=== DIRECTOR'S TOP 5 REVIEW ===")
        print("="*50 + "\n")
        
        selected_clips = {}
        
        for beat in beats:
            candidates = candidates_by_beat.get(beat.id, [])
            print(f"\n[BEAT {beat.order_index}] {beat.narrative_text}")
            print(f"Concept: {beat.visual_concept}\n")
            
            if not candidates:
                print("  No candidates found for this beat.")
                continue
                
            for i, c in enumerate(candidates):
                print(f"  {i+1}. {c.title} (Score: {c.score:.2f})")
                print(f"     Source: {c.source_name} | Duration: {c.duration_seconds}s")
                print(f"     URL: {c.url}")
                
            while True:
                try:
                    choice = input(f"\nSelect a clip for Beat {beat.order_index} (1-{len(candidates)}) [default=1]: ").strip()
                    if not choice:
                        idx = 0
                    else:
                        idx = int(choice) - 1
                        
                    if 0 <= idx < len(candidates):
                        selected = candidates[idx]
                        selected_clips[beat.id] = selected
                        print(f"-> Selected: {selected.title}")
                        break
                    else:
                        print("Invalid choice, try again.")
                except ValueError:
                    print("Please enter a number.")
                    
        self._update_state("review_completed", {
            "selected_clips": {b_id: c.model_dump() for b_id, c in selected_clips.items()}
        })
        
        return selected_clips

    async def execute_download_phase(self, selected_clips: dict, progress_callback = None) -> dict:
        """
        Executes Phase 3: Queues downloads and saves to output folder.
        (Dead FFmpeg trim call removed as trim points are derived downstream in TimelineBuilderService).
        """
        logger.info("Phase 3: Starting Download...")
        self._update_state("downloading")
        
        # Extract VideoCandidate objects from the dict
        candidates_to_download = list(selected_clips.values())
        
        # Download
        download_manager = DownloadManager(progress_callback=progress_callback)

        logger.info(f"Queueing {len(candidates_to_download)} clips for download...")
        download_results = await download_manager.download_all(candidates_to_download)
        
        return download_results
                
    async def execute_audio_phase(self, beats: List[Beat], voiceover_path: str) -> List[Beat]:
        """
        Transcribes voiceover and aligns script beats to audio segments.
        Also generates subtitles.srt.
        """
        logger.info("Phase 4: Starting Audio Alignment...")
        self._update_state("audio_uploaded", {"voiceover_path": voiceover_path})
        self._update_state("aligning_audio")
        
        audio_service = AudioAlignService()
        transcript = audio_service.transcribe_audio(voiceover_path)
        aligned_beats = audio_service.align_script_to_audio(beats, transcript)
        
        settings = get_settings()
        subtitle_path = os.path.join(settings.workspace_dir, self.project_id, "subtitles.srt")
        audio_service.generate_srt(transcript, subtitle_path)
        
        self._update_state("clips_trimmed", {
            "beats": [b.model_dump() for b in aligned_beats],
            "subtitle_path": subtitle_path
        })
        
        return aligned_beats

    async def build_and_export_timeline(self, beats: List[Beat], selected_clips: dict, downloaded_paths: dict, voiceover_path: str, subtitle_path: Optional[str] = None):
        """
        Builds the Timeline object, renders via ffmpeg, and exports FCPXML/EDL.
        """
        logger.info("Phase 5: Building Timeline & Rendering...")
        self._update_state("timeline_built")
        
        timeline_builder = TimelineBuilderService()
        try:
            timeline = timeline_builder.build_timeline(beats, selected_clips, downloaded_paths, voiceover_path)
        except Exception as e:
            logger.error(f"Failed to build timeline: {e}")
            # Real implementation would route flagged beats back to retrieval_service here.
            raise e
            
        settings = get_settings()
        output_dir = os.path.join(settings.workspace_dir, self.project_id, "output")
        os.makedirs(output_dir, exist_ok=True)
        
        # XML Export
        xml_service = XMLExportService()
        fcpxml_path = os.path.join(output_dir, "output.fcpxml")
        edl_path = os.path.join(output_dir, "output.edl")
        xml_service.export_fcpxml(timeline, fcpxml_path)
        xml_service.export_edl(timeline, edl_path)
        
        self._update_state("rendering")
        
        # FFmpeg Render
        ffmpeg_service = FFmpegService(output_dir)
        render_path = await ffmpeg_service.render_timeline(timeline, "output.mp4", subtitle_path=subtitle_path)
        
        if render_path:
            self._update_state("completed", {
                "render_path": render_path,
                "fcpxml_path": fcpxml_path,
                "edl_path": edl_path
            })
            logger.info("Project fully complete.")
            return True
        else:
            self._update_state("failed", {"error": "FFmpeg render failed — timeline had no usable clips. Check API keys and network, then try again."})
            logger.error("Rendering failed.")
            return False

