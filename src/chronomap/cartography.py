"""Cartographic ornaments: graticule, hatching, rhumb lines, compass rose."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from chronomap.camera import CameraState
from chronomap.fonts import load_font
from chronomap.geodata import PolygonRings
from chronomap.projection import project_lonlat, unwrap_lons, view_bounds
from chronomap.themes import Theme


def project_ring(
    ring: np.ndarray,
    camera: CameraState,
    width: int,
    height: int,
    projection: str,
) -> list[tuple[float, float]]:
    lons = unwrap_lons(ring[:, 0].tolist(), camera.lon)
    xs: list[tuple[float, float]] = []
    for lon, lat in zip(lons, ring[:, 1].tolist()):
        xs.append(
            project_lonlat(
                lon,
                lat,
                camera_lon=camera.lon,
                camera_lat=camera.lat,
                zoom=camera.zoom,
                width=width,
                height=height,
                projection=projection,
            )
        )
    return xs


def polygon_in_view(
    poly: PolygonRings,
    camera: CameraState,
    width: int,
    height: int,
    projection: str,
) -> bool:
    lon_min, lat_min, lon_max, lat_max = view_bounds(
        camera_lon=camera.lon,
        camera_lat=camera.lat,
        zoom=camera.zoom,
        width=width,
        height=height,
        projection=projection,
    )
    if poly.lat_max < lat_min or poly.lat_min > lat_max:
        return False
    span = poly.lon_max - poly.lon_min
    if span >= 180.0:
        return True
    corners = [
        poly.lon_min,
        poly.lon_max,
        (poly.lon_min + poly.lon_max) / 2.0,
    ]
    for lon in corners:
        unwrapped = camera.lon + ((lon - camera.lon + 180.0) % 360.0 - 180.0)
        if lon_min <= unwrapped <= lon_max:
            return True
    # Polygon may still straddle the viewport even if sampled corners miss.
    unwrapped_min = camera.lon + ((poly.lon_min - camera.lon + 180.0) % 360.0 - 180.0)
    unwrapped_max = unwrapped_min + span
    return not (unwrapped_max < lon_min or unwrapped_min > lon_max)


def draw_polygon(
    draw: ImageDraw.ImageDraw,
    poly: PolygonRings,
    camera: CameraState,
    width: int,
    height: int,
    projection: str,
    fill: tuple[int, ...] | None,
    outline: tuple[int, ...] | None = None,
    width_px: int = 1,
) -> list[tuple[float, float]]:
    exterior = project_ring(poly.rings[0], camera, width, height, projection)
    if len(exterior) >= 3:
        draw.polygon(exterior, fill=fill, outline=outline)
        if outline is not None and width_px > 1:
            draw.line(exterior + [exterior[0]], fill=outline, width=width_px)
        for hole in poly.rings[1:]:
            hole_px = project_ring(hole, camera, width, height, projection)
            if len(hole_px) >= 3 and fill is not None:
                # Caller paints lakes separately; holes still punch the fill.
                draw.polygon(hole_px, fill=None, outline=outline)
    return exterior


def draw_graticule(
    overlay: Image.Image,
    camera: CameraState,
    theme: Theme,
    projection: str,
    step: float | None = None,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = overlay.size
    if step is None:
        if camera.zoom >= 8:
            step = 5.0
        elif camera.zoom >= 3:
            step = 10.0
        else:
            step = 15.0
    lon_min, lat_min, lon_max, lat_max = view_bounds(
        camera_lon=camera.lon,
        camera_lat=camera.lat,
        zoom=camera.zoom,
        width=width,
        height=height,
        projection=projection,
        pad_deg=step,
    )
    color = theme.graticule
    lon = math.floor(lon_min / step) * step
    while lon <= lon_max:
        pts = []
        lat = lat_min
        while lat <= lat_max:
            pts.append(
                project_lonlat(
                    lon,
                    lat,
                    camera_lon=camera.lon,
                    camera_lat=camera.lat,
                    zoom=camera.zoom,
                    width=width,
                    height=height,
                    projection=projection,
                )
            )
            lat += max(step / 4.0, 1.0)
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=1)
        lon += step
    lat = math.floor(lat_min / step) * step
    while lat <= lat_max:
        pts = []
        lon = lon_min
        while lon <= lon_max:
            pts.append(
                project_lonlat(
                    lon,
                    lat,
                    camera_lon=camera.lon,
                    camera_lat=camera.lat,
                    zoom=camera.zoom,
                    width=width,
                    height=height,
                    projection=projection,
                )
            )
            lon += max(step / 4.0, 1.0)
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=1)
        lat += step


def draw_degree_ticks(
    image: Image.Image,
    camera: CameraState,
    theme: Theme,
    projection: str,
) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    width, height = image.size
    font = load_font("sans", max(11, width // 140))
    color = (*theme.ink_soft, 200)
    lon_min, lat_min, lon_max, lat_max = view_bounds(
        camera_lon=camera.lon,
        camera_lat=camera.lat,
        zoom=camera.zoom,
        width=width,
        height=height,
        projection=projection,
        pad_deg=0.0,
    )
    if camera.zoom < 1.8:
        step = 30.0
    elif camera.zoom < 4:
        step = 15.0
    else:
        step = 5.0
    last_label_x = -999.0
    lon = math.ceil(lon_min / step) * step
    while lon <= lon_max:
        x, _y_top = project_lonlat(
            lon,
            lat_max,
            camera_lon=camera.lon,
            camera_lat=camera.lat,
            zoom=camera.zoom,
            width=width,
            height=height,
            projection=projection,
        )
        if 250 < x < width - 520:
            draw.line([(x, 6), (x, 16)], fill=color, width=1)
            label = f"{abs(int(round(lon)))}°{'E' if lon >= 0 else 'W'}"
            if x - last_label_x > 52:
                draw.text((x + 3, 6), label, font=font, fill=color)
                last_label_x = x
        lon += step
    last_label_y = -999.0
    lat = math.ceil(lat_min / step) * step
    while lat <= lat_max:
        _x_left, y = project_lonlat(
            lon_min,
            lat,
            camera_lon=camera.lon,
            camera_lat=camera.lat,
            zoom=camera.zoom,
            width=width,
            height=height,
            projection=projection,
        )
        if 24 < y < height - 90:
            draw.line([(6, y), (16, y)], fill=color, width=1)
            label = f"{abs(int(round(lat)))}°{'N' if lat >= 0 else 'S'}"
            if y - last_label_y > 22:
                draw.text((18, y - 8), label, font=font, fill=color)
                last_label_y = y
        lat += step


def draw_rhumb_lines(
    overlay: Image.Image,
    camera: CameraState,
    theme: Theme,
    projection: str,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = overlay.size
    centres = [
        (camera.lon, camera.lat),
        (camera.lon - 18.0 / max(camera.zoom / 2.0, 0.6), camera.lat + 8.0),
        (camera.lon + 16.0 / max(camera.zoom / 2.0, 0.6), camera.lat - 7.0),
    ]
    colours = [
        (120, 48, 48, 55),
        (36, 72, 64, 50),
        (48, 56, 96, 45),
    ]
    reach = 28.0 / max(camera.zoom / 3.0, 0.5)
    for (clon, clat), colour in zip(centres, colours):
        cx, cy = project_lonlat(
            clon,
            clat,
            camera_lon=camera.lon,
            camera_lat=camera.lat,
            zoom=camera.zoom,
            width=width,
            height=height,
            projection=projection,
        )
        for i in range(32):
            ang = math.radians(i * 11.25)
            # Approximate rhumb as a straight line in projected space.
            lon2 = clon + math.sin(ang) * reach
            lat2 = clat + math.cos(ang) * reach
            x2, y2 = project_lonlat(
                lon2,
                lat2,
                camera_lon=camera.lon,
                camera_lat=camera.lat,
                zoom=camera.zoom,
                width=width,
                height=height,
                projection=projection,
            )
            draw.line([(cx, cy), (x2, y2)], fill=colour, width=1)
        r = 7
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(*theme.accent, 140), width=1)


def draw_coast_hatching(
    overlay: Image.Image,
    land_mask: Image.Image,
    rings: list[list[tuple[float, float]]],
    theme: Theme,
) -> None:
    draw = ImageDraw.Draw(overlay, "RGBA")
    mask = np.asarray(land_mask, dtype=np.uint8)
    height, width = mask.shape
    ink = (*theme.ink, 145)
    for ring in rings:
        if len(ring) < 8:
            continue
        step = max(1, len(ring) // 360)
        for i in range(0, len(ring) - 1, step):
            x1, y1 = ring[i]
            x2, y2 = ring[min(i + 1, len(ring) - 1)]
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy)
            if length < 0.8:
                continue
            nx, ny = -dy / length, dx / length
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            # Choose the seaward normal by sampling the land mask.
            for sign in (1.0, -1.0):
                sx = int(round(mx + nx * sign * 3.0))
                sy = int(round(my + ny * sign * 3.0))
                if 0 <= sx < width and 0 <= sy < height and mask[sy, sx] < 128:
                    for k, tick in enumerate((9.0, 6.0, 3.5)):
                        ox = mx + nx * sign * (1.8 + k * 2.6)
                        oy = my + ny * sign * (1.8 + k * 2.6)
                        draw.line(
                            [(ox, oy), (ox + nx * sign * tick, oy + ny * sign * tick)],
                            fill=ink,
                            width=1,
                        )
                    break


def draw_compass_rose(
    image: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    theme: Theme,
) -> None:
    draw = ImageDraw.Draw(image, "RGBA")
    ink = (*theme.ink, 230)
    accent = (*theme.accent, 240)
    paper = (*theme.land, 180)
    draw.ellipse(
        (cx - radius, cy - radius, cx + radius, cy + radius),
        outline=ink,
        width=2,
        fill=paper,
    )
    draw.ellipse(
        (cx - radius * 0.78, cy - radius * 0.78, cx + radius * 0.78, cy + radius * 0.78),
        outline=ink,
        width=1,
    )
    for i in range(16):
        ang = math.radians(-90 + i * 22.5)
        long = i % 4 == 0
        mid = i % 2 == 0
        outer = radius * (0.92 if long else 0.78 if mid else 0.62)
        inner = radius * 0.16
        left = ang - math.radians(8 if long else 6)
        right = ang + math.radians(8 if long else 6)
        tip = (cx + math.cos(ang) * outer, cy + math.sin(ang) * outer)
        p_left = (cx + math.cos(left) * inner, cy + math.sin(left) * inner)
        p_right = (cx + math.cos(right) * inner, cy + math.sin(right) * inner)
        fill = accent if i == 0 else ink
        draw.polygon([tip, p_left, (cx, cy), p_right], fill=fill)
    # Fleur-de-lis suggestion on north.
    north = radius * 1.08
    draw.polygon(
        [
            (cx, cy - north),
            (cx - radius * 0.08, cy - radius * 0.78),
            (cx + radius * 0.08, cy - radius * 0.78),
        ],
        fill=accent,
    )
    font = load_font("serif-bold", max(12, int(radius * 0.28)))
    labels = [("N", 0, -1), ("E", 1, 0), ("S", 0, 1), ("W", -1, 0)]
    for text, dx, dy in labels:
        tx = cx + dx * radius * 1.18
        ty = cy + dy * radius * 1.18
        draw.text((tx, ty), text, font=font, fill=ink, anchor="mm")
    draw.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=accent)
