import logging
import cv2
import os
from typing import List, Tuple, Optional
from scenedetect import detect, ContentDetector

logger = logging.getLogger(__name__)

class FallbackRequired(Exception):
    """Raised when a clip cannot be trimmed to the target duration."""
    pass

class ClipSelectorService:
    def __init__(self):
        # We avoid the first and last 0.5s to skip intros/outros/watermarks
        self.edge_margin_sec = 0.5

        # --- Motion scoring tunables ---
        # How many frames per second to sample when measuring motion. We do not
        # need every frame: 4/sec is enough to tell a locked-off shot from a
        # pan, at a fraction of the decode cost.
        self.motion_samples_per_sec = 4.0
        # Hard cap on sampled frames so a long source video can't stall a job.
        self.motion_max_samples = 1200
        # Frames are downscaled to this size before differencing. Motion is a
        # low-frequency signal, so tiny frames measure it just as well and are
        # dramatically cheaper.
        self.motion_frame_width = 64
        self.motion_frame_height = 36
        # Step between candidate windows when sliding across the scene.
        self.motion_window_step_sec = 0.25
        # A candidate window must beat the centered default by this relative
        # margin to be chosen. This keeps behaviour stable on clips with
        # effectively uniform motion (including static/black footage), where
        # differences are just noise and centering is the better default.
        self.motion_min_relative_gain = 0.15

    def find_best_subsegment(self, clip_path: str, target_duration: float) -> Tuple[float, float]:
        """
        Finds the best sub-segment of target_duration inside the clip.

        Selection is two-stage: PySceneDetect picks the most stable shot, then a
        motion-magnitude pass picks the highest-motion window of the target
        duration *within* that shot. This favours footage where something is
        actually happening over an incidental static moment.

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

        available_duration = safe_end - safe_start

        if available_duration <= target_duration:
            # Only one possible window; nothing to score.
            in_point = safe_start
        else:
            # Default to the centered window, then let motion scoring move it
            # only if it finds a meaningfully livelier alternative.
            padding = (available_duration - target_duration) / 2.0
            in_point = safe_start + padding

            motion_in_point = self._find_highest_motion_window(
                clip_path=clip_path,
                fps=fps,
                search_start=safe_start,
                search_end=safe_end,
                target_duration=target_duration,
                default_in_point=in_point,
            )
            if motion_in_point is not None:
                in_point = motion_in_point

        out_point = in_point + target_duration

        # Ensure we don't exceed clip bounds due to floating point math
        out_point = min(out_point, clip_duration)
        in_point = max(0.0, out_point - target_duration)

        return in_point, out_point

    def _find_highest_motion_window(
        self,
        clip_path: str,
        fps: float,
        search_start: float,
        search_end: float,
        target_duration: float,
        default_in_point: float,
    ) -> Optional[float]:
        """
        Slides a target_duration window across [search_start, search_end] and
        returns the in-point of the window with the highest mean motion.

        Returns None when motion scoring can't improve on the centered default,
        so the caller keeps its existing behaviour. This is the case for static
        footage, decode failures, and clips too short to sample meaningfully.
        """
        try:
            samples = self._sample_motion(clip_path, fps, search_start, search_end)
        except Exception as e:
            logger.warning(f"Motion sampling failed for {clip_path}: {e}")
            return None

        if len(samples) < 2:
            return None

        # If the whole scene is essentially motionless, every window ties and
        # scoring would just amplify noise. Keep the centered window.
        peak = max(score for _, score in samples)
        if peak <= 1e-6:
            return None

        default_score = self._score_window(samples, default_in_point, target_duration)
        # Require a real improvement over centering, not a rounding difference.
        threshold = default_score * (1.0 + self.motion_min_relative_gain)

        best_in_point: Optional[float] = None
        best_score = threshold

        step = self.motion_window_step_sec
        latest_start = search_end - target_duration
        candidate = search_start
        while candidate <= latest_start + 1e-9:
            score = self._score_window(samples, candidate, target_duration)
            if score > best_score:
                best_score = score
                best_in_point = candidate
            candidate += step

        if best_in_point is None:
            return None

        logger.debug(
            f"Motion scoring moved in-point {default_in_point:.2f}s -> {best_in_point:.2f}s "
            f"(score {default_score:.4f} -> {best_score:.4f}) for {os.path.basename(clip_path)}"
        )
        return best_in_point

    def _sample_motion(
        self, clip_path: str, fps: float, start: float, end: float
    ) -> List[Tuple[float, float]]:
        """
        Returns [(timestamp_sec, motion_score)] sampled across [start, end].

        Motion score is the mean absolute difference between consecutive
        downscaled grayscale samples - a cheap proxy for how much the frame is
        changing, which captures both subject movement and camera movement.
        """
        cap = cv2.VideoCapture(clip_path)
        if not cap.isOpened():
            cap.release()
            return []

        samples: List[Tuple[float, float]] = []
        try:
            # Sample every Nth frame rather than seeking per sample: sequential
            # grab() is far cheaper and more reliable than repeated seeks.
            stride = max(1, int(round(fps / self.motion_samples_per_sec)))

            span = max(0.0, end - start)
            max_samples = min(
                self.motion_max_samples,
                max(2, int(span * self.motion_samples_per_sec) + 1),
            )

            start_frame = max(0, int(start * fps))
            if start_frame > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

            end_frame = int(end * fps)
            frame_index = start_frame
            previous = None

            while len(samples) < max_samples and frame_index <= end_frame:
                ok, frame = cap.read()
                if not ok:
                    break

                small = cv2.resize(
                    frame,
                    (self.motion_frame_width, self.motion_frame_height),
                    interpolation=cv2.INTER_AREA,
                )
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

                if previous is not None:
                    diff = cv2.absdiff(gray, previous)
                    samples.append((frame_index / fps, float(diff.mean())))
                previous = gray

                # Skip ahead to the next sample point without decoding.
                for _ in range(stride - 1):
                    if not cap.grab():
                        frame_index = end_frame + 1
                        break
                    frame_index += 1
                frame_index += 1
        finally:
            cap.release()

        return samples

    def _score_window(
        self, samples: List[Tuple[float, float]], window_start: float, duration: float
    ) -> float:
        """Mean motion of all samples falling inside the window."""
        window_end = window_start + duration
        total = 0.0
        count = 0
        for timestamp, score in samples:
            if window_start <= timestamp <= window_end:
                total += score
                count += 1
        if count == 0:
            return 0.0
        return total / count
