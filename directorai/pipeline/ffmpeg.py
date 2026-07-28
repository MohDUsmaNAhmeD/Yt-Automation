import asyncio
import os
import sys
import logging
import shutil
import subprocess
import tempfile
from typing import Dict, List, Optional, Tuple

from directorai.core.models import SelectedClip, TimelineClip

logger = logging.getLogger(__name__)

# Candidate hardware encoders, in preference order, mapped to their quality
# flags. Each is validated with a real trial encode before use: appearing in
# `ffmpeg -encoders` only means it was compiled in, not that the machine has
# the device. VAAPI is deliberately excluded - it needs explicit device setup
# and a format conversion in the filter chain, so it isn't a drop-in swap.
_HW_ENCODER_CANDIDATES: List[Tuple[str, List[str]]] = [
    ("h264_nvenc", ["-preset", "p4", "-rc", "vbr", "-cq", "23"]),
    ("h264_qsv", ["-global_quality", "23"]),
    ("h264_videotoolbox", ["-q:v", "60"]),
]

_SOFTWARE_ENCODER: Tuple[str, List[str]] = ("libx264", ["-preset", "fast", "-crf", "23"])

# Cache the probe result: it shells out, and the answer can't change mid-process.
_encoder_cache: Dict[str, Tuple[str, List[str]]] = {}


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


def _available_encoders() -> str:
    try:
        result = subprocess.run(
            [_get_ffmpeg(), "-hide_banner", "-encoders"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=_subprocess_env(),
            timeout=30,
        )
        return result.stdout.decode("utf-8", errors="replace")
    except Exception as e:
        logger.warning(f"Could not list ffmpeg encoders: {e}")
        return ""


def _encoder_works(encoder: str, extra_args: List[str]) -> bool:
    """Trial-encode a tiny synthetic clip to confirm the encoder really runs."""
    cmd = [
        _get_ffmpeg(), "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", "testsrc=duration=0.2:size=128x128:rate=10",
        "-c:v", encoder, *extra_args,
        "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=_subprocess_env(),
            timeout=60,
        )
        return result.returncode == 0
    except Exception:
        return False


def resolve_video_encoder() -> Tuple[str, List[str]]:
    """
    Returns (encoder_name, quality_args), preferring hardware when it actually
    works on this machine and falling back to libx264 otherwise.
    """
    if "selected" in _encoder_cache:
        return _encoder_cache["selected"]

    from directorai.infrastructure.config import get_settings
    settings = get_settings()

    selected = _SOFTWARE_ENCODER

    if settings.hw_encode_enabled:
        listing = _available_encoders()

        if settings.hw_encode_device:
            # Explicit override: honour it, but still verify so a bad value
            # fails here with a clear log rather than mid-render.
            forced = settings.hw_encode_device
            forced_args = next(
                (args for name, args in _HW_ENCODER_CANDIDATES if name == forced), []
            )
            if forced in listing and _encoder_works(forced, forced_args):
                selected = (forced, forced_args)
            else:
                logger.warning(
                    f"Configured hw_encode_device '{forced}' is not usable here; "
                    "falling back to libx264."
                )
        else:
            for name, args in _HW_ENCODER_CANDIDATES:
                if name in listing and _encoder_works(name, args):
                    selected = (name, args)
                    break

    if selected[0] == _SOFTWARE_ENCODER[0]:
        logger.info("Using software encoder libx264.")
    else:
        logger.info(f"Using hardware encoder {selected[0]}.")

    _encoder_cache["selected"] = selected
    return selected


class FFmpegService:
    """
    Non-blocking wrapper around FFmpeg to slice B-roll segments.
    """
    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        os.makedirs(self.output_dir, exist_ok=True)

    async def _run(self, cmd: List[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
        """Runs an ffmpeg command off the event loop."""
        loop = asyncio.get_running_loop()

        def _invoke():
            return subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=_subprocess_env(),
                timeout=timeout,
            )

        return await loop.run_in_executor(None, _invoke)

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
            process = await self._run(cmd, timeout=120)
            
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
        Renders the timeline to a single file.

        Dispatches to the configured engine. 'parallel' normalizes clips
        concurrently then joins them; 'filtergraph' is the original monolithic
        single-pass render, kept because a bad render can look plausible instead
        of erroring, so we want a known-good path to fall back to.
        """
        if not timeline.clips:
            logger.warning("Timeline has no clips. Nothing to render.")
            return None

        from directorai.infrastructure.config import get_settings
        settings = get_settings()

        if settings.render_engine == "filtergraph":
            logger.info("Rendering with legacy 'filtergraph' engine.")
            return await self._render_filtergraph(
                timeline, output_filename, width, height, fps, subtitle_path
            )

        try:
            return await self._render_parallel(
                timeline, output_filename, width, height, fps, subtitle_path
            )
        except Exception as e:
            logger.error(
                f"Parallel render failed ({e}); retrying with the legacy filtergraph engine.",
                exc_info=True,
            )
            return await self._render_filtergraph(
                timeline, output_filename, width, height, fps, subtitle_path
            )

    # ------------------------------------------------------------------
    # Parallel engine
    # ------------------------------------------------------------------

    async def _render_parallel(
        self,
        timeline: 'Timeline',
        output_filename: str,
        width: int,
        height: int,
        fps: int,
        subtitle_path: Optional[str],
    ) -> Optional[str]:
        """
        Three stages:
          1. Normalize every clip to identical codec/resolution/fps, concurrently.
          2. Join them - stream-copy concat when every cut is hard, xfade when
             crossfades are present.
          3. Mux the voiceover and burn subtitles if requested.
        """
        from directorai.infrastructure.config import get_settings
        settings = get_settings()

        output_path = os.path.join(self.output_dir, output_filename)
        work_dir = tempfile.mkdtemp(prefix="render_", dir=self.output_dir)

        try:
            normalized = await self._normalize_clips(
                timeline.clips, work_dir, width, height, fps, settings
            )
            if normalized is None:
                return None

            has_transitions = any(c.transition_in for c in timeline.clips)
            joined_path = os.path.join(work_dir, "joined.mp4")

            if has_transitions:
                ok = await self._join_with_transitions(
                    timeline.clips, normalized, joined_path, width, height, fps, settings
                )
            else:
                ok = await self._join_with_concat_demuxer(normalized, joined_path)

            if not ok:
                return None

            return await self._finalize(
                joined_path=joined_path,
                output_path=output_path,
                voiceover_path=timeline.voiceover_path,
                subtitle_path=subtitle_path,
                settings=settings,
            )
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    async def _normalize_clips(
        self,
        clips: List[TimelineClip],
        work_dir: str,
        width: int,
        height: int,
        fps: int,
        settings,
    ) -> Optional[List[str]]:
        """
        Re-encodes each clip to a uniform format so they can be joined without
        another full re-encode. Runs concurrently, bounded so we don't spawn one
        ffmpeg per clip on a small box.
        """
        encoder, encoder_args = resolve_video_encoder()
        crop_ratio = settings.auto_crop_percent
        semaphore = asyncio.Semaphore(max(1, settings.render_normalize_concurrency))

        async def normalize(index: int, clip: TimelineClip) -> Optional[str]:
            out_path = os.path.join(work_dir, f"norm_{index:04d}.mp4")
            duration = clip.out_point - clip.in_point
            vf = (
                f"crop=in_w*{crop_ratio}:in_h*{crop_ratio},"
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},setsar=1,fps={fps}"
            )
            cmd = [
                _get_ffmpeg(), "-hide_banner", "-loglevel", "error",
                "-ss", str(clip.in_point),
                "-t", str(duration),
                "-i", clip.source_path,
                "-vf", vf,
                "-an",
                "-c:v", encoder, *encoder_args,
                "-pix_fmt", "yuv420p",
                "-y", out_path,
            ]

            async with semaphore:
                process = await self._run(cmd, timeout=600)

            if process.returncode != 0:
                err = process.stderr.decode("utf-8", errors="replace").strip()
                logger.error(
                    f"Normalize failed for clip {index} ({clip.source_path}): {err[-500:]}"
                )
                return None
            return out_path

        results = await asyncio.gather(
            *(normalize(i, clip) for i, clip in enumerate(clips))
        )

        if any(r is None for r in results):
            logger.error("One or more clips failed to normalize; aborting render.")
            return None

        return list(results)

    async def _join_with_concat_demuxer(self, normalized: List[str], joined_path: str) -> bool:
        """
        Fast path: all clips are already identical, so concatenate without
        touching the pixels.
        """
        list_path = os.path.join(os.path.dirname(joined_path), "concat.txt")
        with open(list_path, "w", encoding="utf-8") as handle:
            for path in normalized:
                # Escape single quotes per the concat demuxer's syntax.
                escaped = path.replace("'", "'\\''")
                handle.write(f"file '{escaped}'\n")

        cmd = [
            _get_ffmpeg(), "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0",
            "-i", list_path,
            "-c", "copy",
            "-y", joined_path,
        ]
        process = await self._run(cmd, timeout=600)
        if process.returncode != 0:
            err = process.stderr.decode("utf-8", errors="replace").strip()
            logger.error(f"Concat demuxer join failed: {err[-500:]}")
            return False
        return True

    async def _join_with_transitions(
        self,
        clips: List[TimelineClip],
        normalized: List[str],
        joined_path: str,
        width: int,
        height: int,
        fps: int,
        settings,
    ) -> bool:
        """
        Folds the clips together left to right, using xfade where a clip has a
        transition and concat where it doesn't.

        Each crossfaded clip carries handle footage (its media is longer than its
        timeline slot by the transition duration), so the overlap consumes the
        handle and total duration still equals the sum of the slots. That's what
        keeps the picture in sync with the voiceover.
        """
        encoder, encoder_args = resolve_video_encoder()

        cmd = [_get_ffmpeg(), "-hide_banner", "-loglevel", "error"]
        for path in normalized:
            cmd.extend(["-i", path])

        durations = [c.out_point - c.in_point for c in clips]

        filter_parts: List[str] = []
        current_label = "0:v"
        accumulated = durations[0]

        for i in range(1, len(clips)):
            transition = clips[i].transition_in
            next_label = f"j{i}"

            if transition and transition.duration > 0:
                offset = max(0.0, accumulated - transition.duration)
                filter_parts.append(
                    f"[{current_label}][{i}:v]"
                    f"xfade=transition=fade:duration={transition.duration}:offset={offset:.6f}"
                    f"[{next_label}]"
                )
                accumulated = accumulated + durations[i] - transition.duration
            else:
                filter_parts.append(
                    f"[{current_label}][{i}:v]concat=n=2:v=1:a=0[{next_label}]"
                )
                accumulated += durations[i]

            current_label = next_label

        filter_complex = ";".join(filter_parts)
        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", f"[{current_label}]",
            "-c:v", encoder, *encoder_args,
            "-pix_fmt", "yuv420p",
            "-r", str(fps),
            "-y", joined_path,
        ])

        logger.info(
            f"Joining {len(clips)} clips with "
            f"{sum(1 for c in clips if c.transition_in)} crossfade(s); "
            f"expected duration {accumulated:.2f}s"
        )

        process = await self._run(cmd, timeout=1800)
        if process.returncode != 0:
            err = process.stderr.decode("utf-8", errors="replace").strip()
            logger.error(f"Transition join failed: {err[-1000:]}")
            return False
        return True

    async def _finalize(
        self,
        joined_path: str,
        output_path: str,
        voiceover_path: Optional[str],
        subtitle_path: Optional[str],
        settings,
    ) -> Optional[str]:
        """
        Adds the voiceover and burns subtitles. Video is stream-copied unless
        subtitles have to be burned in, which requires touching the pixels.
        """
        burn_subs = bool(subtitle_path) and settings.subtitle_mode == "burn"

        if not burn_subs and not voiceover_path:
            shutil.move(joined_path, output_path)
            logger.info(f"Successfully rendered timeline to {output_path}")
            return output_path

        cmd = [_get_ffmpeg(), "-hide_banner", "-loglevel", "error", "-i", joined_path]
        if voiceover_path:
            cmd.extend(["-i", voiceover_path])

        if burn_subs:
            encoder, encoder_args = resolve_video_encoder()
            safe_sub_path = subtitle_path.replace('\\', '/').replace(':', '\\:')
            style = (
                f"Fontname={settings.subtitle_font},"
                f"Fontsize={settings.subtitle_font_size},"
                f"Outline={settings.subtitle_outline},"
                f"Shadow={settings.subtitle_shadow},"
                f"MarginV={settings.subtitle_margin_v},"
                f"Alignment={settings.subtitle_alignment}"
            )
            cmd.extend([
                "-vf", f"subtitles='{safe_sub_path}':force_style='{style}'",
                "-c:v", encoder, *encoder_args,
                "-pix_fmt", "yuv420p",
            ])
        else:
            cmd.extend(["-c:v", "copy"])

        cmd.extend(["-map", "0:v"])
        if voiceover_path:
            cmd.extend(["-map", "1:a", "-c:a", "aac", "-b:a", "192k"])

        cmd.extend(["-y", output_path])

        process = await self._run(cmd, timeout=1800)
        if process.returncode != 0:
            err = process.stderr.decode("utf-8", errors="replace").strip()
            logger.error(f"Final mux failed: {err[-1000:]}")
            return None

        logger.info(f"Successfully rendered timeline to {output_path}")
        return output_path

    # ------------------------------------------------------------------
    # Legacy engine (single monolithic filter_complex)
    # ------------------------------------------------------------------

    async def _render_filtergraph(self, timeline: 'Timeline', output_filename: str = "output.mp4", width: int = 1920, height: int = 1080, fps: int = 30, subtitle_path: Optional[str] = None) -> Optional[str]:
        """
        Renders the entire timeline using ffmpeg filter_complex.
        Scales/crops all clips to target resolution/fps, concats them, and muxes with voiceover.

        Retained as a fallback for the parallel engine. Note that this path
        ignores transitions - every cut is hard.
        """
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
            process = await self._run(cmd)
            
            if process.returncode != 0:
                err_text = process.stderr.decode('utf-8', errors='replace').strip()
                logger.error(f"FFmpeg render failed (exit {process.returncode}): {err_text[-1000:]}")
                return None
                
            logger.info(f"Successfully rendered timeline to {output_path}")
            return output_path
            
        except Exception as e:
            logger.error(f"FFmpeg render exception: {e}", exc_info=True)
            return None
