"""
Timeline Command Service for DirectorAI

Provides deterministic timeline commands usable by both UI and AI agents:
- InsertClip
- DeleteClip
- ReplaceClip
- MoveClip
- SplitClip
- TrimClip
- DuplicateClip
- RippleDelete
- AddTransition
- RemoveTransition
- UpdateTransition
- AddCaption
- UpdateCaption
- UpdateText
- UpdateEffect
- AdjustTiming
- SyncAudio
- GenerateBroll
"""

import uuid
import copy
from typing import Dict, Any, List, Optional, Tuple
from directorai.core.models import ProjectState, TimelineItem, Effect, Transition, Caption


class TimelineCommandService:
    def __init__(self):
        # Maps project_id -> list of state snapshot dicts for undo
        self._undo_stacks: Dict[str, List[Dict[str, Any]]] = {}
        self._redo_stacks: Dict[str, List[Dict[str, Any]]] = {}

    def _push_undo(self, state: ProjectState):
        pid = state.project_id
        if pid not in self._undo_stacks:
            self._undo_stacks[pid] = []
            self._redo_stacks[pid] = []
        
        # Keep copy of current timeline state
        snapshot = [item.model_dump() for item in state.timeline]
        self._undo_stacks[pid].append(snapshot)
        # Clear redo stack on new operation
        self._redo_stacks[pid].clear()

    def undo(self, state: ProjectState) -> bool:
        pid = state.project_id
        if not self._undo_stacks.get(pid):
            return False
        
        current_snapshot = [item.model_dump() for item in state.timeline]
        if pid not in self._redo_stacks:
            self._redo_stacks[pid] = []
        self._redo_stacks[pid].append(current_snapshot)

        prev_snapshot = self._undo_stacks[pid].pop()
        state.timeline = [TimelineItem(**item) for item in prev_snapshot]
        state.version += 1
        return True

    def redo(self, state: ProjectState) -> bool:
        pid = state.project_id
        if not self._redo_stacks.get(pid):
            return False
        
        current_snapshot = [item.model_dump() for item in state.timeline]
        self._undo_stacks[pid].append(current_snapshot)

        next_snapshot = self._redo_stacks[pid].pop()
        state.timeline = [TimelineItem(**item) for item in next_snapshot]
        state.version += 1
        return True

    def execute_command(self, state: ProjectState, command_name: str, params: Dict[str, Any]) -> ProjectState:
        """Central execution authority for timeline commands."""
        handler_name = f"_cmd_{command_name}"
        handler = getattr(self, handler_name, None)
        if not handler:
            raise ValueError(f"Unknown timeline command: '{command_name}'")

        self._push_undo(state)
        handler(state, params)
        state.version += 1
        return state

    # ─── Command Handlers ──────────────────────────────────────────────────────────

    def _cmd_InsertClip(self, state: ProjectState, params: Dict[str, Any]):
        item = TimelineItem(
            timelineItemId=params.get("timelineItemId", str(uuid.uuid4())),
            trackId=params.get("trackId", "video-1"),
            assetId=params.get("assetId"),
            candidateId=params.get("candidateId"),
            beatId=params.get("beatId"),
            title=params.get("title", "Inserted Clip"),
            startTime=float(params.get("startTime", 0.0)),
            duration=float(params.get("duration", 3.0)),
            cachePath=params.get("cachePath"),
            downloadStatus=params.get("downloadStatus", "ready") if params.get("cachePath") else "pending"
        )
        insert_idx = params.get("index")
        if insert_idx is not None and 0 <= insert_idx <= len(state.timeline):
            state.timeline.insert(insert_idx, item)
        else:
            state.timeline.append(item)

    def _cmd_DeleteClip(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        state.timeline = [item for item in state.timeline if item.timelineItemId != target_id]

    def _cmd_ReplaceClip(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                if "candidateId" in params:
                    item.candidateId = params["candidateId"]
                if "assetId" in params:
                    item.assetId = params["assetId"]
                if "title" in params:
                    item.title = params["title"]
                if "cachePath" in params:
                    item.cachePath = params["cachePath"]
                    item.downloadStatus = "ready"
                if "confidence" in params:
                    item.confidence = float(params["confidence"])

    def _cmd_MoveClip(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        new_start = params.get("startTime")
        new_track = params.get("trackId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                if new_start is not None:
                    item.startTime = float(new_start)
                if new_track is not None:
                    item.trackId = new_track

    def _cmd_SplitClip(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        split_time = params.get("splitTime")
        for idx, item in enumerate(list(state.timeline)):
            if item.timelineItemId == target_id:
                if split_time is None:
                    split_offset = item.duration / 2.0
                elif split_time > item.startTime:
                    split_offset = split_time - item.startTime
                else:
                    split_offset = float(split_time)

                if 0 < split_offset < item.duration:
                    original_duration = item.duration
                    item.duration = split_offset

                    second_item = copy.deepcopy(item)
                    second_item.timelineItemId = str(uuid.uuid4())
                    second_item.startTime = item.startTime + split_offset
                    second_item.duration = original_duration - split_offset
                    second_item.sourceStartTime = item.sourceStartTime + split_offset

                    state.timeline.insert(idx + 1, second_item)
                break

    def _cmd_TrimClip(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                if "startTime" in params:
                    item.startTime = float(params["startTime"])
                if "duration" in params:
                    item.duration = float(params["duration"])
                if "sourceStartTime" in params:
                    item.sourceStartTime = float(params["sourceStartTime"])

    def _cmd_DuplicateClip(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        for idx, item in enumerate(list(state.timeline)):
            if item.timelineItemId == target_id:
                dup = copy.deepcopy(item)
                dup.timelineItemId = str(uuid.uuid4())
                dup.startTime = item.startTime + item.duration
                state.timeline.insert(idx + 1, dup)
                break

    def _cmd_RippleDelete(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        deleted_duration = 0.0
        deleted_start = 0.0
        target_found = False

        new_timeline = []
        for item in state.timeline:
            if item.timelineItemId == target_id:
                deleted_duration = item.duration
                deleted_start = item.startTime
                target_found = True
                continue
            new_timeline.append(item)

        if target_found:
            for item in new_timeline:
                if item.startTime > deleted_start:
                    item.startTime = max(0.0, item.startTime - deleted_duration)

        state.timeline = new_timeline

    def _cmd_AddTransition(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                trans = Transition(
                    id=str(uuid.uuid4()),
                    type=params.get("type", "fade"),
                    duration=float(params.get("duration", 0.5))
                )
                item.transitions.append(trans)

    def _cmd_RemoveTransition(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        trans_id = params.get("transitionId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                item.transitions = [t for t in item.transitions if t.id != trans_id]

    def _cmd_UpdateTransition(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        trans_id = params.get("transitionId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                for t in item.transitions:
                    if t.id == trans_id:
                        if "type" in params:
                            t.type = params["type"]
                        if "duration" in params:
                            t.duration = float(params["duration"])

    def _cmd_AddCaption(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        caption = Caption(
            id=str(uuid.uuid4()),
            text=params.get("text", ""),
            start_time=float(params.get("start_time", 0.0)),
            end_time=float(params.get("end_time", 2.0)),
            style=params.get("style", {})
        )
        if target_id:
            for item in state.timeline:
                if item.timelineItemId == target_id:
                    item.captions.append(caption)
        else:
            if state.timeline:
                state.timeline[0].captions.append(caption)

    def _cmd_UpdateCaption(self, state: ProjectState, params: Dict[str, Any]):
        caption_id = params.get("captionId")
        for item in state.timeline:
            for c in item.captions:
                if c.id == caption_id:
                    if "text" in params:
                        c.text = params["text"]
                    if "start_time" in params:
                        c.start_time = float(params["start_time"])
                    if "end_time" in params:
                        c.end_time = float(params["end_time"])

    def _cmd_UpdateText(self, state: ProjectState, params: Dict[str, Any]):
        self._cmd_UpdateCaption(state, params)

    def _cmd_UpdateEffect(self, state: ProjectState, params: Dict[str, Any]):
        target_id = params.get("timelineItemId")
        for item in state.timeline:
            if item.timelineItemId == target_id:
                eff_id = params.get("effectId", str(uuid.uuid4()))
                existing = next((e for e in item.effects if e.id == eff_id), None)
                if existing:
                    existing.type = params.get("type", existing.type)
                    existing.params.update(params.get("params", {}))
                else:
                    item.effects.append(Effect(
                        id=eff_id,
                        type=params.get("type", "color_grade"),
                        params=params.get("params", {})
                    ))

    def _cmd_AdjustTiming(self, state: ProjectState, params: Dict[str, Any]):
        self._cmd_TrimClip(state, params)

    def _cmd_SyncAudio(self, state: ProjectState, params: Dict[str, Any]):
        curr = 0.0
        for item in sorted(state.timeline, key=lambda x: x.startTime):
            item.startTime = curr
            curr += item.duration

    def _cmd_GenerateBroll(self, state: ProjectState, params: Dict[str, Any]):
        broll_item = TimelineItem(
            timelineItemId=str(uuid.uuid4()),
            trackId="video-2",
            title=params.get("query", "Generated B-Roll"),
            startTime=float(params.get("startTime", 0.0)),
            duration=float(params.get("duration", 3.0)),
            confidence=0.92
        )
        state.timeline.append(broll_item)
