from pathlib import Path

import numpy as np

from chronomap.metrics import build_metric_series, route_distance_km, territory_area_km2
from chronomap.presets import load_preset
from chronomap.preview import write_preview_html
from chronomap.render import render_frame
from chronomap.subtitles import load_srt

FIXTURES = Path(__file__).parent / "fixtures"


def test_metric_series_grows_for_roman_empire() -> None:
    scenario = load_preset("roman-empire")
    early = territory_area_km2(scenario, -264)
    late = territory_area_km2(scenario, 117)
    assert late > early
    series = build_metric_series(scenario, samples=8)
    assert series.unit == "km²"
    assert series.samples[-1].value >= series.samples[0].value


def test_route_distance_increases_along_silk_road() -> None:
    scenario = load_preset("silk-road")
    assert route_distance_km(scenario, 1400) > route_distance_km(scenario, 100)


def test_metric_hud_and_burned_captions_change_frame() -> None:
    scenario = load_preset("roman-empire")
    base = render_frame(scenario, year=117, width=640, height=360, supersample=1)
    hud = render_frame(
        scenario,
        year=117,
        width=640,
        height=360,
        supersample=1,
        metric_hud=True,
    )
    captioned = render_frame(
        scenario,
        year=-264,
        width=640,
        height=360,
        supersample=1,
        subtitles=load_srt(FIXTURES / "sample.srt"),
    )
    assert np.mean(np.abs(np.asarray(base).astype(int) - np.asarray(hud).astype(int))) > 0.2
    assert captioned.size == (640, 360)


def test_preview_html_is_self_contained(tmp_path: Path) -> None:
    scenario = load_preset("roman-empire")
    out = tmp_path / "preview.html"
    write_preview_html(scenario, out, width=480, height=270, keyframes=4, supersample=1)
    html = out.read_text(encoding="utf-8")
    assert "data:image/jpeg;base64," in html
    assert "Play" in html
    assert 'id="scrub"' in html
    assert "First Punic War" in html
    assert "http://" not in html and "https://" not in html
