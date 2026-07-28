import logging
import re
import uuid
from typing import List, Dict, Any, Optional, Set
from directorai.core.models import Beat, SelectedClip, Timeline, TimelineClip, Transition
from directorai.pipeline.clip_selector import ClipSelectorService, FallbackRequired

logger = logging.getLogger(__name__)

# Words that carry no information about *where* or *when* a shot happens, so they
# shouldn't count toward continuity when comparing two beats.
_STOPWORDS: Set[str] = {
    "a", "an", "the", "and", "or", "but", "of", "in", "on", "at", "to", "for",
    "with", "from", "by", "as", "is", "are", "was", "were", "be", "been",
    "being", "it", "its", "this", "that", "these", "those", "shot", "footage",
    "video", "clip", "scene", "view", "showing", "shows", "shown", "camera",
    "close", "up", "wide", "angle", "over", "into", "out",
}


class TimelineBuilderService:
    def __init__(self):
        self.clip_selector = ClipSelectorService()

    def build_timeline(
        self, 
        beats: List[Beat], 
        selected_clips: Dict[str, Any], 
        downloaded_paths: Dict[str, str],
        voiceover_path: str = None
    ) -> Timeline:
        """
        Builds a final Timeline object combining all beats sequentially.
        Calls the ClipSelectorService to find the best subsegment for each clip.
        """
        from directorai.infrastructure.config import get_settings
        settings = get_settings()

        timeline = Timeline(voiceover_path=voiceover_path)
        
        # Sort beats by order index or start_time just to be safe
        sorted_beats = sorted(beats, key=lambda b: getattr(b, 'order_index', 0))
        
        current_timeline_time = 0.0
        previous_beat: Optional[Beat] = None
        previous_source_path: Optional[str] = None
        
        for beat in sorted_beats:
            raw_selected = selected_clips.get(beat.id)
            if not raw_selected:
                logger.warning(f"No selected clips for beat {beat.id}")
                continue
                
            # Allow passing a single candidate or a list of ranked candidates
            candidates = raw_selected if isinstance(raw_selected, list) else [raw_selected]
            
            clip_added = False
            for selected in candidates:
                # Resolve candidate id whether selected is a Pydantic model or a plain dict
                if isinstance(selected, dict):
                    candidate_id = selected.get('id')
                else:
                    candidate_id = getattr(selected, 'id', None)

                source_path = downloaded_paths.get(candidate_id)
                if not source_path:
                    logger.warning(f"No downloaded path for candidate {candidate_id} (beat {beat.id})")
                    continue
                    
                # If beat has audio-aligned timestamps, use those for duration.
                # Otherwise, fallback to a default duration (usually 3s).
                if beat.start_time is not None and beat.end_time is not None:
                    target_duration = beat.end_time - beat.start_time
                else:
                    target_duration = getattr(selected, 'duration_sec', 3.0)

                # Decide whether this beat cuts hard from the previous one or
                # crossfades. Only clips after the first can have a transition in.
                transition: Optional[Transition] = None
                if timeline.clips and settings.transitions_enabled:
                    transition = self._decide_transition(
                        previous_beat=previous_beat,
                        current_beat=beat,
                        previous_source_path=previous_source_path,
                        current_source_path=source_path,
                        settings=settings,
                    )

                # A crossfade needs extra material at the head of this clip to
                # overlap with the outgoing one. Ask for it; if the source is too
                # short, degrade to a hard cut rather than dropping the clip.
                try:
                    in_point, out_point, transition = self._select_segment_with_handle(
                        source_path=source_path,
                        target_duration=target_duration,
                        transition=transition,
                    )

                    clip = TimelineClip(
                        beat_id=beat.id,
                        source_path=source_path,
                        in_point=in_point,
                        out_point=out_point,
                        timeline_start=current_timeline_time,
                        timeline_end=current_timeline_time + target_duration,
                        transition_in=transition,
                    )
                    
                    timeline.clips.append(clip)
                    current_timeline_time += target_duration
                    previous_beat = beat
                    previous_source_path = source_path
                    clip_added = True
                    break
                except FallbackRequired as e:
                    logger.warning(f"Fallback required for candidate {getattr(selected, 'id', 'unknown')} on beat {beat.id}: {e}. Trying next candidate...")
                    continue
                    
            if not clip_added:
                logger.error(f"No usable candidate found for beat {beat.id}")
            
        transition_count = sum(1 for c in timeline.clips if c.transition_in)
        logger.info(
            f"Built timeline with {len(timeline.clips)} clips "
            f"({transition_count} crossfades, {max(0, len(timeline.clips) - 1 - transition_count)} hard cuts). "
            f"Total duration: {current_timeline_time:.2f}s"
        )
        return timeline

    def _select_segment_with_handle(
        self,
        source_path: str,
        target_duration: float,
        transition: Optional[Transition],
    ):
        """
        Picks the sub-segment for this clip, requesting handle footage when a
        crossfade is wanted.

        Returns (in_point, out_point, transition) where transition may have been
        downgraded to None if the source was too short to supply a handle.

        Raises FallbackRequired only when even the plain target duration doesn't
        fit, so the caller can move on to the next candidate.
        """
        if transition is not None:
            needed = target_duration + transition.duration
            try:
                in_point, out_point = self.clip_selector.find_best_subsegment(source_path, needed)
                return in_point, out_point, transition
            except FallbackRequired:
                logger.debug(
                    f"{source_path} too short for a {transition.duration:.2f}s handle "
                    f"(needed {needed:.2f}s); using a hard cut instead."
                )

        in_point, out_point = self.clip_selector.find_best_subsegment(source_path, target_duration)
        return in_point, out_point, None

    def _decide_transition(
        self,
        previous_beat: Optional[Beat],
        current_beat: Beat,
        previous_source_path: Optional[str],
        current_source_path: str,
        settings: Any,
    ) -> Optional[Transition]:
        """
        Hard cut within continuous action, crossfade across a location/time change.

        Two signals, cheapest first:
          1. Same source video as the previous beat means we're still inside the
             same physical scene, so a dissolve would look like a mistake.
          2. Otherwise compare the two beats' visual concepts. High word overlap
             implies the same place/subject continuing (cut); low overlap implies
             we've moved somewhere else (dissolve).
        """
        if previous_source_path and previous_source_path == current_source_path:
            return None

        if previous_beat is None:
            return None

        similarity = self._concept_similarity(
            previous_beat.visual_concept or previous_beat.narrative_text or "",
            current_beat.visual_concept or current_beat.narrative_text or "",
        )

        if similarity >= settings.transition_similarity_threshold:
            return None

        # Total change gets the full dissolve; a partial change gets a shorter
        # one so the edit doesn't feel sluggish.
        base = settings.transition_duration_sec
        duration = base if similarity <= 0.0 else max(0.3, base * 0.75)

        return Transition(
            id=f"trans_{uuid.uuid4().hex[:8]}",
            type="cross dissolve",
            duration=round(duration, 3),
        )

    def _concept_similarity(self, a: str, b: str) -> float:
        """Jaccard overlap of meaningful words between two beat descriptions."""
        tokens_a = self._tokens(a)
        tokens_b = self._tokens(b)
        if not tokens_a or not tokens_b:
            return 0.0
        intersection = len(tokens_a & tokens_b)
        union = len(tokens_a | tokens_b)
        return intersection / union if union else 0.0

    def _tokens(self, text: str) -> Set[str]:
        words = re.findall(r"[a-z0-9]+", text.lower())
        return {w for w in words if len(w) > 2 and w not in _STOPWORDS}
