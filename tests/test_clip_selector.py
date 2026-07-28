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
    
def test_fallback_required(tmp_path):
    video_path = str(tmp_path / "dummy_short.mp4")
    create_dummy_video(video_path, 2.0)
    
    service = ClipSelectorService()
    
    with pytest.raises(FallbackRequired):
        service.find_best_subsegment(video_path, 3.0)
