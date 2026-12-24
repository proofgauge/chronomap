"""Font discovery with museum-friendly serif fallbacks."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

SERIF_REGULAR = [
    "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
]
SERIF_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
]
SERIF_ITALIC = [
    "/usr/share/fonts/truetype/noto/NotoSerif-Italic.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
]
SERIF_DISPLAY = [
    "/usr/share/fonts/truetype/noto/NotoSerifDisplay-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerif-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
]
SANS_REGULAR = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
SANS_BOLD = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _first_existing(paths: list[str]) -> str | None:
    for path in paths:
        if Path(path).is_file():
            return path
    return None


_FONT_SCALE = 1.0


def set_font_scale(scale: float) -> None:
    global _FONT_SCALE
    _FONT_SCALE = max(0.5, float(scale))
    load_font.cache_clear()


def font_scale() -> float:
    return _FONT_SCALE


@lru_cache(maxsize=128)
def load_font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    table = {
        "serif": SERIF_REGULAR,
        "serif-bold": SERIF_BOLD,
        "serif-italic": SERIF_ITALIC,
        "display": SERIF_DISPLAY,
        "sans": SANS_REGULAR,
        "sans-bold": SANS_BOLD,
    }
    path = _first_existing(table.get(kind, SERIF_REGULAR))
    scaled = max(8, int(round(size * _FONT_SCALE)))
    if path is None:
        return ImageFont.load_default()
    return ImageFont.truetype(path, size=scaled)
