#!/usr/bin/env python3
"""Render the museum proof sheet and the Roman Empire demo MP4."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from chronomap.fonts import load_font
from chronomap.presets import load_preset
from chronomap.render import FrameRenderer, RenderOptions, render_frame
from chronomap.video import render_scenario_mp4

ARTIFACTS = Path("/opt/cursor/artifacts")


def _panel(image: Image.Image, caption: str, size: tuple[int, int]) -> Image.Image:
    map_w, map_h = size
    caption_h = 44
    panel = Image.new("RGB", (map_w, map_h + caption_h), (18, 14, 10))
    panel.paste(image.resize((map_w, map_h), Image.Resampling.LANCZOS).convert("RGB"), (0, 0))
    draw = ImageDraw.Draw(panel)
    font = load_font("serif-bold", 22)
    draw.text((16, map_h + 10), caption, font=font, fill=(236, 220, 184))
    return panel


def make_proof_sheet(path: Path) -> None:
    roman = load_preset("roman-empire")
    discovery = load_preset("age-of-discovery")
    silk = load_preset("silk-road")

    panels = [
        (
            render_frame(roman, year=117, width=1280, height=720, supersample=1),
            "Parchment · Roman Empire, 117 CE",
        ),
        (
            render_frame(discovery, year=1522, width=1280, height=720, supersample=1),
            "Nautical · Magellan–Elcano, 1522",
        ),
        (
            render_frame(silk, year=1400, width=1280, height=720, supersample=1),
            "Satellite-dark · Silk Road, 1400 CE",
        ),
        (
            FrameRenderer(
                roman,
                RenderOptions(width=1280, height=720, supersample=1, show_title_card=False),
            ).render_year(-200),
            "Territory expansion · Hispania, 200 BCE",
        ),
        (
            FrameRenderer(
                discovery,
                RenderOptions(width=1280, height=720, supersample=1, show_title_card=False),
            ).render_year(1498.3),
            "Voyage trail · Vasco da Gama, 1498",
        ),
        (
            FrameRenderer(
                roman,
                RenderOptions(width=1280, height=720, supersample=1, show_title_card=False),
            ).render_year(-50),
            "Compass, hatching, and timeline HUD",
        ),
    ]

    cell = (1280, 720)
    caption_h = 44
    sheet = Image.new("RGB", (cell[0] * 3, (cell[1] + caption_h) * 2), (18, 14, 10))
    for i, (image, caption) in enumerate(panels):
        panel = _panel(image, caption, cell)
        sheet.paste(panel, ((i % 3) * cell[0], (i // 3) * (cell[1] + caption_h)))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, format="PNG")
    print(f"wrote {path}")


def make_demo(path: Path) -> None:
    scenario = load_preset("roman-empire")
    render_scenario_mp4(
        scenario,
        path,
        width=1920,
        height=1080,
        fps=24,
        duration=6.0,
        supersample=1,
    )
    print(f"wrote {path}")


def main() -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    make_proof_sheet(ARTIFACTS / "chronomap-proof-sheet.png")
    make_demo(ARTIFACTS / "roman-empire-demo.mp4")


if __name__ == "__main__":
    main()
