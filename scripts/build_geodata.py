#!/usr/bin/env python3
"""Build bundled coastline polygons from Natural Earth shapefiles.

This script is a development helper. Runtime rendering never touches the
network: the generated JSON files ship inside the package.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import shapefile
from shapely.geometry import MultiPolygon, Polygon, box, shape
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.validation import make_valid

REGIONS = {
    "world": None,
    "mediterranean": box(-12.0, 22.0, 50.0, 60.0),
    "eurasia": box(-15.0, -12.0, 150.0, 78.0),
    "atlantic": box(-85.0, -40.0, 22.0, 68.0),
}


def _round_ring(coords: list[tuple[float, float]], ndigits: int = 3) -> list[list[float]]:
    ring: list[list[float]] = []
    prev: list[float] | None = None
    for lon, lat in coords:
        pt = [round(float(lon), ndigits), round(float(lat), ndigits)]
        if prev is None or pt != prev:
            ring.append(pt)
            prev = pt
    if len(ring) >= 2 and ring[0] != ring[-1]:
        ring.append(ring[0][:])
    return ring


def _polygons_from_geom(geom: BaseGeometry) -> list[Polygon]:
    if geom.is_empty:
        return []
    geom = make_valid(geom)
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return [g for g in geom.geoms if not g.is_empty]
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for part in geom.geoms:
            out.extend(_polygons_from_geom(part))
        return out
    return []


def _encode_polygon(poly: Polygon) -> list[list[list[float]]] | None:
    exterior = _round_ring(list(poly.exterior.coords))
    if len(exterior) < 4:
        return None
    rings = [exterior]
    for hole in poly.interiors:
        encoded = _round_ring(list(hole.coords))
        if len(encoded) >= 4:
            rings.append(encoded)
    return rings


def load_shapefile_polygons(path: Path) -> list[Polygon]:
    reader = shapefile.Reader(str(path))
    polygons: list[Polygon] = []
    for shp in reader.shapes():
        geom = shape(shp.__geo_interface__)
        polygons.extend(_polygons_from_geom(geom))
    return polygons


def clip_polygons(polygons: list[Polygon], region: BaseGeometry | None) -> list[Polygon]:
    if region is None:
        return polygons
    clipped: list[Polygon] = []
    for poly in polygons:
        if not poly.intersects(region):
            continue
        clipped.extend(_polygons_from_geom(poly.intersection(region)))
    return clipped


def encode_collection(polygons: list[Polygon], source: str, region: str) -> dict:
    encoded = []
    for poly in polygons:
        item = _encode_polygon(poly)
        if item is not None:
            encoded.append(item)
    return {
        "source": source,
        "region": region,
        "crs": "EPSG:4326",
        "polygons": encoded,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--land", type=Path, required=True)
    parser.add_argument("--lakes", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    land = load_shapefile_polygons(args.land)
    lakes = load_shapefile_polygons(args.lakes)
    args.out.mkdir(parents=True, exist_ok=True)

    land_source = "Natural Earth 1:50m land (public domain)"
    lake_source = "Natural Earth 1:50m lakes (public domain)"

    for name, region in REGIONS.items():
        land_clipped = clip_polygons(land, region)
        lake_clipped = clip_polygons(lakes, region)
        land_path = args.out / f"{name}_land.json"
        lake_path = args.out / f"{name}_lakes.json"
        land_path.write_text(
            json.dumps(encode_collection(land_clipped, land_source, name), separators=(",", ":")),
            encoding="utf-8",
        )
        lake_path.write_text(
            json.dumps(encode_collection(lake_clipped, lake_source, name), separators=(",", ":")),
            encoding="utf-8",
        )
        print(f"{name}: land={len(land_clipped)} lakes={len(lake_clipped)} "
              f"bytes={land_path.stat().st_size + lake_path.stat().st_size}")

    # Keep a dissolved world outline for tests and coarse masks.
    dissolved = unary_union(land)
    world_outline = encode_collection(
        _polygons_from_geom(dissolved), land_source, "world-dissolved"
    )
    (args.out / "world_land_dissolved.json").write_text(
        json.dumps(world_outline, separators=(",", ":")),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
