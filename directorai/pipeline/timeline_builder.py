import logging
from typing import List, Dict, Any
from directorai.core.models import Beat, SelectedClip, Timeline, TimelineClip
from directorai.pipeline.clip_selector import ClipSelectorService, FallbackRequired

logger = logging.getLogger(__name__)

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
        timeline = Timeline(voiceover_path=voiceover_path)
        
        # Sort beats by order index or start_time just to be safe
        sorted_beats = sorted(beats, key=lambda b: getattr(b, 'order_index', 0))
        
        current_timeline_time = 0.0
        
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
                    
                try:
                    in_point, out_point = self.clip_selector.find_best_subsegment(source_path, target_duration)
                    
                    clip = TimelineClip(
                        beat_id=beat.id,
                        source_path=source_path,
                        in_point=in_point,
                        out_point=out_point,
                        timeline_start=current_timeline_time,
                        timeline_end=current_timeline_time + target_duration
                    )
                    
                    timeline.clips.append(clip)
                    current_timeline_time += target_duration
                    clip_added = True
                    break
                except FallbackRequired as e:
                    logger.warning(f"Fallback required for candidate {getattr(selected, 'id', 'unknown')} on beat {beat.id}: {e}. Trying next candidate...")
                    continue
                    
            if not clip_added:
                logger.error(f"No usable candidate found for beat {beat.id}")
            
        logger.info(f"Built timeline with {len(timeline.clips)} clips. Total duration: {current_timeline_time:.2f}s")
        return timeline
