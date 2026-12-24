#!/usr/bin/env python3
"""Generate README proof sheet and demo GIF."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from chronomap.fonts import load_font
from chronomap.presets import load_preset
from chronomap.render import FrameRenderer, RenderOptions, render_frame
from chronomap.video import render_scenario_mp4

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def _panel(image: Image.Image, caption: str, size: tuple[int, int]) -> Image.Image:
    map_w, map_h = size
    caption_h = 36
    panel = Image.new("RGB", (map_w, map_h + caption_h), (18, 14, 10))
    panel.paste(image.resize((map_w, map_h), Image.Resampling.LANCZOS).convert("RGB"), (0, 0))
    draw = ImageDraw.Draw(panel)
    font = load_font("serif-bold", 18)
    draw.text((12, map_h + 8), caption, font=font, fill=(236, 220, 184))
    return panel


def make_proof_sheet(path: Path) -> None:
    roman = load_preset("roman-empire")
    discovery = load_preset("age-of-discovery")
    silk = load_preset("silk-road")
    roman.metric_hud = True
    panels = [
        (
            render_frame(roman, year=117, width=960, height=540, supersample=1, metric_hud=True),
            "Parchment · Roman Empire with metric HUD",
        ),
        (
            render_frame(discovery, year=1522, width=960, height=540, supersample=1),
            "Nautical · Age of Discovery",
        ),
        (
            render_frame(silk, year=1400, width=960, height=540, supersample=1),
            "Satellite-dark · Silk Road",
        ),
        (
            FrameRenderer(
                roman,
                RenderOptions(
                    width=960,
                    height=540,
                    supersample=1,
                    show_title_card=False,
                    metric_hud=True,
                ),
            ).render_year(-200),
            "Territory expansion · 200 BCE",
        ),
    ]
    cell = (800, 450)
    caption_h = 36
    sheet = Image.new("RGB", (cell[0] * 2, (cell[1] + caption_h) * 2), (18, 14, 10))
    for i, (image, caption) in enumerate(panels):
        panel = _panel(image, caption, cell)
        sheet.paste(panel, ((i % 2) * cell[0], (i // 2) * (cell[1] + caption_h)))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, format="PNG", optimize=True)
    print(f"wrote {path} ({path.stat().st_size} bytes)")


def make_demo_gif(path: Path) -> None:
    work = DOCS / "_demo_work"
    work.mkdir(parents=True, exist_ok=True)
    mp4 = work / "demo.mp4"
    palette = work / "palette.png"
    scenario = load_preset("roman-empire")
    render_scenario_mp4(
        scenario,
        mp4,
        width=640,
        height=360,
        fps=8,
        duration=4.0,
        supersample=1,
        metric_hud=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4),
            "-vf",
            "fps=8,scale=640:-1:flags=lanczos,palettegen=max_colors=64:stats_mode=diff",
            str(palette),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(mp4),
            "-i",
            str(palette),
            "-lavfi",
            "fps=8,scale=640:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5",
            str(path),
        ],
        check=True,
        capture_output=True,
    )
    print(f"wrote {path} ({path.stat().st_size} bytes)")


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    make_proof_sheet(DOCS / "proof-sheet.png")
    make_demo_gif(DOCS / "demo.gif")


if __name__ == "__main__":
    main()
