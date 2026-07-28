import pytest
import os
import cv2
import numpy as np
from directorai.pipeline.clip_selector import ClipSelectorService, FallbackRequired

def create_dummy_video(path, duration_sec, fps=30):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(path, fourcc, fps, (640, 480))
    for _ in range(int(duration_sec * fps)):
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        out.write(frame)
    out.release()

def test_find_best_subsegment(tmp_path):
    video_path = str(tmp_path / "dummy.mp4")
    create_dummy_video(video_path, 5.0)
    
    service = ClipSelectorService()
    
    # 5 second clip, 0.5s margins -> 4s available. Target 2s.
    in_point, out_point = service.find_best_subsegment(video_path, 2.0)
    
    # It should pick a 2s window somewhere in the middle
    assert (out_point - in_point) == 2.0
    assert in_point >= 0.5
    assert out_point <= 4.5
    
def create_video_with_motion_burst(path, duration_sec, burst_start, burst_end, fps=30):
    """
    Writes a video that is static except for a fast-moving square between
    burst_start and burst_end, so we can assert motion scoring finds it.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(path, fourcc, fps, (640, 480))
    total = int(duration_sec * fps)
    for i in range(total):
        t = i / fps
        # Mid-gray base so the moving square is a large luminance delta.
        frame = np.full((480, 640, 3), 128, dtype=np.uint8)
        if burst_start <= t <= burst_end:
            x = int((i * 37) % 540)
            frame[180:300, x:x + 100] = 255
        out.write(frame)
    out.release()


def test_motion_scoring_prefers_high_motion_window(tmp_path):
    video_path = str(tmp_path / "motion.mp4")
    # 10s clip, motion only in the last third (6.5s - 9.5s).
    create_video_with_motion_burst(video_path, 10.0, 6.5, 9.5)

    service = ClipSelectorService()
    in_point, out_point = service.find_best_subsegment(video_path, 2.0)

    assert round(out_point - in_point, 3) == 2.0
    # The centered default would be ~4.0s. Motion scoring should pull the
    # window into the burst instead.
    assert in_point > 5.5, f"expected window inside motion burst, got {in_point:.2f}s"


def test_static_video_keeps_centered_window(tmp_path):
    video_path = str(tmp_path / "static.mp4")
    create_dummy_video(video_path, 10.0)

    service = ClipSelectorService()
    in_point, out_point = service.find_best_subsegment(video_path, 2.0)

    assert round(out_point - in_point, 3) == 2.0
    # No motion anywhere means no reason to move off center.
    assert 3.5 <= in_point <= 4.5, f"expected centered window, got {in_point:.2f}s"


def test_fallback_required(tmp_path):
    video_path = str(tmp_path / "dummy_short.mp4")
    create_dummy_video(video_path, 2.0)
    
    service = ClipSelectorService()
    
    with pytest.raises(FallbackRequired):
        service.find_best_subsegment(video_path, 3.0)
