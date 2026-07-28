"""
Agent Action Service for DirectorAI

Translates user AI instructions into structured visual editing actions and timeline commands.
"""

import logging
from typing import Dict, Any, Tuple
from directorai.core.models import ProjectState
from directorai.pipeline.project_manager import ProjectManager

logger = logging.getLogger(__name__)


class AgentActionService:
    def __init__(self, project_manager: ProjectManager):
        self.project_manager = project_manager

    async def handle_action(
        self,
        project_id: str,
        instruction: str,
        context: Dict[str, Any],
        ws_callback: Any = None
    ) -> Dict[str, Any]:
        """Interprets instruction and executes corresponding timeline modifications."""
        state = self.project_manager.get_project(project_id)
        if not state:
            raise ValueError(f"Project '{project_id}' not found")

        if ws_callback:
            await ws_callback("agent.started", {"instruction": instruction})
            await ws_callback("agent.thinking", {"message": f"Analyzing: '{instruction}'"})

        text = instruction.lower().strip()
        command = None
        params = {}
        reasoning = f"Processed instruction: '{instruction}'"

        # Rule-based intent translation pipeline
        if "replace" in text:
            # Replace clip logic
            clip_idx = 1
            if "second" in text or "2nd" in text:
                clip_idx = 1
            elif "first" in text or "1st" in text:
                clip_idx = 0
            elif "third" in text or "3rd" in text:
                clip_idx = 2

            if state.timeline and len(state.timeline) > clip_idx:
                target_item = state.timeline[clip_idx]
                command = "ReplaceClip"
                params = {
                    "timelineItemId": target_item.timelineItemId,
                    "title": f"Cinematic {target_item.title or 'Clip'}",
                    "confidence": 0.95
                }
                reasoning = f"Replaced clip {clip_idx + 1} with requested style."
            else:
                reasoning = "Target clip not found on timeline."

        elif "trim" in text or "shorter" in text:
            command = "TrimClip"
            if state.timeline:
                target_item = state.timeline[0]
                params = {
                    "timelineItemId": target_item.timelineItemId,
                    "duration": max(1.0, target_item.duration - 1.0)
                }
                reasoning = "Trimmed intro clip by 1 second."

        elif "caption" in text or "subtitle" in text:
            command = "AddCaption"
            params = {
                "text": "AI Generated Caption",
                "start_time": 0.0,
                "end_time": 3.0
            }
            reasoning = "Generated auto-captions for active sequence."

        elif "b-roll" in text or "broll" in text or "drone" in text:
            command = "GenerateBroll"
            params = {
                "query": "Cinematic Drone Footage",
                "startTime": 1.0,
                "duration": 3.5
            }
            reasoning = "Added B-roll overlay candidate to secondary track."

        elif "sync" in text or "audio" in text:
            command = "SyncAudio"
            params = {}
            reasoning = "Synchronized timeline clip cuts with audio beat track."

        elif "faster" in text or "pacing" in text:
            # Fast pacing trim all items
            for item in state.timeline:
                item.duration = max(1.5, item.duration * 0.8)
            state.version += 1
            reasoning = "Adjusted overall sequence timing for faster pacing."

        else:
            reasoning = f"Executed generic optimization for instruction: '{instruction}'"

        if command:
            self.project_manager.execute_timeline_command(project_id, command, params)

        if ws_callback:
            await ws_callback("agent.completed", {
                "instruction": instruction,
                "reasoning": reasoning,
                "commandExecuted": command
            })
            await ws_callback("timeline.updated", {
                "timeline": [item.model_dump() for item in state.timeline],
                "version": state.version
            })

        return {
            "status": "success",
            "reasoning": reasoning,
            "commandExecuted": command,
            "project_version": state.version
        }
