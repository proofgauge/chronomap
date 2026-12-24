from pathlib import Path

import pytest
import yaml

from chronomap.presets import list_presets, load_preset
from chronomap.scenario import load_scenario, parse_scenario


def test_builtin_presets_load() -> None:
    ids = list_presets()
    assert ids == ["roman-empire", "age-of-discovery", "silk-road"]
    roman = load_preset("roman-empire")
    assert roman.theme == "parchment"
    assert roman.territories
    discovery = load_preset("age-of-discovery")
    assert discovery.theme == "nautical"
    assert discovery.projection == "mercator"
    silk = load_preset("silk-road")
    assert silk.theme == "satellite-dark"
    assert silk.routes


def test_yaml_scenario_roundtrip(tmp_path: Path) -> None:
    payload = {
        "title": "Test Chart",
        "theme": "nautical",
        "region": "atlantic",
        "projection": "mercator",
        "timeline": {"start_year": 1492, "end_year": 1500},
        "camera": [{"t": 0, "lon": -20, "lat": 20, "zoom": 2}],
        "routes": [
            {
                "name": "demo",
                "waypoints": [
                    {"lon": -9.1, "lat": 38.7, "year": 1492},
                    {"lon": -16.0, "lat": 28.0, "year": 1493},
                ],
            }
        ],
    }
    path = tmp_path / "scenario.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    scenario = load_scenario(path)
    assert scenario.title == "Test Chart"
    assert scenario.routes[0].waypoints[1].year == 1493


def test_invalid_theme_rejected() -> None:
    with pytest.raises(ValueError, match="unknown theme"):
        parse_scenario({"title": "X", "theme": "comic-sans"})
