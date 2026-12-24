"""Cinematic camera keyframes with cubic easing."""

from __future__ import annotations

from dataclasses import dataclass

from chronomap.easing import ease_in_out_cubic, lerp
from chronomap.projection import interpolate_lon


@dataclass(frozen=True)
class CameraKeyframe:
    t: float
    lon: float
    lat: float
    zoom: float


@dataclass(frozen=True)
class CameraState:
    lon: float
    lat: float
    zoom: float


def _sorted_keyframes(keyframes: list[CameraKeyframe]) -> list[CameraKeyframe]:
    if not keyframes:
        raise ValueError("camera requires at least one keyframe")
    return sorted(keyframes, key=lambda k: k.t)


def interpolate_camera(keyframes: list[CameraKeyframe], t: float) -> CameraState:
    frames = _sorted_keyframes(keyframes)
    if t <= frames[0].t:
        first = frames[0]
        return CameraState(first.lon, first.lat, first.zoom)
    if t >= frames[-1].t:
        last = frames[-1]
        return CameraState(last.lon, last.lat, last.zoom)

    for left, right in zip(frames, frames[1:]):
        if left.t <= t <= right.t:
            span = right.t - left.t
            u = 0.0 if span <= 0 else (t - left.t) / span
            e = ease_in_out_cubic(u)
            lon = interpolate_lon(left.lon, right.lon, e)
            lat = lerp(left.lat, right.lat, e)
            # Interpolate zoom in log space so push-ins feel optical.
            z0 = max(left.zoom, 1e-6)
            z1 = max(right.zoom, 1e-6)
            zoom = z0 * ((z1 / z0) ** e)
            return CameraState(lon, lat, zoom)
    last = frames[-1]
    return CameraState(last.lon, last.lat, last.zoom)
