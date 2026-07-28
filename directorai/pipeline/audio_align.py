import logging
import difflib
import asyncio
from typing import List, Dict, Any, Optional
from directorai.core.models import Beat, Caption

logger = logging.getLogger(__name__)

class AudioAlignService:
    def __init__(self, model_name: str = "base"):
        self.model_name = model_name
        self._model = None

    def _load_model(self):
        if self._model is None:
            import whisper
            logger.info(f"Loading Whisper model '{self.model_name}'...")
            # Loads the model into memory. On first run, it downloads it.
            self._model = whisper.load_model(self.model_name)
        return self._model

    def transcribe_audio(self, audio_path: str) -> List[Dict[str, Any]]:
        """
        Transcribes the audio file with word-level timestamps enabled.
        Returns segments where each segment can contain word-level boundaries
        in addition to 'text', 'start', and 'end' at the segment level.
        """
        model = self._load_model()
        logger.info(f"Transcribing {audio_path} with word-level timestamps...")
        
        # word_timestamps=True enables per-word time boundaries inside each segment.
        # This gives us real word boundaries instead of character-count interpolation.
        result = model.transcribe(audio_path, word_timestamps=True)
        
        segments = result.get("segments", [])
        logger.info(f"Transcription complete. Found {len(segments)} segments.")
        return segments

    def build_captions_from_transcript(
        self, transcript_segments: List[Dict[str, Any]]
    ) -> List[Caption]:
        """
        Builds Caption objects from Whisper transcript segments.
        Uses word_timestamps if available; falls back to char-duration interpolation
        if not present.
        """
        captions = []
        
        for seg in transcript_segments:
            text = seg["text"].strip()
            if not text:
                continue
            
            seg_start = seg["start"]
            seg_end = seg["end"]
            
            # Check if word_timestamps are present (newer Whisper versions).
            if "words" in seg and seg["words"]:
                # Use real word boundaries from Whisper.
                for word_obj in seg["words"]:
                    word_text = word_obj.get("word", "").strip()
                    if word_text:
                        captions.append(
                            Caption(
                                text=word_text,
                                start_time=word_obj.get("start", seg_start),
                                end_time=word_obj.get("end", seg_end),
                            )
                        )
            else:
                # Fallback: interpolate word timings across the segment duration.
                words = text.split()
                if not words:
                    continue
                seg_duration = seg_end - seg_start
                word_duration = seg_duration / len(words)
                
                for i, word in enumerate(words):
                    captions.append(
                        Caption(
                            text=word,
                            start_time=seg_start + (i * word_duration),
                            end_time=seg_start + ((i + 1) * word_duration),
                        )
                    )
        
        logger.info(f"Built {len(captions)} Caption objects from transcript")
        return captions

    def generate_srt(self, transcript_segments: List[Dict[str, Any]], output_path: str):
        """Converts transcript segments into 2-word SRT captions using real word boundaries."""
        def format_time(seconds: float) -> str:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            secs = int(seconds % 60)
            ms = int((seconds - int(seconds)) * 1000)
            return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"

        srt_entries = []
        entry_idx = 1

        captions = self.build_captions_from_transcript(transcript_segments)
        
        # Group captions into 2-word chunks for readability.
        for i in range(0, len(captions), 2):
            chunk_captions = captions[i:i+2]
            if not chunk_captions:
                continue
            
            chunk_text = " ".join([c.text for c in chunk_captions])
            chunk_start = chunk_captions[0].start_time
            chunk_end = chunk_captions[-1].end_time
            
            srt_entries.append((entry_idx, chunk_start, chunk_end, chunk_text))
            entry_idx += 1

        with open(output_path, "w", encoding="utf-8") as f:
            for idx, start, end, text in srt_entries:
                f.write(f"{idx}\n{format_time(start)} --> {format_time(end)}\n{text}\n\n")
        logger.info(f"Subtitles saved to {output_path} ({len(srt_entries)} entries)")

    def align_script_to_audio(self, beats: List[Beat], transcript_segments: List[Dict[str, Any]]) -> List[Beat]:
        """
        Fuzzily matches Beat.narrative_text to transcript segments to determine 
        start_time and end_time for each beat.
        """
        if not beats:
            return []
            
        if not transcript_segments:
            logger.warning("No transcript segments provided. Cannot align beats.")
            return beats

        # Flatten transcript into a list of words with their corresponding segment timing
        # For simplicity without whisperX word-level timestamps, we'll map chars/words 
        # roughly to the segment duration.
        
        full_transcript = " ".join([seg["text"].strip() for seg in transcript_segments])
        
        # Build a char index to timestamp map
        char_to_time = {}
        current_idx = 0
        for seg in transcript_segments:
            text = seg["text"].strip() + " "
            duration = seg["end"] - seg["start"]
            char_duration = duration / max(1, len(text))
            
            for i, char in enumerate(text):
                char_to_time[current_idx + i] = seg["start"] + (i * char_duration)
            current_idx += len(text)
            
        max_idx = current_idx

        search_start_idx = 0
        for beat in beats:
            text_to_match = beat.narrative_text.lower()
            if not text_to_match.strip():
                continue
                
            matcher = difflib.SequenceMatcher(None, full_transcript.lower(), text_to_match)
            match = matcher.find_longest_match(search_start_idx, len(full_transcript), 0, len(text_to_match))
            
            if match.size > 0:
                start_char_idx = match.a
                end_char_idx = match.a + match.size - 1
                
                beat.start_time = char_to_time.get(start_char_idx, char_to_time.get(0, 0.0))
                beat.end_time = char_to_time.get(end_char_idx, char_to_time.get(max_idx - 1, transcript_segments[-1]["end"]))
                search_start_idx = end_char_idx
            else:
                logger.warning(f"Could not find a good match for beat {beat.id}: '{beat.narrative_text}'")
                prev_end = search_start_idx
                prev_time = char_to_time.get(prev_end, 0.0)
                beat.start_time = prev_time
                beat.end_time = prev_time + 3.0
                
        return beats
