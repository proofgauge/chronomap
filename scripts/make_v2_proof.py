#!/usr/bin/env python3
"""Render the chronomap v2 proof sheet."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from chronomap.camera import CameraKeyframe
from chronomap.fonts import load_font
from chronomap.importers import load_geojson, load_gpx, merge_imported
from chronomap.presets import load_preset
from chronomap.preview import write_preview_html
from chronomap.render import render_frame
from chronomap.subtitles import generate_scenario_srt

ARTIFACTS = Path("/opt/cursor/artifacts")
ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def _panel(image: Image.Image, caption: str, size: tuple[int, int]) -> Image.Image:
    map_w, map_h = size
    caption_h = 44
    panel = Image.new("RGB", (map_w, map_h + caption_h), (18, 14, 10))
    panel.paste(image.resize((map_w, map_h), Image.Resampling.LANCZOS).convert("RGB"), (0, 0))
    draw = ImageDraw.Draw(panel)
    font = load_font("serif-bold", 22)
    draw.text((16, map_h + 10), caption, font=font, fill=(236, 220, 184))
    return panel


def _screenshot_html(html_path: Path, png_path: Path) -> Image.Image:
    user_dir = Path("/tmp/chronomap-chrome-proof")
    user_dir.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "google-chrome",
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--disable-extensions",
                f"--user-data-dir={user_dir}",
                "--hide-scrollbars",
                "--window-size=1280,900",
                "--virtual-time-budget=4000",
                f"--screenshot={png_path}",
                html_path.resolve().as_uri(),
            ],
            check=False,
            capture_output=True,
            timeout=25,
        )
    except subprocess.TimeoutExpired:
        pass
    if not png_path.is_file():
        raise RuntimeError("HTML preview screenshot was not written")
    return Image.open(png_path).convert("RGB")


def main() -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    roman = load_preset("roman-empire")
    roman.metric_hud = True
    captions = generate_scenario_srt(roman)

    imported = load_preset("roman-empire")
    imported.theme = "nautical"
    imported.projection = "mercator"
    imported.camera = [CameraKeyframe(t=0.0, lon=13.2, lat=40.6, zoom=6.4)]
    merge_imported(
        imported,
        load_gpx(
            FIXTURES / "sample.gpx",
            start_year=imported.start_year,
            end_year=imported.end_year,
        ),
    )
    merge_imported(
        imported,
        load_geojson(
            FIXTURES / "sample.geojson",
            start_year=imported.start_year,
            end_year=imported.end_year,
        ),
    )

    html_path = ARTIFACTS / "chronomap-v2-preview.html"
    write_preview_html(roman, html_path, width=960, height=540, keyframes=8, supersample=1)
    preview_png = ARTIFACTS / "chronomap-v2-preview.png"
    preview = _screenshot_html(html_path, preview_png)

    panels = [
        (
            render_frame(
                roman,
                year=50,
                width=1280,
                height=720,
                supersample=1,
                metric_hud=True,
            ),
            "Live metric HUD · Roman territory area",
        ),
        (
            render_frame(
                roman,
                year=-264,
                width=1280,
                height=720,
                supersample=1,
                subtitles=captions,
            ),
            "Burned-in documentary captions",
        ),
        (
            render_frame(
                imported,
                year=20,
                width=1280,
                height=720,
                supersample=1,
            ),
            "Imported GeoJSON / GPX tracks",
        ),
        (
            preview,
            "Self-contained HTML timeline scrubber",
        ),
    ]

    cell = (1280, 720)
    caption_h = 44
    sheet = Image.new("RGB", (cell[0] * 2, (cell[1] + caption_h) * 2), (18, 14, 10))
    for i, (image, caption) in enumerate(panels):
        panel = _panel(image, caption, cell)
        sheet.paste(panel, ((i % 2) * cell[0], (i // 2) * (cell[1] + caption_h)))
    out = ARTIFACTS / "chronomap-v2-proof-sheet.png"
    sheet.save(out, format="PNG")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
