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


def mux_audio(video: Path, audio: str | Path, output: Path, duration: float) -> Path:
    if not ffmpeg_available():
        raise FFmpegError("ffmpeg is required to mux audio")
    audio_path = Path(audio)
    if not audio_path.is_file():
        raise FileNotFoundError(f"audio file not found: {audio_path}")
    tmp = output.with_suffix(".mux.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video),
        "-stream_loop",
        "-1",
        "-i",
        str(audio_path),
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-t",
        f"{duration:.3f}",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FFmpegError(proc.stderr or proc.stdout)
    tmp.replace(output)
    return output


def write_mp4(
    frames: list[Image.Image] | None,
    output: str | Path,
    *,
    width: int,
    height: int,
    fps: int,
    renderer: FrameRenderer | None = None,
    frame_count: int | None = None,
    audio: str | Path | None = None,
    duration: float | None = None,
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
    if audio:
        mux_duration = duration
        if mux_duration is None and renderer is not None:
            mux_duration = renderer.scenario.duration
        if mux_duration is None:
            mux_duration = (frame_count or 1) / max(fps, 1)
        return mux_audio(out, audio, out, mux_duration)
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
    audio: str | Path | None = None,
    subtitles=None,
    metric_hud: bool | None = None,
    font_scale: float | None = None,
    grain: float | None = None,
    border_width: int | None = None,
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
        RenderOptions(
            width=scenario.width,
            height=scenario.height,
            supersample=supersample,
            metric_hud=scenario.metric_hud if metric_hud is None else metric_hud,
            font_scale=scenario.font_scale if font_scale is None else font_scale,
            grain=scenario.grain if grain is None else grain,
            border_width=scenario.border_width if border_width is None else border_width,
            subtitles=subtitles,
        ),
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
        audio=audio or scenario.audio,
        duration=scenario.duration,
    )
