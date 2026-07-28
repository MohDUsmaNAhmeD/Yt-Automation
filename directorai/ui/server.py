import os
import uuid
import shutil
import asyncio
from typing import Optional
from fastapi import FastAPI, Response, BackgroundTasks, Form, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from fastapi.responses import FileResponse

from directorai.agents.mistral_client import MistralClient
from directorai.pipeline.project_brain import ProjectBrain
from directorai.infrastructure.database import setup_database, ProjectState, get_engine
from directorai.infrastructure.config import get_settings

app = FastAPI(title="DirectorAI UI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def run_pipeline(project_id: str, script_text: str, voiceover_path: Optional[str]):
    llm = MistralClient()
    brain = ProjectBrain(project_id, llm)
    
    # Track per-file download progress in DB state
    download_file_progress = {}

    async def download_progress_callback(event: str, data: dict):
        if event == "download_progress":
            cid = data.get("candidate_id")
            if cid:
                download_file_progress[cid] = data
            brain._update_state("downloading", {"download_progress": list(download_file_progress.values())})

    try:
        if not script_text.strip() and voiceover_path:
            brain._update_state("transcribing_audio")
            from directorai.pipeline.audio_align import AudioAlignService
            audio_service = AudioAlignService()
            transcript_segments = audio_service.transcribe_audio(voiceover_path)
            script_text = " ".join([seg["text"].strip() for seg in transcript_segments])
            
        script = await brain.initialize_project(script_text)
        beats = await brain.generate_shot_list(script)
        
        if voiceover_path:
            aligned_beats = await brain.execute_audio_phase(beats, voiceover_path)
        else:
            aligned_beats = beats
            
        candidates_by_beat = await brain.execute_search_phase(aligned_beats, script_text=script.raw_text)
        
        selected_clips = {}
        downloaded_paths = {}
        
        current_candidate_idx = {b_id: 0 for b_id in candidates_by_beat.keys()}
        beats_to_download = list(candidates_by_beat.keys())
        
        while beats_to_download:
            batch_to_download = {}
            for b_id in beats_to_download:
                idx = current_candidate_idx[b_id]
                cands = candidates_by_beat.get(b_id, [])
                if idx < len(cands):
                    batch_to_download[b_id] = cands[idx]
            
            if not batch_to_download:
                break # Run out of candidates for remaining failed beats
                
            batch_results = await brain.execute_download_phase(batch_to_download, progress_callback=download_progress_callback)
            
            still_failing = []
            for b_id, candidate in batch_to_download.items():
                if candidate.id in batch_results and batch_results[candidate.id]:
                    # Success
                    selected_clips[b_id] = candidate
                    downloaded_paths[candidate.id] = batch_results[candidate.id]
                else:
                    # Failed, try the next one
                    current_candidate_idx[b_id] += 1
                    still_failing.append(b_id)
                    
            beats_to_download = still_failing
        
        # Update state so the UI moves past 60% regardless of download outcomes
        brain._update_state("clips_trimmed", {
            "clips_downloaded": len(downloaded_paths),
            "clips_total": len(candidates_by_beat),
            "selected_clips": {b_id: c.model_dump() for b_id, c in selected_clips.items()},
            "downloaded_paths": downloaded_paths
        })

        if not downloaded_paths:
            import logging
            logger = logging.getLogger(__name__)
            logger.error("No clips were successfully downloaded. Cannot build timeline.")
            brain._update_state("failed", {"error": "All clip downloads failed. Check your API keys and network connection."})
            return
        
        # Read subtitle_path from DB state if it exists
        subtitle_path = None
        SessionLocal = setup_database(project_id)
        with SessionLocal() as session:
            state = session.query(ProjectState).filter_by(id=project_id).first()
            if state and state.data:
                subtitle_path = state.data.get("subtitle_path")
        
        await brain.build_and_export_timeline(aligned_beats, selected_clips, downloaded_paths, voiceover_path, subtitle_path=subtitle_path)
    except Exception as e:
        import traceback
        traceback.print_exc()
        brain._update_state("failed", {"error": str(e)})


@app.post("/api/projects/start")
async def start_project(background_tasks: BackgroundTasks, script: str = Form(""), audio: Optional[UploadFile] = File(None)):
    project_id = str(uuid.uuid4())
    
    settings = get_settings()
    project_dir = os.path.join(settings.workspace_dir, project_id)
    os.makedirs(project_dir, exist_ok=True)
    
    voiceover_path = None
    if audio and audio.filename:
        voiceover_path = os.path.join(project_dir, audio.filename)
        with open(voiceover_path, "wb") as buffer:
            shutil.copyfileobj(audio.file, buffer)
            
    background_tasks.add_task(run_pipeline, project_id, script, voiceover_path)
    
    return {"project_id": project_id, "status": "initializing"}

@app.get("/api/projects/{project_id}/status")
async def get_project_status(project_id: str):
    SessionLocal = setup_database(project_id)
    with SessionLocal() as session:
        state = session.query(ProjectState).filter_by(id=project_id).first()
        if not state:
            return {"status": "not_found"}
        return {"status": state.status, "data": state.data}

@app.get("/api/projects/{project_id}/video")
async def get_project_video(project_id: str):
    settings = get_settings()
    video_path = os.path.join(settings.workspace_dir, project_id, "output", "output.mp4")
    if os.path.exists(video_path):
        return FileResponse(video_path, media_type="video/mp4")
    return Response(status_code=404)

@app.get("/api/projects/{project_id}/media/{filename}")
async def get_project_media(project_id: str, filename: str):
    settings = get_settings()
    # Be careful with path traversal
    safe_filename = os.path.basename(filename)
    # Check output dir for trimmed clips
    file_path = os.path.join(settings.workspace_dir, project_id, "output", safe_filename)
    if not os.path.exists(file_path):
        # Check raw downloads dir
        file_path = os.path.join(settings.workspace_dir, project_id, "downloads", safe_filename)
    
    if os.path.exists(file_path):
        return FileResponse(file_path)
    return Response(status_code=404)

@app.post("/api/projects/{project_id}/clips/{beat_id}/replace")
async def replace_clip(project_id: str, beat_id: str, background_tasks: BackgroundTasks):
    async def _do_replace():
        try:
            llm = MistralClient()
            brain = ProjectBrain(project_id, llm)
            brain._update_state("replacing")

            # --- Source of Truth: Read everything from DB ---
            SessionLocal = setup_database(project_id)
            with SessionLocal() as session:
                state = session.query(ProjectState).filter_by(id=project_id).first()
                if not state or not state.data:
                    brain._update_state("failed", {"error": "Project state not found."})
                    return
                data = dict(state.data)

            candidates = data.get("candidates", {}).get(beat_id, [])
            selected_clips = dict(data.get("selected_clips", {}))
            # downloaded_paths is the authoritative map: candidate_id -> abs file path
            downloaded_paths = dict(data.get("downloaded_paths", {}))
            current_selected = selected_clips.get(beat_id, {})
            voiceover_path = data.get("voiceover_path")
            subtitle_path = data.get("subtitle_path")

            # Find the index of the currently selected clip to pick the next one
            current_idx = -1
            for i, c in enumerate(candidates):
                if c.get("id") == current_selected.get("id"):
                    current_idx = i
                    break

            if current_idx < 0 or current_idx + 1 >= len(candidates):
                # No more alternatives — restore to completed state with the current clip intact
                brain._update_state("completed", {"replace_message": "No more alternative clips available for this beat."})
                return

            next_candidate_dict = candidates[current_idx + 1]
            from directorai.core.models import VideoCandidate, Beat
            next_candidate = VideoCandidate(**next_candidate_dict)

            # Download ONLY the new replacement clip
            brain._update_state("downloading")
            batch = {beat_id: next_candidate}
            download_results = await brain.execute_download_phase(batch)

            new_path = download_results.get(next_candidate.id)
            if not new_path:
                # Download failed — restore to completed state with current clip
                brain._update_state("completed", {"replace_message": "Failed to download replacement clip. Keeping current clip."})
                return

            # Update the clip selection and downloaded_paths in memory
            selected_clips[beat_id] = next_candidate.model_dump()
            downloaded_paths[next_candidate.id] = new_path

            # Persist updated state to DB so it becomes the new source of truth
            brain._update_state("clips_trimmed", {
                "selected_clips": selected_clips,
                "downloaded_paths": downloaded_paths,
            })

            # Reconstruct beat objects from DB state
            beats_dicts = data.get("beats", [])
            beats = [Beat(**b) for b in beats_dicts]

            # Render the full timeline with all clips (using DB-derived paths)
            await brain.build_and_export_timeline(
                beats, selected_clips, downloaded_paths, voiceover_path,
                subtitle_path=subtitle_path
            )

        except Exception as e:
            import traceback
            traceback.print_exc()
            brain._update_state("failed", {"error": f"Replace failed: {str(e)}"})

    background_tasks.add_task(_do_replace)
    return {"status": "replacing"}


@app.get("/api/thumbnails/{candidate_id}")
async def get_thumbnail(candidate_id: str):
    """Serves a generated thumbnail JPG for a given candidate video."""
    settings = get_settings()
    thumb_dir = os.path.join(settings.workspace_dir, ".global_cache", "thumbnails")
    thumb_path = os.path.join(thumb_dir, f"{candidate_id}.jpg")
    if os.path.exists(thumb_path):
        return FileResponse(thumb_path, media_type="image/jpeg")
    return Response(status_code=404)


@app.get("/api/projects/check-audio")
async def check_audio(filename: str):
    """
    Scans the workspace for any project that previously used the given audio filename.
    Returns the most recent match so the UI can offer to resume it.
    """
    import uuid as _uuid
    settings = get_settings()
    workspace = settings.workspace_dir

    if not os.path.isdir(workspace):
        return {"found": False}

    best_match = None  # (updated_at_ts, project_id, status, data)

    for entry in os.scandir(workspace):
        if not entry.is_dir():
            continue
        # Only look at UUID-named directories
        try:
            _uuid.UUID(entry.name)
        except ValueError:
            continue

        db_path = os.path.join(entry.path, f"{entry.name}.db")
        if not os.path.isfile(db_path):
            continue

        try:
            from sqlalchemy import text as sa_text
            engine = get_engine(db_path)
            with engine.connect() as conn:
                row = conn.execute(
                    sa_text("SELECT status, data, updated_at FROM project_state WHERE id = :pid LIMIT 1"),
                    {"pid": entry.name}
                ).fetchone()
            engine.dispose()
        except Exception:
            continue

        if not row:
            continue

        import json as _json
        status = row[0]
        raw_data = row[1]
        updated_at_str = row[2]

        # data may be stored as a JSON string (SQLite TEXT) or already a dict
        if isinstance(raw_data, str):
            try:
                data = _json.loads(raw_data)
            except Exception:
                continue
        elif isinstance(raw_data, dict):
            data = raw_data
        else:
            continue

        voiceover_path = data.get("voiceover_path", "")
        if not voiceover_path:
            continue

        if os.path.basename(voiceover_path) != filename:
            continue

        # Parse updated_at for ordering (treat None as epoch 0)
        ts = 0.0
        if updated_at_str:
            try:
                from datetime import datetime, timezone
                # SQLite stores as string like "2026-07-26 10:00:00.000000"
                dt = datetime.fromisoformat(str(updated_at_str))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                ts = dt.timestamp()
            except Exception:
                pass

        if best_match is None or ts > best_match[0]:
            best_match = (ts, entry.name, status, data)

    if best_match is None:
        return {"found": False}

    _, project_id, status, data = best_match
    return {"found": True, "project_id": project_id, "status": status, "data": data}


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)
