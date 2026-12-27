from pathlib import Path

import numpy as np
from PIL import Image

from chronomap.geodata import load_region
from chronomap.presets import load_preset
from chronomap.render import FrameRenderer, RenderOptions, render_frame
from chronomap.themes import get_theme


def test_bundled_regions_load() -> None:
    for name in ("world", "mediterranean", "eurasia", "atlantic"):
        region = load_region(name)
        assert region.land
        assert region.land[0].rings[0].shape[1] == 2


def test_frame_rendering_all_themes(tmp_path: Path) -> None:
    presets = {
        "parchment": load_preset("roman-empire"),
        "nautical": load_preset("age-of-discovery"),
        "satellite-dark": load_preset("silk-road"),
    }
    for theme_name, scenario in presets.items():
        scenario.theme = theme_name
        image = render_frame(
            scenario,
            year=scenario.end_year,
            width=640,
            height=360,
            supersample=1,
        )
        assert image.size == (640, 360)
        arr = np.asarray(image)
        assert arr.std() > 8
        theme = get_theme(theme_name)
        # The HUD bar darkens the bottom strip relative to a mid-map sample.
        assert arr[-10:, :, :].mean() < arr[40:80, :, :].mean() + 40 or theme.dark
        out = tmp_path / f"{theme_name}.png"
        image.save(out)
        assert out.stat().st_size > 1000


def test_territory_fill_changes_over_time() -> None:
    scenario = load_preset("roman-empire")
    renderer = FrameRenderer(
        scenario,
        RenderOptions(width=480, height=270, supersample=1, show_hud=False, show_title_card=False),
    )
    early = np.asarray(renderer.render_year(-264))
    late = np.asarray(renderer.render_year(117))
    assert np.mean(np.abs(early.astype(np.int16) - late.astype(np.int16))) > 1.5


def test_poster_png_written(tmp_path: Path) -> None:
    scenario = load_preset("roman-empire")
    image = render_frame(scenario, year=117, width=800, height=450, supersample=1)
    path = tmp_path / "poster.png"
    image.save(path)
    with Image.open(path) as loaded:
        assert loaded.size == (800, 450)
        assert loaded.mode == image.mode
        assert loaded.tobytes() == image.tobytes()
