"""Load bundled coastline polygons. Runtime is fully offline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt

VALID_REGIONS = ("world", "mediterranean", "eurasia", "atlantic")


@dataclass
class PolygonRings:
    rings: list[np.ndarray]  # each ring is (N, 2) lon/lat
    lon_min: float
    lat_min: float
    lon_max: float
    lat_max: float


@dataclass
class RegionGeometry:
    name: str
    land: list[PolygonRings]
    lakes: list[PolygonRings]


def _load_json(name: str) -> dict:
    resource = files("chronomap.data").joinpath(name)
    with resource.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _parse_polygons(payload: dict) -> list[PolygonRings]:
    parsed: list[PolygonRings] = []
    for item in payload["polygons"]:
        rings = [np.asarray(ring, dtype=np.float64) for ring in item]
        exterior = rings[0]
        parsed.append(
            PolygonRings(
                rings=rings,
                lon_min=float(exterior[:, 0].min()),
                lat_min=float(exterior[:, 1].min()),
                lon_max=float(exterior[:, 0].max()),
                lat_max=float(exterior[:, 1].max()),
            )
        )
    return parsed


@lru_cache(maxsize=8)
def load_region(name: str) -> RegionGeometry:
    if name not in VALID_REGIONS:
        raise ValueError(f"unknown region '{name}', expected one of {VALID_REGIONS}")
    land = _parse_polygons(_load_json(f"{name}_land.json"))
    lakes = _parse_polygons(_load_json(f"{name}_lakes.json"))
    return RegionGeometry(name=name, land=land, lakes=lakes)


@dataclass
class WorldRaster:
    width: int
    height: int
    land: np.ndarray
    ocean_distance: np.ndarray

    def sample(self, lon: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = ((lon + 180.0) / 360.0) * (self.width - 1)
        y = ((90.0 - lat) / 180.0) * (self.height - 1)
        x = np.clip(x, 0, self.width - 1)
        y = np.clip(np.nan_to_num(y, nan=0.0), 0, self.height - 1)
        xi = np.rint(x).astype(np.int32)
        yi = np.rint(y).astype(np.int32)
        return self.land[yi, xi], self.ocean_distance[yi, xi]


def _draw_region_mask(region: RegionGeometry, width: int, height: int) -> np.ndarray:
    img = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(img)

    def to_px(ring: np.ndarray) -> list[tuple[float, float]]:
        xs = ((ring[:, 0] + 180.0) / 360.0) * (width - 1)
        ys = ((90.0 - ring[:, 1]) / 180.0) * (height - 1)
        return list(zip(xs.tolist(), ys.tolist()))

    for poly in region.land:
        draw.polygon(to_px(poly.rings[0]), fill=255)
        for hole in poly.rings[1:]:
            draw.polygon(to_px(hole), fill=0)
    for lake in region.lakes:
        draw.polygon(to_px(lake.rings[0]), fill=0)
    return np.asarray(img, dtype=np.uint8)


@lru_cache(maxsize=2)
def world_raster(width: int = 3600, height: int = 1800) -> WorldRaster:
    region = load_region("world")
    land = _draw_region_mask(region, width, height)
    ocean = land == 0
    distance = distance_transform_edt(ocean).astype(np.float32)
    return WorldRaster(width=width, height=height, land=land, ocean_distance=distance)
