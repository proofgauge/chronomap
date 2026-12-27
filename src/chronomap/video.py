"""Pipe RGB frames into ffmpeg for H.264 MP4 output."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from PIL import Image

from chronomap._output import check_outputs, staged_output
from chronomap.render import FrameRenderer, RenderOptions
from chronomap.scenario import Scenario


class FFmpegError(RuntimeError):
    pass


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def mux_audio(video: Path, audio: str | Path, output: Path, duration: float) -> Path:
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("duration must be positive and finite")
    final = Path(output)
    # The video may be muxed in place. Never replace the separate audio input.
    with staged_output(final, inputs=(Path(audio),)) as output:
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
            f"{duration:.9f}",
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
        return final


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
    if width < 2 or height < 2:
        raise ValueError("width and height must be positive")
    if duration is not None and (not math.isfinite(duration) or duration <= 0):
        raise ValueError("duration must be positive and finite")
    if width % 2 or height % 2:
        raise ValueError("width and height must be even for yuv420p")

    final = Path(output)
    sources = (Path(audio),) if audio else ()
    if renderer is not None:
        sources += getattr(getattr(renderer, "scenario", None), "input_paths", ())
    with staged_output(final, inputs=sources) as out:
        cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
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
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError("fps must be positive and finite")
        if renderer is None and not frames:
            raise ValueError("write_mp4 requires frames or a renderer")
        if frame_count is not None and renderer is not None and frame_count < 1:
            raise ValueError("frame_count must be positive")

        # A full stderr pipe can block FFmpeg while we are still feeding RGB frames.
        written = 0
        with (
            tempfile.TemporaryFile() as errors,
            subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors
            ) as proc,
        ):
            assert proc.stdin is not None
            try:
                with proc.stdin:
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
                            written += 1
                    elif frames is not None:
                        for frame in frames:
                            rgb = frame.convert("RGB")
                            if rgb.size != (width, height):
                                rgb = rgb.resize((width, height), Image.Resampling.LANCZOS)
                            proc.stdin.write(rgb.tobytes())
                            written += 1
            except BrokenPipeError as exc:
                proc.wait()
                errors.seek(0)
                raise FFmpegError(errors.read().decode("utf-8", errors="replace")) from exc
            if proc.wait() != 0:
                errors.seek(0)
                raise FFmpegError(errors.read().decode("utf-8", errors="replace"))
        if audio:
            # A preview may render only a subset of the scenario. Use its
            # actual frame count unless the caller explicitly requests a trim.
            mux_audio(out, audio, out, duration if duration is not None else written / fps)
        return final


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
    # A preview must not change subsequent exports of the same scenario.
    scenario = replace(
        scenario,
        width=scenario.width if width is None else width,
        height=scenario.height if height is None else height,
        fps=scenario.fps if fps is None else fps,
        duration=scenario.duration if duration is None else duration,
    )
    if not math.isfinite(scenario.duration) or scenario.duration <= 0:
        raise ValueError("duration must be positive and finite")
    if not math.isfinite(scenario.fps) or scenario.fps <= 0:
        raise ValueError("fps must be positive and finite")
    if scenario.width <= 0 or scenario.height <= 0:
        raise ValueError("width and height must be positive")
    inputs = scenario.input_paths + ((Path(audio),) if audio else ())
    check_outputs(Path(output), inputs)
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
    count = scenario.frame_count
    return write_mp4(
        None,
        output,
        width=scenario.width,
        height=scenario.height,
        fps=scenario.fps,
        renderer=renderer,
        frame_count=count,
        audio=audio or scenario.audio,
        duration=count / scenario.fps,
    )
