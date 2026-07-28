import os
import pytest
from directorai.core.models import Timeline, TimelineClip
from directorai.pipeline.xml_export import XMLExportService

otio = pytest.importorskip("opentimelineio")

def test_export_fcpxml(tmp_path):
    timeline = Timeline(voiceover_path="/fake/voiceover.wav")
    
    clip1 = TimelineClip(
        beat_id="1",
        source_path="/fake/clip1.mp4",
        in_point=1.0,
        out_point=3.0,
        timeline_start=0.0,
        timeline_end=2.0
    )
    timeline.clips.append(clip1)
    
    clip2 = TimelineClip(
        beat_id="2",
        source_path="/fake/clip2.mp4",
        in_point=0.5,
        out_point=4.5,
        timeline_start=2.0,
        timeline_end=6.0
    )
    timeline.clips.append(clip2)
    
    export_path = str(tmp_path / "output.fcpxml")
    service = XMLExportService()
    service.export_fcpxml(timeline, export_path)
    
    assert os.path.exists(export_path)
    with open(export_path, "r") as f:
        content = f.read()
        
    assert "fake/clip1.mp4" in content
    assert "fake/clip2.mp4" in content
    assert "fake/voiceover.wav" in content
