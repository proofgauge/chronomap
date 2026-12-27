"""SRT parsing, export, and burned-in documentary captions."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from chronomap._output import staged_output
from chronomap.fonts import load_font
from chronomap.scenario import (
    Scenario,
    event_windows,
    format_year,
    frame_markers,
    frame_position,
    in_timeline,
)
from chronomap.themes import Theme

_TIME = re.compile(
    r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})[,.](?P<ms>\d{3})"
)


@dataclass(frozen=True)
class SubtitleCue:
    index: int
    start: float
    end: float
    text: str


def parse_timestamp(value: str) -> float:
    match = _TIME.fullmatch(value.strip())
    if not match:
        raise ValueError(f"invalid SRT timestamp: {value}")
    hours = int(match.group("h"))
    minutes = int(match.group("m"))
    seconds = int(match.group("s"))
    millis = int(match.group("ms"))
    return ((hours * 3600 + minutes * 60 + seconds) * 1000 + millis) / 1000.0


def format_timestamp(seconds: float) -> str:
    millis_total = max(0, int(round(seconds * 1000.0)))
    hours, rem = divmod(millis_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def parse_srt(text: str) -> list[SubtitleCue]:
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip())
    cues: list[SubtitleCue] = []
    for block in blocks:
        lines = [line for line in block.split("\n") if line.strip() != ""]
        if len(lines) < 2:
            continue
        if "-->" in lines[0]:
            index = len(cues) + 1
            timing = lines[0]
            body = lines[1:]
        else:
            index = int(lines[0])
            timing = lines[1]
            body = lines[2:]
        start_s, end_s = [part.strip() for part in timing.split("-->")]
        cues.append(
            SubtitleCue(
                index=index,
                start=parse_timestamp(start_s),
                end=parse_timestamp(end_s.split()[0]),
                text="\n".join(body).strip(),
            )
        )
    return cues


def load_srt(path: str | Path) -> list[SubtitleCue]:
    return parse_srt(Path(path).read_text(encoding="utf-8"))


def dump_srt(cues: list[SubtitleCue]) -> str:
    chunks = []
    for i, cue in enumerate(cues, start=1):
        chunks.append(
            f"{i}\n{format_timestamp(cue.start)} --> {format_timestamp(cue.end)}\n{cue.text}\n"
        )
    return "\n".join(chunks).rstrip() + "\n"


def write_srt(path: str | Path, cues: list[SubtitleCue]) -> Path:
    out = Path(path)
    text = dump_srt(cues)
    with staged_output(out) as stage:
        if stage.write_text(text, encoding="utf-8") != len(text):
            raise OSError("Incomplete SRT export")
    return out


def _frame_time(scenario: Scenario, frame: int) -> float:
    # Round down so a frame at i/fps is inside its own cue after an SRT round trip.
    return (frame * 1000 // scenario.fps) / 1000


def year_to_time(scenario: Scenario, year: float) -> float:
    """Use the first sampled frame at or after this point in playback order."""
    return _frame_time(scenario, math.ceil(frame_position(scenario, year)))


def _free_sections(cue: SubtitleCue, cards: list[SubtitleCue]) -> list[SubtitleCue]:
    """Keep title, era and waypoint captions out of every event's display interval."""
    start = cue.start
    sections = []
    for card in cards:
        if card.start >= cue.end:
            break
        if card.end <= start:
            continue
        if start < card.start:
            sections.append(SubtitleCue(0, start, card.start, cue.text))
        start = card.end
    if start < cue.end:
        sections.append(SubtitleCue(0, start, cue.end, cue.text))
    return sections


def generate_scenario_srt(scenario: Scenario) -> list[SubtitleCue]:
    cues: list[SubtitleCue] = []
    duration = _frame_time(scenario, scenario.frame_count)
    if scenario.fps > 1000:
        raise ValueError("SRT timing requires at most 1000 frames per second")
    cues.append(
        SubtitleCue(
            index=1,
            start=0.0,
            end=min(1.4, duration * 0.18),
            text=(
                scenario.title
                if not scenario.subtitle
                else f"{scenario.title}\n{scenario.subtitle}"
            ),
        )
    )
    for frame, era in frame_markers(scenario, scenario.eras).items():
        start = _frame_time(scenario, frame)
        cues.append(
            SubtitleCue(
                index=len(cues) + 1,
                start=start,
                end=min(duration, start + max(1.2, duration * 0.12)),
                text=f"{era.label} · {format_year(era.year)}",
            )
        )
    for route in scenario.routes:
        for wp in route.waypoints:
            if not wp.label or not in_timeline(scenario, wp.year):
                continue
            start = year_to_time(scenario, wp.year)
            cues.append(
                SubtitleCue(
                    index=len(cues) + 1,
                    start=start,
                    end=min(duration, start + max(0.8, duration * 0.08)),
                    text=f"{route.name}: {wp.label}",
                )
            )
    cards = []
    for window in event_windows(scenario):
        event = window.event
        start = _frame_time(scenario, window.first)
        end = _frame_time(scenario, window.stop)
        cards.append(SubtitleCue(0, start, end, event.caption))

    result = cards.copy()
    for cue in cues:
        end = round(min(duration, max(cue.end, cue.start + 0.4)), 3)
        result.extend(_free_sections(SubtitleCue(0, cue.start, end, cue.text), cards))
    result.sort(key=lambda cue: (cue.start, cue.end))
    return [
        SubtitleCue(index=i, start=cue.start, end=cue.end, text=cue.text)
        for i, cue in enumerate(result, start=1)
    ]


def cue_at_time(cues: list[SubtitleCue], seconds: float) -> SubtitleCue | None:
    current = None
    for cue in cues:
        if cue.start <= seconds < cue.end:
            current = cue
    return current


def draw_burned_caption(
    image: Image.Image,
    cue: SubtitleCue,
    theme: Theme,
    font_scale: float = 1.0,
) -> None:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = image.size
    font = load_font("serif", max(16, int(width / 55 * font_scale)))
    lines = cue.text.split("\n")
    line_h = font.size + 6
    box_h = 18 + line_h * len(lines)
    bar_h = max(78, height // 12)
    y1 = height - bar_h - 16
    y0 = y1 - box_h
    draw.rounded_rectangle((width * 0.12, y0, width * 0.88, y1), radius=8, fill=theme.hud_bg)
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        draw.text(
            ((width - tw) / 2, y0 + 10 + i * line_h),
            line,
            font=font,
            fill=theme.hud_fg,
        )
    image.alpha_composite(overlay)
