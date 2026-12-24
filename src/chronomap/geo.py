"""Spherical geometry helpers for routes, areas, and polygon morphs."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from chronomap.projection import haversine_km, unwrap_lon, wrap_lon

LonLat = tuple[float, float]


def lonlat_to_xyz(lon: float, lat: float) -> np.ndarray:
    lon_r = math.radians(lon)
    lat_r = math.radians(lat)
    clat = math.cos(lat_r)
    return np.array(
        [clat * math.cos(lon_r), clat * math.sin(lon_r), math.sin(lat_r)],
        dtype=np.float64,
    )


def xyz_to_lonlat(vec: np.ndarray) -> LonLat:
    x, y, z = (float(vec[0]), float(vec[1]), float(vec[2]))
    lon = math.degrees(math.atan2(y, x))
    hyp = math.hypot(x, y)
    lat = math.degrees(math.atan2(z, hyp))
    return wrap_lon(lon), lat


def slerp_lonlat(a: LonLat, b: LonLat, t: float) -> LonLat:
    va = lonlat_to_xyz(*a)
    vb = lonlat_to_xyz(*b)
    dot = float(np.clip(np.dot(va, vb), -1.0, 1.0))
    omega = math.acos(dot)
    if omega < 1e-9:
        return a
    so = math.sin(omega)
    vec = (math.sin((1.0 - t) * omega) / so) * va + (math.sin(t * omega) / so) * vb
    return xyz_to_lonlat(vec)


def great_circle_points(a: LonLat, b: LonLat, n: int = 32) -> list[LonLat]:
    n = max(2, int(n))
    return [slerp_lonlat(a, b, i / (n - 1)) for i in range(n)]


def densify_great_circle(points: Sequence[LonLat], km_per_sample: float = 80.0) -> list[LonLat]:
    if len(points) < 2:
        return list(points)
    out: list[LonLat] = [points[0]]
    for start, end in zip(points, points[1:]):
        dist = haversine_km(start[0], start[1], end[0], end[1])
        n = max(2, int(math.ceil(dist / km_per_sample)) + 1)
        segment = great_circle_points(start, end, n=n)
        out.extend(segment[1:])
    return out


def catmull_rom_lonlat(points: Sequence[LonLat], samples_per_seg: int = 12) -> list[LonLat]:
    """Catmull-Rom spline in unwrapped lon/lat space."""
    if len(points) < 2:
        return list(points)
    if len(points) == 2:
        return densify_great_circle(points)

    unwrapped: list[LonLat] = [points[0]]
    for lon, lat in points[1:]:
        prev_lon = unwrapped[-1][0]
        unwrapped.append((prev_lon + (unwrap_lon(lon, prev_lon) - prev_lon), lat))

    pts = [unwrapped[0], *unwrapped, unwrapped[-1]]
    out: list[LonLat] = []
    for i in range(1, len(pts) - 2):
        p0 = np.array(pts[i - 1], dtype=np.float64)
        p1 = np.array(pts[i], dtype=np.float64)
        p2 = np.array(pts[i + 1], dtype=np.float64)
        p3 = np.array(pts[i + 2], dtype=np.float64)
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2 = t * t
            t3 = t2 * t
            p = 0.5 * (
                (2 * p1)
                + (-p0 + p2) * t
                + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
            )
            out.append((wrap_lon(float(p[0])), float(p[1])))
    out.append((wrap_lon(unwrapped[-1][0]), unwrapped[-1][1]))
    return out


def resample_ring(ring: Sequence[LonLat], count: int) -> list[LonLat]:
    if len(ring) < 3:
        raise ValueError("ring needs at least 3 vertices")
    pts = list(ring)
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    coords = np.array(pts, dtype=np.float64)
    # Unwrap longitudes along the ring.
    for i in range(1, len(coords)):
        coords[i, 0] = coords[i - 1, 0] + wrap_lon(coords[i, 0] - coords[i - 1, 0])
    seg = np.sqrt(np.sum(np.diff(coords, axis=0) ** 2, axis=1))
    dist = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(dist[-1])
    if total <= 0:
        return [tuple(pts[0])] * count
    samples = np.linspace(0.0, total, count, endpoint=False)
    out: list[LonLat] = []
    j = 0
    for s in samples:
        while j < len(dist) - 2 and dist[j + 1] < s:
            j += 1
        span = dist[j + 1] - dist[j]
        u = 0.0 if span <= 0 else (s - dist[j]) / span
        lon = coords[j, 0] + (coords[j + 1, 0] - coords[j, 0]) * u
        lat = coords[j, 1] + (coords[j + 1, 1] - coords[j, 1]) * u
        out.append((wrap_lon(float(lon)), float(lat)))
    return out


def align_ring(reference: Sequence[LonLat], ring: Sequence[LonLat]) -> list[LonLat]:
    if not reference or not ring:
        return list(ring)
    target = reference[0]
    best_i = 0
    best_d = float("inf")
    for i, (lon, lat) in enumerate(ring):
        d = (unwrap_lon(lon, target[0]) - target[0]) ** 2 + (lat - target[1]) ** 2
        if d < best_d:
            best_d = d
            best_i = i
    return list(ring[best_i:]) + list(ring[:best_i])


def morph_rings(
    a: Sequence[LonLat], b: Sequence[LonLat], t: float, count: int = 96
) -> list[LonLat]:
    ra = resample_ring(a, count)
    rb = align_ring(ra, resample_ring(b, count))
    t = min(1.0, max(0.0, t))
    out: list[LonLat] = []
    for (lon1, lat1), (lon2, lat2) in zip(ra, rb):
        lon2u = unwrap_lon(lon2, lon1)
        lon = lon1 + (lon2u - lon1) * t
        lat = lat1 + (lat2 - lat1) * t
        out.append((wrap_lon(lon), lat))
    return out


def ring_area_km2(ring: Sequence[LonLat]) -> float:
    """Approximate spherical polygon area in square kilometres."""
    if len(ring) < 3:
        return 0.0
    pts = list(ring)
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    total = 0.0
    for (lon1, lat1), (lon2, lat2) in zip(pts, pts[1:]):
        total += math.radians(wrap_lon(lon2 - lon1)) * (
            2.0 + math.sin(math.radians(lat1)) + math.sin(math.radians(lat2))
        )
    area = abs(total) * (6371.0**2) / 2.0
    return float(area)


def path_length_km(points: Sequence[LonLat]) -> float:
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += haversine_km(a[0], a[1], b[0], b[1])
    return total


def interpolate_along_path(points: Sequence[LonLat], t: float) -> tuple[LonLat, float]:
    """Return position and heading (degrees, 0 = east, CCW) at fraction t."""
    if not points:
        raise ValueError("empty path")
    if len(points) == 1:
        return points[0], 0.0
    t = min(1.0, max(0.0, t))
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + haversine_km(a[0], a[1], b[0], b[1]))
    total = lengths[-1]
    if total <= 0:
        return points[0], 0.0
    target = total * t
    for i in range(1, len(lengths)):
        if lengths[i] >= target:
            span = lengths[i] - lengths[i - 1]
            u = 0.0 if span <= 0 else (target - lengths[i - 1]) / span
            lon, lat = slerp_lonlat(points[i - 1], points[i], u)
            lon2, lat2 = points[i]
            heading = math.degrees(math.atan2(lat2 - lat, wrap_lon(lon2 - lon)))
            return (lon, lat), heading
    return points[-1], 0.0
