import logging
import os
import xml.etree.ElementTree as ET
from directorai.core.models import Timeline

logger = logging.getLogger(__name__)

try:
    import opentimelineio as otio
    OTIO_AVAILABLE = True
except ImportError:
    logger.warning("opentimelineio could not be imported. Using pure python fallback for XML and EDL export.")
    OTIO_AVAILABLE = False


def _seconds_to_timecode(seconds: float, fps: float) -> str:
    """Convert seconds to SMPTE timecode (HH:MM:SS:FF)"""
    frames = int(round(seconds * fps))
    ff = frames % int(fps)
    ss = (frames // int(fps)) % 60
    mm = (frames // (int(fps) * 60)) % 60
    hh = (frames // (int(fps) * 3600))
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


class XMLExportService:
    def export_fcpxml(self, timeline: Timeline, output_path: str, fps: float = 30.0):
        """
        Exports the Timeline model to an FCPXML file.
        Uses OpenTimelineIO if available, otherwise falls back to pure Python generation.
        """
        if OTIO_AVAILABLE:
            self._export_fcpxml_otio(timeline, output_path, fps)
        else:
            self._export_fcpxml_native(timeline, output_path, fps)

    def _export_fcpxml_otio(self, timeline: Timeline, output_path: str, fps: float = 30.0):
        logger.info(f"Exporting timeline to FCPXML (using OTIO): {output_path}")
        otio_timeline = otio.schema.Timeline("DirectorAI Generated Timeline")
        
        video_track = otio.schema.Track("Video", kind=otio.schema.TrackKind.Video)
        
        for clip in timeline.clips:
            media_reference = otio.schema.ExternalReference(
                target_url=f"file://{clip.source_path}"
            )
            duration = clip.out_point - clip.in_point
            source_range = otio.opentime.TimeRange(
                start_time=otio.opentime.from_seconds(clip.in_point).rescaled_to(fps),
                duration=otio.opentime.from_seconds(duration).rescaled_to(fps)
            )
            otio_clip = otio.schema.Clip(
                name=f"Beat {clip.beat_id}",
                media_reference=media_reference,
                source_range=source_range
            )
            video_track.append(otio_clip)
            
        otio_timeline.tracks.append(video_track)
        
        if timeline.voiceover_path:
            audio_track = otio.schema.Track("Voiceover", kind=otio.schema.TrackKind.Audio)
            audio_ref = otio.schema.ExternalReference(
                target_url=f"file://{timeline.voiceover_path}"
            )
            total_duration = timeline.clips[-1].timeline_end if timeline.clips else 0.0
            audio_range = otio.opentime.TimeRange(
                start_time=otio.opentime.from_seconds(0.0).rescaled_to(fps),
                duration=otio.opentime.from_seconds(total_duration).rescaled_to(fps)
            )
            audio_clip = otio.schema.Clip(
                name="Voiceover",
                media_reference=audio_ref,
                source_range=audio_range
            )
            audio_track.append(audio_clip)
            otio_timeline.tracks.append(audio_track)
            
        otio.adapters.write_to_file(otio_timeline, output_path, adapter_name="fcpxml")
        logger.info("FCPXML export complete.")

    def _export_fcpxml_native(self, timeline: Timeline, output_path: str, fps: float = 30.0):
        """Pure python FCPXML fallback"""
        logger.info(f"Exporting timeline to FCPXML (native): {output_path}")
        
        root = ET.Element("fcpxml", version="1.8")
        resources = ET.SubElement(root, "resources")
        
        format_id = "r1"
        frame_duration = f"1001/{int(fps*1000)}s" if fps == 29.97 else f"1/{int(fps)}s"
        ET.SubElement(resources, "format", id=format_id, name=f"FFVideoFormat1080p{int(fps)}", 
                      frameDuration=frame_duration, width="1920", height="1080")
        
        asset_ids = {}
        r_idx = 2
        for clip in timeline.clips:
            if clip.source_path not in asset_ids:
                asset_id = f"r{r_idx}"
                asset_ids[clip.source_path] = asset_id
                r_idx += 1
                ET.SubElement(resources, "asset", id=asset_id, name=os.path.basename(clip.source_path),
                              src=f"file://{clip.source_path}", start="0s", hasVideo="1", format=format_id)

        if timeline.voiceover_path:
            asset_id = f"r{r_idx}"
            asset_ids[timeline.voiceover_path] = asset_id
            ET.SubElement(resources, "asset", id=asset_id, name="Voiceover",
                          src=f"file://{timeline.voiceover_path}", start="0s", hasAudio="1")

        library = ET.SubElement(root, "library")
        event = ET.SubElement(library, "event", name="DirectorAI Event")
        project = ET.SubElement(event, "project", name="DirectorAI Generated Timeline")
        sequence = ET.SubElement(project, "sequence", format=format_id)
        spine = ET.SubElement(sequence, "spine")
        
        current_time = 0.0
        for clip in timeline.clips:
            duration = clip.out_point - clip.in_point
            asset_id = asset_ids[clip.source_path]
            ET.SubElement(spine, "clip", name=f"Beat {clip.beat_id}", offset=f"{current_time}s",
                          duration=f"{duration}s", start=f"{clip.in_point}s", format=format_id)
            
            clip_elem = spine[-1]
            video = ET.SubElement(clip_elem, "video", offset="0s", ref=asset_id, duration=f"{duration}s", start=f"{clip.in_point}s")
            current_time += duration
            
        tree = ET.ElementTree(root)
        ET.indent(tree, space="  ", level=0)
        tree.write(output_path, encoding="UTF-8", xml_declaration=True)
        logger.info("FCPXML export complete.")

    def export_edl(self, timeline: Timeline, output_path: str, fps: float = 30.0):
        """
        Exports the Timeline model to a CMX3600 EDL file.
        """
        if OTIO_AVAILABLE:
            self._export_edl_otio(timeline, output_path, fps)
        else:
            self._export_edl_native(timeline, output_path, fps)

    def _export_edl_otio(self, timeline: Timeline, output_path: str, fps: float = 30.0):
        logger.info(f"Exporting timeline to EDL (using OTIO): {output_path}")
        otio_timeline = otio.schema.Timeline("DirectorAI EDL")
        video_track = otio.schema.Track("Video", kind=otio.schema.TrackKind.Video)
        
        for i, clip in enumerate(timeline.clips):
            media_reference = otio.schema.ExternalReference(
                target_url=f"file://{clip.source_path}"
            )
            duration = clip.out_point - clip.in_point
            source_range = otio.opentime.TimeRange(
                start_time=otio.opentime.from_seconds(clip.in_point).rescaled_to(fps),
                duration=otio.opentime.from_seconds(duration).rescaled_to(fps)
            )
            otio_clip = otio.schema.Clip(
                name=f"CLIP_{i}",
                media_reference=media_reference,
                source_range=source_range
            )
            video_track.append(otio_clip)
            
        otio_timeline.tracks.append(video_track)
        otio.adapters.write_to_file(otio_timeline, output_path, adapter_name="cmx_3600")
        logger.info("EDL export complete.")

    def _export_edl_native(self, timeline: Timeline, output_path: str, fps: float = 30.0):
        """Pure python EDL fallback"""
        logger.info(f"Exporting timeline to EDL (native): {output_path}")
        
        lines = [
            "TITLE: DirectorAI EDL",
            "FCM: NON-DROP FRAME",
            ""
        ]
        
        current_time = 0.0
        for i, clip in enumerate(timeline.clips):
            duration = clip.out_point - clip.in_point
            
            src_in = _seconds_to_timecode(clip.in_point, fps)
            src_out = _seconds_to_timecode(clip.out_point, fps)
            rec_in = _seconds_to_timecode(current_time, fps)
            rec_out = _seconds_to_timecode(current_time + duration, fps)
            
            event_num = f"{i+1:03d}"
            # Format: 001 AX V C 00:00:00:00 00:00:03:00 00:00:00:00 00:00:03:00
            lines.append(f"{event_num}  AX       V     C        {src_in} {src_out} {rec_in} {rec_out}")
            lines.append(f"* FROM CLIP NAME: {os.path.basename(clip.source_path)}")
            lines.append("")
            
            current_time += duration
            
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
            
        logger.info("EDL export complete.")
