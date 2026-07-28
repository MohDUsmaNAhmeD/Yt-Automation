import logging
import cv2
import os
from typing import Tuple, Optional
from scenedetect import detect, ContentDetector

logger = logging.getLogger(__name__)

class FallbackRequired(Exception):
    """Raised when a clip cannot be trimmed to the target duration."""
    pass

class ClipSelectorService:
    def __init__(self):
        # We avoid the first and last 0.5s to skip intros/outros/watermarks
        self.edge_margin_sec = 0.5 

    def find_best_subsegment(self, clip_path: str, target_duration: float) -> Tuple[float, float]:
        """
        Finds the best sub-segment of target_duration inside the clip.
        This uses heuristic-based clip quality scoring, not semantic content understanding.
        
        Args:
            clip_path: Path to the downloaded video file.
            target_duration: The required duration in seconds (end_time - start_time).
            
        Returns:
            (in_point, out_point) in seconds.
            
        Raises:
            FallbackRequired: if the clip is shorter than the target duration.
        """
        if not os.path.exists(clip_path):
            raise FileNotFoundError(f"Clip not found: {clip_path}")
            
        cap = cv2.VideoCapture(clip_path)
        if not cap.isOpened():
            cap.release()
            raise FallbackRequired(f"Failed to open video file: {clip_path}")
            
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps <= 0:
            fps = 30.0
            
        clip_duration = total_frames / fps if total_frames > 0 else 0.0
        cap.release()
        
        if clip_duration < target_duration:
            raise FallbackRequired(f"Clip duration ({clip_duration:.2f}s) is shorter than target ({target_duration:.2f}s) for {clip_path}")
            
        # Use PySceneDetect to find the longest stable shot (if the video is < 60s to avoid blocking for too long)
        if clip_duration <= 90.0:
            try:
                scenes = detect(clip_path, ContentDetector(threshold=27.0))
                if scenes:
                    # Filter scenes that are long enough
                    valid_scenes = [(s[0].get_seconds(), s[1].get_seconds()) for s in scenes if (s[1].get_seconds() - s[0].get_seconds()) >= target_duration]
                    if valid_scenes:
                        # Pick the longest valid scene to ensure stability
                        best_scene = max(valid_scenes, key=lambda s: s[1] - s[0])
                    else:
                        # If no scene is long enough, just take the longest scene overall
                        best_scene = max([(s[0].get_seconds(), s[1].get_seconds()) for s in scenes], key=lambda s: s[1] - s[0])
                else:
                    best_scene = (0.0, clip_duration)
            except Exception as e:
                logger.warning(f"PySceneDetect failed for {clip_path}: {e}")
                best_scene = (0.0, clip_duration)
        else:
            best_scene = (0.0, clip_duration)
        
        # Calculate safe margins inside the best scene
        safe_start = best_scene[0] + self.edge_margin_sec
        safe_end = best_scene[1] - self.edge_margin_sec
        
        # If margins make it too short, ignore margins
        if (safe_end - safe_start) < target_duration:
            safe_start = best_scene[0]
            safe_end = best_scene[1]
            
        # Center the target duration window within the best stable scene
        available_duration = safe_end - safe_start
        if available_duration <= target_duration:
            in_point = safe_start
        else:
            padding = (available_duration - target_duration) / 2.0
            in_point = safe_start + padding
            
        out_point = in_point + target_duration
        
        # Ensure we don't exceed clip bounds due to floating point math
        out_point = min(out_point, clip_duration)
        in_point = max(0.0, out_point - target_duration)
        
        return in_point, out_point
