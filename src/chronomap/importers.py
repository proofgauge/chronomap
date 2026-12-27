"""Import GeoJSON, GPX, and KML tracks, polygons, and places."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from chronomap.scenario import Place, Route, RouteWaypoint, Territory


@dataclass
class ImportedGeometry:
    territories: list[Territory] = field(default_factory=list)
    routes: list[Route] = field(default_factory=list)
    places: list[Place] = field(default_factory=list)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _spread_years(count: int, start_year: float, end_year: float) -> list[float]:
    if count <= 1:
        return [start_year]
    span = end_year - start_year
    return [start_year + span * (i / (count - 1)) for i in range(count)]


def _route_from_points(
    name: str,
    points: list[tuple[float, float]],
    start_year: float,
    end_year: float,
    labels: list[str | None] | None = None,
) -> Route | None:
    if len(points) < 2:
        return None
    years = _spread_years(len(points), start_year, end_year)
    waypoints = []
    for i, ((lon, lat), year) in enumerate(zip(points, years)):
        label = None if labels is None else labels[i]
        waypoints.append(RouteWaypoint(lon=lon, lat=lat, year=year, label=label))
    return Route(name=name, waypoints=waypoints, style="great-circle")


def _territory_from_ring(
    name: str,
    ring: list[tuple[float, float]],
    start_year: float,
    end_year: float,
) -> Territory | None:
    if len(ring) < 3:
        return None
    lons = [p[0] for p in ring]
    lats = [p[1] for p in ring]
    capital = (sum(lons) / len(lons), sum(lats) / len(lats))
    return Territory(
        name=name,
        start_year=start_year,
        full_year=end_year,
        capital=capital,
        color=(156, 48, 38),
        polygon=ring,
        fill="political",
    )


def _as_lonlat_pair(value: object) -> tuple[float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    return float(value[0]), float(value[1])


def _geojson_geometries(payload: object) -> list[tuple[str, dict, dict]]:
    items: list[tuple[str, dict, dict]] = []
    if not isinstance(payload, dict):
        raise ValueError("GeoJSON root must be an object")
    kind = payload.get("type")
    if kind == "FeatureCollection":
        for feature in payload.get("features") or []:
            items.extend(_geojson_geometries(feature))
        return items
    if kind == "Feature":
        geom = payload.get("geometry") or {}
        props = payload.get("properties") or {}
        name = str(props.get("name") or props.get("Name") or props.get("title") or "Feature")
        if isinstance(geom, dict):
            items.append((name, geom, props if isinstance(props, dict) else {}))
        return items
    if kind:
        items.append(("Geometry", payload, {}))
    return items


def load_geojson(
    path: str | Path,
    *,
    start_year: float,
    end_year: float,
) -> ImportedGeometry:
    source = Path(path)
    payload = json.loads(source.read_text(encoding="utf-8"))
    imported = ImportedGeometry()
    for name, geom, _props in _geojson_geometries(payload):
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        if gtype == "Point":
            pair = _as_lonlat_pair(coords)
            if pair:
                imported.places.append(Place(name=name, lon=pair[0], lat=pair[1], kind="import"))
        elif gtype == "MultiPoint" and isinstance(coords, list):
            for i, item in enumerate(coords):
                pair = _as_lonlat_pair(item)
                if pair:
                    imported.places.append(
                        Place(name=f"{name} {i + 1}", lon=pair[0], lat=pair[1], kind="import")
                    )
        elif gtype == "LineString" and isinstance(coords, list):
            points = [p for p in (_as_lonlat_pair(c) for c in coords) if p]
            route = _route_from_points(name, points, start_year, end_year)
            if route:
                imported.routes.append(route)
        elif gtype == "MultiLineString" and isinstance(coords, list):
            for i, line in enumerate(coords):
                points = [p for p in (_as_lonlat_pair(c) for c in line) if p]
                route = _route_from_points(f"{name} {i + 1}", points, start_year, end_year)
                if route:
                    imported.routes.append(route)
        elif gtype == "Polygon" and isinstance(coords, list) and coords:
            ring = [p for p in (_as_lonlat_pair(c) for c in coords[0]) if p]
            territory = _territory_from_ring(name, ring, start_year, end_year)
            if territory:
                imported.territories.append(territory)
        elif gtype == "MultiPolygon" and isinstance(coords, list):
            for i, poly in enumerate(coords):
                if not poly:
                    continue
                ring = [p for p in (_as_lonlat_pair(c) for c in poly[0]) if p]
                territory = _territory_from_ring(f"{name} {i + 1}", ring, start_year, end_year)
                if territory:
                    imported.territories.append(territory)
        elif gtype == "GeometryCollection":
            nested = {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "properties": {"name": name}, "geometry": child}
                    for child in geom.get("geometries") or []
                ],
            }
            part = load_geojson_payload(nested, start_year=start_year, end_year=end_year)
            imported.territories.extend(part.territories)
            imported.routes.extend(part.routes)
            imported.places.extend(part.places)
    return imported


def load_geojson_payload(
    payload: dict,
    *,
    start_year: float,
    end_year: float,
) -> ImportedGeometry:
    imported = ImportedGeometry()
    for name, geom, _props in _geojson_geometries(payload):
        gtype = geom.get("type")
        coords = geom.get("coordinates")
        if gtype == "Point":
            pair = _as_lonlat_pair(coords)
            if pair:
                imported.places.append(Place(name=name, lon=pair[0], lat=pair[1], kind="import"))
        elif gtype == "LineString" and isinstance(coords, list):
            points = [p for p in (_as_lonlat_pair(c) for c in coords) if p]
            route = _route_from_points(name, points, start_year, end_year)
            if route:
                imported.routes.append(route)
        elif gtype == "Polygon" and isinstance(coords, list) and coords:
            ring = [p for p in (_as_lonlat_pair(c) for c in coords[0]) if p]
            territory = _territory_from_ring(name, ring, start_year, end_year)
            if territory:
                imported.territories.append(territory)
    return imported


def _parse_kml_coords(text: str) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for token in text.replace("\n", " ").split():
        parts = token.split(",")
        if len(parts) >= 2:
            points.append((float(parts[0]), float(parts[1])))
    return points


def load_kml(
    path: str | Path,
    *,
    start_year: float,
    end_year: float,
) -> ImportedGeometry:
    tree = ET.parse(path)
    root = tree.getroot()
    imported = ImportedGeometry()
    for placemark in root.iter():
        if _local(placemark.tag) != "Placemark":
            continue
        name = "Placemark"
        for child in placemark:
            if _local(child.tag) == "name" and child.text:
                name = child.text.strip()
        for node in placemark.iter():
            tag = _local(node.tag)
            if tag == "Point":
                for child in node:
                    if _local(child.tag) == "coordinates" and child.text:
                        pts = _parse_kml_coords(child.text)
                        if pts:
                            imported.places.append(
                                Place(name=name, lon=pts[0][0], lat=pts[0][1], kind="import")
                            )
            elif tag == "LineString":
                for child in node:
                    if _local(child.tag) == "coordinates" and child.text:
                        route = _route_from_points(
                            name, _parse_kml_coords(child.text), start_year, end_year
                        )
                        if route:
                            imported.routes.append(route)
            elif tag in {"LinearRing", "Polygon"}:
                coords_text = None
                if tag == "LinearRing":
                    for child in node:
                        if _local(child.tag) == "coordinates":
                            coords_text = child.text
                else:
                    for child in node.iter():
                        if _local(child.tag) == "coordinates" and child.text:
                            coords_text = child.text
                            break
                if coords_text:
                    territory = _territory_from_ring(
                        name, _parse_kml_coords(coords_text), start_year, end_year
                    )
                    if territory:
                        imported.territories.append(territory)
    # Deduplicate polygons collected from both Polygon and LinearRing walks.
    unique: list[Territory] = []
    seen: set[tuple[str, int]] = set()
    for territory in imported.territories:
        key = (territory.name, len(territory.polygon))
        if key in seen:
            continue
        seen.add(key)
        unique.append(territory)
    imported.territories = unique
    return imported


def load_gpx(
    path: str | Path,
    *,
    start_year: float,
    end_year: float,
) -> ImportedGeometry:
    tree = ET.parse(path)
    root = tree.getroot()
    imported = ImportedGeometry()

    def collect_points(nodes: list[ET.Element]) -> list[tuple[float, float]]:
        points = []
        for node in nodes:
            lat = node.attrib.get("lat")
            lon = node.attrib.get("lon")
            if lat is None or lon is None:
                continue
            points.append((float(lon), float(lat)))
        return points

    for node in root.iter():
        tag = _local(node.tag)
        if tag == "wpt":
            lat = node.attrib.get("lat")
            lon = node.attrib.get("lon")
            name = "Waypoint"
            for child in node:
                if _local(child.tag) == "name" and child.text:
                    name = child.text.strip()
            if lat is not None and lon is not None:
                imported.places.append(
                    Place(name=name, lon=float(lon), lat=float(lat), kind="import")
                )
        elif tag == "trk":
            name = "Track"
            points: list[tuple[float, float]] = []
            for child in node.iter():
                if _local(child.tag) == "name" and child.text and name == "Track":
                    name = child.text.strip()
                if _local(child.tag) == "trkpt":
                    points.extend(collect_points([child]))
            route = _route_from_points(name, points, start_year, end_year)
            if route:
                imported.routes.append(route)
        elif tag == "rte":
            name = "Route"
            points = []
            for child in node:
                if _local(child.tag) == "name" and child.text:
                    name = child.text.strip()
                if _local(child.tag) == "rtept":
                    points.extend(collect_points([child]))
            route = _route_from_points(name, points, start_year, end_year)
            if route:
                imported.routes.append(route)
    return imported


def load_geo_file(
    path: str | Path,
    *,
    start_year: float,
    end_year: float,
) -> ImportedGeometry:
    source = Path(path)
    suffix = source.suffix.lower()
    if suffix in {".geojson", ".json"}:
        return load_geojson(source, start_year=start_year, end_year=end_year)
    if suffix == ".gpx":
        return load_gpx(source, start_year=start_year, end_year=end_year)
    if suffix == ".kml":
        return load_kml(source, start_year=start_year, end_year=end_year)
    raise ValueError(f"unsupported geographic file type: {source.suffix}")


def merge_imported(scenario, imported: ImportedGeometry) -> None:
    scenario.territories.extend(imported.territories)
    scenario.routes.extend(imported.routes)
    scenario.places.extend(imported.places)


def apply_scenario_imports(scenario, data: dict, base_dir: Path | None) -> None:
    entries: list[Path] = []
    for key in ("geojson", "gpx", "kml"):
        value = data.get(key)
        if isinstance(value, str):
            entries.append(Path(value))
        elif isinstance(value, list):
            entries.extend(Path(item) for item in value)
    for item in data.get("imports") or []:
        if isinstance(item, str):
            entries.append(Path(item))
        elif isinstance(item, dict):
            for key in ("geojson", "gpx", "kml", "path"):
                if item.get(key):
                    entries.append(Path(str(item[key])))
    for path in entries:
        resolved = path if path.is_absolute() else ((base_dir or Path(".")) / path)
        imported = load_geo_file(
            resolved, start_year=scenario.start_year, end_year=scenario.end_year
        )
        merge_imported(scenario, imported)
        scenario.extra_inputs.append(resolved.absolute())
