"""Map projections used by the chronomap camera."""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np

MERCATOR_MAX_LAT = 85.05112878
VALID_PROJECTIONS = ("equirectangular", "mercator")


def wrap_lon(lon: float) -> float:
    """Wrap a longitude into [-180, 180)."""
    return (float(lon) + 180.0) % 360.0 - 180.0


def unwrap_lon(lon: float, center: float) -> float:
    """Return *lon* unwrapped into the neighbourhood of *center*."""
    return float(center) + wrap_lon(float(lon) - float(center))


def unwrap_lons(lons: Iterable[float], center: float) -> list[float]:
    """Sequentially unwrap a ring so consecutive vertices stay continuous."""
    out: list[float] = []
    prev: float | None = None
    for lon in lons:
        if prev is None:
            value = unwrap_lon(float(lon), center)
        else:
            value = prev + wrap_lon(float(lon) - prev)
        out.append(value)
        prev = value
    return out


def mercator_y(lat: float | np.ndarray) -> float | np.ndarray:
    lat_arr = np.clip(np.asarray(lat, dtype=np.float64), -MERCATOR_MAX_LAT, MERCATOR_MAX_LAT)
    rad = np.deg2rad(lat_arr)
    y = np.rad2deg(np.log(np.tan(np.pi / 4.0 + rad / 2.0)))
    if np.isscalar(lat):
        return float(y)
    return y


def inverse_mercator_y(y: float | np.ndarray) -> float | np.ndarray:
    y_arr = np.asarray(y, dtype=np.float64)
    lat = np.rad2deg(2.0 * np.arctan(np.exp(np.deg2rad(y_arr))) - np.pi / 2.0)
    if np.isscalar(y):
        return float(lat)
    return lat


def pixels_per_degree(width: int, zoom: float) -> float:
    return (float(width) / 360.0) * float(zoom)


def project_lonlat(
    lon: float,
    lat: float,
    *,
    camera_lon: float,
    camera_lat: float,
    zoom: float,
    width: int,
    height: int,
    projection: str = "equirectangular",
) -> tuple[float, float]:
    scale = pixels_per_degree(width, zoom)
    dlon = wrap_lon(lon - camera_lon)
    x = width / 2.0 + dlon * scale
    if projection == "mercator":
        y = height / 2.0 - (float(mercator_y(lat)) - float(mercator_y(camera_lat))) * scale
    elif projection == "equirectangular":
        y = height / 2.0 - (lat - camera_lat) * scale
    else:
        raise ValueError(f"unknown projection: {projection}")
    return x, y


def project_points(
    lons: np.ndarray,
    lats: np.ndarray,
    *,
    camera_lon: float,
    camera_lat: float,
    zoom: float,
    width: int,
    height: int,
    projection: str = "equirectangular",
    unwrap_center: float | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    scale = pixels_per_degree(width, zoom)
    center = camera_lon if unwrap_center is None else unwrap_center
    dlon = np.asarray(lons, dtype=np.float64) - center
    # Keep already-unwrapped longitudes intact; wrap only raw geographic lons.
    if unwrap_center is None:
        dlon = (dlon + 180.0) % 360.0 - 180.0
    xs = width / 2.0 + dlon * scale
    if projection == "mercator":
        ys = height / 2.0 - (mercator_y(lats) - float(mercator_y(camera_lat))) * scale
    elif projection == "equirectangular":
        ys = height / 2.0 - (np.asarray(lats, dtype=np.float64) - camera_lat) * scale
    else:
        raise ValueError(f"unknown projection: {projection}")
    return xs, ys


def unproject_xy(
    x: float,
    y: float,
    *,
    camera_lon: float,
    camera_lat: float,
    zoom: float,
    width: int,
    height: int,
    projection: str = "equirectangular",
) -> tuple[float, float]:
    scale = pixels_per_degree(width, zoom)
    lon = wrap_lon(camera_lon + (x - width / 2.0) / scale)
    if projection == "mercator":
        merc = float(mercator_y(camera_lat)) - (y - height / 2.0) / scale
        lat = float(inverse_mercator_y(merc))
    elif projection == "equirectangular":
        lat = camera_lat - (y - height / 2.0) / scale
    else:
        raise ValueError(f"unknown projection: {projection}")
    return lon, lat


def unproject_grid(
    width: int,
    height: int,
    *,
    camera_lon: float,
    camera_lat: float,
    zoom: float,
    projection: str = "equirectangular",
) -> tuple[np.ndarray, np.ndarray]:
    xs = np.arange(width, dtype=np.float64) + 0.5
    ys = np.arange(height, dtype=np.float64) + 0.5
    grid_x, grid_y = np.meshgrid(xs, ys)
    scale = pixels_per_degree(width, zoom)
    lon = camera_lon + (grid_x - width / 2.0) / scale
    lon = (lon + 180.0) % 360.0 - 180.0
    if projection == "mercator":
        merc = float(mercator_y(camera_lat)) - (grid_y - height / 2.0) / scale
        lat = inverse_mercator_y(merc)
    elif projection == "equirectangular":
        lat = camera_lat - (grid_y - height / 2.0) / scale
    else:
        raise ValueError(f"unknown projection: {projection}")
    return lon, lat


def view_bounds(
    *,
    camera_lon: float,
    camera_lat: float,
    zoom: float,
    width: int,
    height: int,
    projection: str = "equirectangular",
    pad_deg: float = 4.0,
) -> tuple[float, float, float, float]:
    """Return unwrapped (lon_min, lat_min, lon_max, lat_max) of the viewport."""
    scale = pixels_per_degree(width, zoom)
    half_lon = (width / 2.0) / scale + pad_deg
    if projection == "mercator":
        merc_c = float(mercator_y(camera_lat))
        merc_top = merc_c + (height / 2.0) / scale
        merc_bot = merc_c - (height / 2.0) / scale
        lat_max = float(inverse_mercator_y(min(merc_top, float(mercator_y(MERCATOR_MAX_LAT)))))
        lat_min = float(inverse_mercator_y(max(merc_bot, float(mercator_y(-MERCATOR_MAX_LAT)))))
        lat_min -= pad_deg
        lat_max += pad_deg
    else:
        half_lat = (height / 2.0) / scale + pad_deg
        lat_min = camera_lat - half_lat
        lat_max = camera_lat + half_lat
    return camera_lon - half_lon, lat_min, camera_lon + half_lon, lat_max


def shortest_lon_delta(a: float, b: float) -> float:
    return wrap_lon(b - a)


def interpolate_lon(a: float, b: float, t: float) -> float:
    return wrap_lon(a + shortest_lon_delta(a, b) * t)


def haversine_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(wrap_lon(lon2 - lon1))
    h = math.sin(dphi / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2.0) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(h)))
