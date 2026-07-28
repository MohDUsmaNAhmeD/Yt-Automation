"""
ProjectManager Service for DirectorAI

Maintains active ProjectState, handles versioning, locks, and persistent state storage.
"""

import asyncio
import logging
from typing import Dict, Optional, Any, Callable
from directorai.core.models import ProjectState, Script, Beat, VideoCandidate, TimelineItem
from directorai.pipeline.timeline_commands import TimelineCommandService

logger = logging.getLogger(__name__)


class ProjectManager:
    def __init__(self):
        self._projects: Dict[str, ProjectState] = {}
        self._locks: Dict[str, asyncio.Lock] = {}
        self.command_service = TimelineCommandService()

    def get_lock(self, project_id: str) -> asyncio.Lock:
        if project_id not in self._locks:
            self._locks[project_id] = asyncio.Lock()
        return self._locks[project_id]

    def get_project(self, project_id: str) -> Optional[ProjectState]:
        return self._projects.get(project_id)

    def create_project(self, project_id: str, title: str, script_text: Optional[str] = None) -> ProjectState:
        state = ProjectState(
            project_id=project_id,
            title=title,
            status="initializing"
        )
        if script_text:
            state.script = Script(id=project_id, raw_text=script_text, title=title)
        self._projects[project_id] = state
        return state

    def update_project(self, state: ProjectState):
        self._projects[state.project_id] = state

    def execute_timeline_command(self, project_id: str, command: str, params: Dict[str, Any]) -> ProjectState:
        state = self.get_project(project_id)
        if not state:
            raise ValueError(f"Project '{project_id}' not found")
        updated_state = self.command_service.execute_command(state, command, params)
        self.update_project(updated_state)
        return updated_state

    def undo_timeline(self, project_id: str) -> Optional[ProjectState]:
        state = self.get_project(project_id)
        if state and self.command_service.undo(state):
            self.update_project(state)
            return state
        return state

    def redo_timeline(self, project_id: str) -> Optional[ProjectState]:
        state = self.get_project(project_id)
        if state and self.command_service.redo(state):
            self.update_project(state)
            return state
        return state
