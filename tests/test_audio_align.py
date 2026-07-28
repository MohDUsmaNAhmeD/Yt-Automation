import pytest
from directorai.core.models import Beat
from directorai.pipeline.audio_align import AudioAlignService

def test_align_script_to_audio():
    service = AudioAlignService()
    
    beats = [
        Beat(id="1", script_id="s1", order_index=1, narrative_text="This is a dog.", visual_concept="A cute dog."),
        Beat(id="2", script_id="s1", order_index=2, narrative_text="It loves to run in the park.", visual_concept="Dog running.")
    ]
    
    # Mock transcript segments
    transcript_segments = [
        {"start": 0.0, "end": 1.5, "text": "This is a dog."},
        {"start": 1.5, "end": 3.0, "text": " It loves to run in the park."}
    ]
    
    aligned_beats = service.align_script_to_audio(beats, transcript_segments)
    
    assert len(aligned_beats) == 2
    assert aligned_beats[0].start_time == 0.0
    assert aligned_beats[0].end_time >= 1.0  # approximate depending on char math
    
    assert aligned_beats[1].start_time >= 1.0
    assert aligned_beats[1].end_time <= 3.0
