"""Pipe RGB frames into ffmpeg for H.264 MP4 output."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from PIL import Image

from chronomap.render import FrameRenderer, RenderOptions
from chronomap.scenario import Scenario


class FFmpegError(RuntimeError):
    pass


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def write_mp4(
    frames: list[Image.Image] | None,
    output: str | Path,
    *,
    width: int,
    height: int,
    fps: int,
    renderer: FrameRenderer | None = None,
    frame_count: int | None = None,
) -> Path:
    if not ffmpeg_available():
        raise FFmpegError("ffmpeg is required to write MP4 output")
    if width % 2 or height % 2:
        raise ValueError("width and height must be even for yuv420p")

    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        f"{width}x{height}",
        "-pix_fmt",
        "rgb24",
        "-r",
        str(fps),
        "-i",
        "-",
        "-an",
        "-vcodec",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-crf",
        "18",
        str(out),
    ]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert proc.stdin is not None
    try:
        if renderer is not None:
            if frame_count is not None:
                count = frame_count
            else:
                count = max(1, int(round(renderer.scenario.duration * fps)))
            for i in range(count):
                t_norm = 0.0 if count == 1 else i / (count - 1)
                frame = renderer.render_time(t_norm)
                if frame.size != (width, height):
                    frame = frame.resize((width, height), Image.Resampling.LANCZOS)
                proc.stdin.write(frame.convert("RGB").tobytes())
        elif frames is not None:
            for frame in frames:
                rgb = frame.convert("RGB")
                if rgb.size != (width, height):
                    rgb = rgb.resize((width, height), Image.Resampling.LANCZOS)
                proc.stdin.write(rgb.tobytes())
        else:
            raise ValueError("write_mp4 requires frames or a renderer")
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.stdin = None
    stdout, stderr = proc.communicate()
    if proc.returncode != 0:
        err = stderr.decode("utf-8", errors="replace") or stdout.decode("utf-8", errors="replace")
        raise FFmpegError(err)
    return out


def render_scenario_mp4(
    scenario: Scenario,
    output: str | Path,
    *,
    width: int | None = None,
    height: int | None = None,
    fps: int | None = None,
    duration: float | None = None,
    supersample: int = 1,
) -> Path:
    if width:
        scenario.width = width
    if height:
        scenario.height = height
    if fps:
        scenario.fps = fps
    if duration:
        scenario.duration = duration
    renderer = FrameRenderer(
        scenario,
        RenderOptions(width=scenario.width, height=scenario.height, supersample=supersample),
    )
    count = max(1, int(round(scenario.duration * scenario.fps)))
    return write_mp4(
        None,
        output,
        width=scenario.width,
        height=scenario.height,
        fps=scenario.fps,
        renderer=renderer,
        frame_count=count,
    )
