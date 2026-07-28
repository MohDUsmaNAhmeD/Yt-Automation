"""
Manual verification harness for the parallel render engine.

This exists because a bad video render fails quietly: ffmpeg exits 0 and writes
a file that is the wrong length, silent, or missing its crossfades. Run this
after touching anything in pipeline/ffmpeg.py.

    python scripts/verify_render.py
"""
import asyncio
import os
import subprocess
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from directorai.core.models import Timeline, TimelineClip, Transition
from directorai.pipeline.ffmpeg import FFmpegService, resolve_video_encoder
from directorai.infrastructure.config import get_settings

WORK = os.path.join("/tmp", "render_check")
os.makedirs(WORK, exist_ok=True)

COLORS = {
    "red": (0, 0, 220),
    "green": (0, 200, 0),
    "blue": (220, 0, 0),
}

SLOT = 3.0
XFADE = 0.4
EXPECTED_TOTAL = SLOT * 3


def make_source(name, color, duration=5.0, fps=30):
    path = os.path.join(WORK, f"src_{name}.mp4")
    out = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 480))
    for i in range(int(duration * fps)):
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:, :] = color
        x = int((i * 11) % 540)
        frame[200:280, x:x + 100] = (255, 255, 255)
        out.write(frame)
    out.release()
    return path


def make_voiceover(duration):
    path = os.path.join(WORK, "vo.m4a")
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi",
         "-i", f"sine=frequency=440:duration={duration}",
         "-c:a", "aac", "-y", path],
        check=True,
    )
    return path


def probe(path):
    """Returns (duration_sec, frame_count, fps, has_audio)."""
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", path],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    text = result.stdout.decode("utf-8", errors="replace")
    return (frames / fps if fps else 0.0), frames, fps, "Audio:" in text


def frame_at(path, seconds):
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ok, frame = cap.read()
    cap.release()
    return frame if ok else None


def build_timeline(sources, voiceover, with_transitions):
    """Three equal slots; clips 2 and 3 crossfade in, carrying handles."""
    clips = []
    t = 0.0
    for idx, src in enumerate(sources):
        transition = None
        media = SLOT
        if with_transitions and idx > 0:
            transition = Transition(id=f"t{idx}", type="cross dissolve", duration=XFADE)
            media = SLOT + XFADE
        clips.append(TimelineClip(
            beat_id=f"beat{idx}",
            source_path=src,
            in_point=0.2,
            out_point=0.2 + media,
            timeline_start=t,
            timeline_end=t + SLOT,
            transition_in=transition,
        ))
        t += SLOT
    return Timeline(clips=clips, voiceover_path=voiceover)


async def main():
    settings = get_settings()
    settings.subtitle_mode = "off"

    print(f"encoder resolved -> {resolve_video_encoder()}\n")

    sources = [make_source(n, c) for n, c in COLORS.items()]
    vo = make_voiceover(EXPECTED_TOTAL)
    service = FFmpegService(WORK)
    failures = []

    # --- new engine, with crossfades (xfade join) ---
    settings.render_engine = "parallel"
    tl = build_timeline(sources, vo, with_transitions=True)
    out = await service.render_timeline(tl, "parallel_xfade.mp4", width=640, height=480, fps=30)
    if not out:
        failures.append("parallel+transitions render returned None")
    else:
        dur, frames, fps, audio = probe(out)
        print(f"parallel+xfade : dur={dur:.2f}s frames={frames} fps={fps} audio={audio}")
        if abs(dur - EXPECTED_TOTAL) > 0.2:
            failures.append(
                f"parallel+xfade duration {dur:.2f}s != expected {EXPECTED_TOTAL}s "
                "(transitions must not shorten the timeline)"
            )
        if not audio:
            failures.append("parallel+xfade has no audio track")
        # The dissolve ends on the cut, so it spans [SLOT-XFADE, SLOT]. Sample its
        # midpoint: that frame must be a blend of red and green, not either alone.
        mid_fade = SLOT - (XFADE / 2)
        blended = False
        for t in (mid_fade - 0.05, mid_fade, mid_fade + 0.05):
            f = frame_at(out, t)
            if f is None:
                continue
            b, g, r = [int(v) for v in f[100, 320]]
            print(f"  frame@{t:.2f}s bgr=({b},{g},{r})")
            if g > 25 and r > 25:
                blended = True
        if not blended:
            failures.append("no blended frame found inside the crossfade window")

    # --- new engine, hard cuts only (stream-copy concat demuxer) ---
    tl_hard = build_timeline(sources, vo, with_transitions=False)
    out2 = await service.render_timeline(tl_hard, "parallel_hard.mp4", width=640, height=480, fps=30)
    if not out2:
        failures.append("parallel hard-cut render returned None")
    else:
        dur, frames, fps, audio = probe(out2)
        print(f"parallel+concat: dur={dur:.2f}s frames={frames} fps={fps} audio={audio}")
        if abs(dur - EXPECTED_TOTAL) > 0.2:
            failures.append(f"parallel concat duration {dur:.2f}s != expected {EXPECTED_TOTAL}s")
        if not audio:
            failures.append("parallel+concat has no audio track")

    # --- legacy engine, for parity ---
    settings.render_engine = "filtergraph"
    out3 = await service.render_timeline(tl_hard, "legacy.mp4", width=640, height=480, fps=30)
    if not out3:
        failures.append("legacy render returned None")
    else:
        dur, frames, fps, audio = probe(out3)
        print(f"legacy         : dur={dur:.2f}s frames={frames} fps={fps} audio={audio}")
        if abs(dur - EXPECTED_TOTAL) > 0.2:
            failures.append(f"legacy duration {dur:.2f}s != expected {EXPECTED_TOTAL}s")

    print()
    if failures:
        print("FAILURES:")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("ALL RENDER CHECKS PASSED")


asyncio.run(main())
