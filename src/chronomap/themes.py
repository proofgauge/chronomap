"""Museum-grade cartographic themes."""

from __future__ import annotations

from dataclasses import dataclass

RGB = tuple[int, int, int]
RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class Theme:
    name: str
    ocean: RGB
    land: RGB
    land_edge: RGB
    lake: RGB
    graticule: RGBA
    ink: RGB
    ink_soft: RGB
    territory: RGB
    territory_edge: RGB
    route: RGB
    route_glow: RGB
    marker: RGB
    hud_bg: RGBA
    hud_fg: RGB
    hud_muted: RGB
    title: RGB
    accent: RGB
    parchment: bool
    nautical: bool
    dark: bool
    hatch: bool
    rhumb: bool
    bathymetry: bool
    glow_routes: bool
    relief: bool


THEMES: dict[str, Theme] = {
    "parchment": Theme(
        name="parchment",
        ocean=(186, 164, 122),
        land=(226, 208, 164),
        land_edge=(62, 42, 28),
        lake=(176, 158, 122),
        graticule=(92, 64, 38, 55),
        ink=(48, 32, 20),
        ink_soft=(96, 70, 42),
        territory=(156, 48, 38),
        territory_edge=(92, 24, 18),
        route=(122, 42, 28),
        route_glow=(168, 92, 48),
        marker=(92, 28, 18),
        hud_bg=(42, 28, 18, 210),
        hud_fg=(236, 220, 184),
        hud_muted=(196, 172, 128),
        title=(52, 34, 20),
        accent=(140, 86, 36),
        parchment=True,
        nautical=False,
        dark=False,
        hatch=True,
        rhumb=False,
        bathymetry=False,
        glow_routes=False,
        relief=False,
    ),
    "nautical": Theme(
        name="nautical",
        ocean=(168, 198, 210),
        land=(239, 226, 192),
        land_edge=(46, 58, 62),
        lake=(176, 204, 214),
        graticule=(48, 78, 92, 70),
        ink=(28, 42, 48),
        ink_soft=(72, 96, 104),
        territory=(46, 92, 112),
        territory_edge=(24, 52, 64),
        route=(168, 122, 42),
        route_glow=(212, 168, 72),
        marker=(148, 96, 28),
        hud_bg=(18, 32, 40, 215),
        hud_fg=(236, 226, 196),
        hud_muted=(168, 188, 196),
        title=(28, 42, 48),
        accent=(168, 122, 42),
        parchment=False,
        nautical=True,
        dark=False,
        hatch=False,
        rhumb=True,
        bathymetry=True,
        glow_routes=True,
        relief=False,
    ),
    "satellite-dark": Theme(
        name="satellite-dark",
        ocean=(6, 12, 20),
        land=(28, 38, 36),
        land_edge=(92, 168, 156),
        lake=(10, 22, 32),
        graticule=(80, 140, 150, 40),
        ink=(214, 226, 220),
        ink_soft=(132, 164, 160),
        territory=(232, 168, 72),
        territory_edge=(255, 214, 128),
        route=(255, 176, 84),
        route_glow=(255, 140, 48),
        marker=(255, 232, 180),
        hud_bg=(4, 8, 14, 220),
        hud_fg=(236, 232, 220),
        hud_muted=(148, 168, 168),
        title=(244, 236, 220),
        accent=(255, 184, 92),
        parchment=False,
        nautical=False,
        dark=True,
        hatch=False,
        rhumb=False,
        bathymetry=False,
        glow_routes=True,
        relief=True,
    ),
}


def get_theme(name: str) -> Theme:
    try:
        return THEMES[name]
    except KeyError as exc:
        known = ", ".join(THEMES)
        raise ValueError(f"unknown theme '{name}', expected one of: {known}") from exc
