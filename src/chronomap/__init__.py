"""chronomap: museum-grade historical map timelapse engine."""

from chronomap.camera import interpolate_camera
from chronomap.easing import ease_in_out_cubic
from chronomap.presets import list_presets, load_preset
from chronomap.render import FrameRenderer, render_frame
from chronomap.scenario import load_scenario
from chronomap.themes import get_theme

__all__ = [
    "FrameRenderer",
    "ease_in_out_cubic",
    "get_theme",
    "interpolate_camera",
    "list_presets",
    "load_preset",
    "load_scenario",
    "render_frame",
]
__version__ = "0.1.0"
