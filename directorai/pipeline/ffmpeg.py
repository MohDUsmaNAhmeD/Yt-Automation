import asyncio
import os
import sys
import logging
import shutil
import subprocess
from typing import Optional

from directorai.core.models import SelectedClip

logger = logging.getLogger(__name__)

def _get_ffmpeg() -> str:
    """Resolve the full path to ffmpeg, raising clearly if not found."""
    path = shutil.which("ffmpeg")
    if not path:
        raise RuntimeError(
            "ffmpeg not found in PATH. Install FFmpeg and ensure it is on your system PATH."
        )
    return path

def _subprocess_env() -> dict:
    """Return env dict that always includes the current process PATH."""
    env = os.environ.copy()
    # On Windows, asyncio subprocesses may not inherit PATH — ensure they do.
    env.setdefault("PATH", os.environ.get("PATH", ""))
    return env

class FFmpegService:
    """
    Non-blocking wrapper around FFmpeg to slice B-roll segments.
    """
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    async def trim_clip(self, source_path: str, clip_metadata: SelectedClip) -> Optional[str]:
        """
        Extracts the required 2-4 second slice from the source video.
        Uses `-c copy` where possible for speed without re-encoding.
        """
        output_filename = f"beat_{clip_metadata.beat_id}_trimmed.mp4"
        output_path = os.path.join(self.output_dir, output_filename)
        
        # If we've already trimmed this beat (resume scenario), skip
        if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            logger.info(f"Trimmed clip already exists: {output_path}")
            clip_metadata.local_path = output_path
            clip_metadata.status = "completed"
            return output_path
            
        clip_metadata.status = "trimming"
        
        # Build ffmpeg command
        # -ss: start time, -i: input, -t: duration, -c copy: stream copy, -y: overwrite
        ffmpeg_bin = _get_ffmpeg()
        cmd = [
            ffmpeg_bin,
            "-ss", str(clip_metadata.start_time_sec),
            "-i", source_path,
            "-t", str(clip_metadata.duration_sec),
            "-c", "copy",
            "-y",
            output_path
        ]
        
        logger.info(f"Running FFmpeg trim: {' '.join(cmd)}")
        
        try:
            loop = asyncio.get_running_loop()
            
            def _run_trim():
                return subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=_subprocess_env(),
                    timeout=120
                )
                
            process = await loop.run_in_executor(None, _run_trim)
            
            if process.returncode != 0:
                err_text = process.stderr.decode('utf-8', errors='replace').strip()
                logger.error(f"FFmpeg trim failed (exit {process.returncode}): {err_text[-500:]}")
                clip_metadata.status = "failed"
                return None
                
            logger.info(f"Successfully trimmed to {output_path}")
            clip_metadata.local_path = output_path
            clip_metadata.status = "completed"
            return output_path
            
        except subprocess.TimeoutExpired:
            logger.error(f"FFmpeg trim timed out for {source_path}")
            clip_metadata.status = "failed"
            return None
        except Exception as e:
            logger.error(f"FFmpeg trim subprocess error: {e}", exc_info=True)
            clip_metadata.status = "failed"
            return None

    async def render_timeline(self, timeline: 'Timeline', output_filename: str = "output.mp4", width: int = 1920, height: int = 1080, fps: int = 30, subtitle_path: Optional[str] = None) -> Optional[str]:
        """
        Renders the entire timeline using ffmpeg filter_complex.
        Scales/crops all clips to target resolution/fps, concats them, and muxes with voiceover.
        """
        if not timeline.clips:
            logger.warning("Timeline has no clips. Nothing to render.")
            return None
            
        from directorai.infrastructure.config import get_settings
        settings = get_settings()
            
        output_path = os.path.join(self.output_dir, output_filename)
        
        # Build inputs
        cmd = [_get_ffmpeg()]
        for clip in timeline.clips:
            cmd.extend([
                "-ss", str(clip.in_point),
                "-t", str(clip.out_point - clip.in_point),
                "-i", clip.source_path
            ])
            
        # Add voiceover as the last input
        if timeline.voiceover_path:
            cmd.extend(["-i", timeline.voiceover_path])
            
        # Build filter_complex
        filter_str = ""
        crop_ratio = settings.auto_crop_percent
        
        for i in range(len(timeline.clips)):
            # Crop -> Scale -> Fix Aspect Ratio -> FPS
            # Crop the edges first to remove watermarks, then scale up
            filter_str += (
                f"[{i}:v]crop=in_w*{crop_ratio}:in_h*{crop_ratio},"
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},setsar=1,fps={fps}[v{i}];"
            )
            
        # Concat all normalized video streams
        concat_inputs = "".join([f"[v{i}]" for i in range(len(timeline.clips))])
        
        if subtitle_path and settings.subtitle_mode == "burn":
            # Windows path handling for FFmpeg subtitles filter
            safe_sub_path = subtitle_path.replace('\\', '/').replace(':', '\\:')
            
            # Build style string
            style = (
                f"Fontname={settings.subtitle_font},"
                f"Fontsize={settings.subtitle_font_size},"
                f"Outline={settings.subtitle_outline},"
                f"Shadow={settings.subtitle_shadow},"
                f"MarginV={settings.subtitle_margin_v},"
                f"Alignment={settings.subtitle_alignment}"
            )
            
            filter_str += f"{concat_inputs}concat=n={len(timeline.clips)}:v=1:a=0,subtitles='{safe_sub_path}':force_style='{style}'[vout]"
        else:
            filter_str += f"{concat_inputs}concat=n={len(timeline.clips)}:v=1:a=0[vout]"
        
        cmd.extend(["-filter_complex", filter_str])
        
        # Map outputs
        cmd.extend(["-map", "[vout]"])
        
        if timeline.voiceover_path:
            audio_idx = len(timeline.clips)
            cmd.extend(["-map", f"{audio_idx}:a"])
            
        cmd.extend([
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", "fast",
            "-crf", "23"
        ])
        
        if timeline.voiceover_path:
            cmd.extend(["-c:a", "aac", "-b:a", "192k"])
            
        cmd.extend(["-y", output_path])
        
        logger.info(f"Running FFmpeg render: {' '.join(cmd)}")
        
        try:
            loop = asyncio.get_running_loop()
            
            def _run_render():
                return subprocess.run(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=_subprocess_env()
                )
                
            process = await loop.run_in_executor(None, _run_render)
            
            if process.returncode != 0:
                err_text = process.stderr.decode('utf-8', errors='replace').strip()
                logger.error(f"FFmpeg render failed (exit {process.returncode}): {err_text[-1000:]}")
                return None
                
            logger.info(f"Successfully rendered timeline to {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"FFmpeg render exception: {e}", exc_info=True)
            return None
