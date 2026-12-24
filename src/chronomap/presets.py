"""Built-in historical presets shipped as YAML package data."""

from __future__ import annotations

from importlib.resources import files

import yaml

from chronomap.scenario import Scenario, parse_scenario

PRESET_IDS = ("roman-empire", "age-of-discovery", "silk-road")


def list_presets() -> list[str]:
    return list(PRESET_IDS)


def load_preset(preset_id: str) -> Scenario:
    if preset_id not in PRESET_IDS:
        known = ", ".join(PRESET_IDS)
        raise ValueError(f"unknown preset '{preset_id}', expected one of: {known}")
    resource = files("chronomap.scenarios").joinpath(f"{preset_id}.yaml")
    with resource.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    return parse_scenario(data)
