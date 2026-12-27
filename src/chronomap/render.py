"""Frame renderer for historical maps, territories, and voyages."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid

from chronomap.camera import CameraState, interpolate_camera
from chronomap.cartography import (
    draw_coast_hatching,
    draw_compass_rose,
    draw_degree_ticks,
    draw_graticule,
    draw_rhumb_lines,
    polygon_in_view,
    project_ring,
)
from chronomap.easing import clamp01, ease_in_out_cubic, ease_out_cubic
from chronomap.fonts import set_font_scale
from chronomap.geo import (
    catmull_rom_lonlat,
    densify_great_circle,
    interpolate_along_path,
    morph_rings,
    ring_area_km2,
)
from chronomap.geodata import load_region, world_raster
from chronomap.hud import (
    LabelPlacer,
    active_event,
    draw_event_card,
    draw_legend,
    draw_metric_hud,
    draw_timeline_hud,
    draw_title_card,
)
from chronomap.metrics import MetricSeries, build_metric_series
from chronomap.projection import project_lonlat
from chronomap.scenario import Scenario, Territory, format_year, in_timeline, year_at_time
from chronomap.subtitles import SubtitleCue, cue_at_time, draw_burned_caption
from chronomap.texture import (
    apply_land_relief,
    dark_relief_canvas,
    nautical_wash,
    parchment_canvas,
)
from chronomap.themes import Theme, get_theme


def _polygons_as_rings(geom) -> list[list[tuple[float, float]]]:
    if geom.is_empty:
        return []
    geom = make_valid(geom)
    polygons: list[Polygon] = []
    if isinstance(geom, Polygon):
        polygons = [geom]
    elif isinstance(geom, MultiPolygon):
        polygons = list(geom.geoms)
    elif isinstance(geom, GeometryCollection):
        for part in geom.geoms:
            polygons.extend(
                [part] if isinstance(part, Polygon) else list(getattr(part, "geoms", []))
            )
    rings: list[list[tuple[float, float]]] = []
    for poly in polygons:
        if poly.is_empty or poly.area <= 0:
            continue
        rings.append([(float(x), float(y)) for x, y in poly.exterior.coords])
    return rings


def _split_dateline(
    points: list[tuple[float, float]], width: int
) -> list[list[tuple[float, float]]]:
    """Break a projected trail when it jumps across the antimeridian."""
    if not points:
        return []
    segments: list[list[tuple[float, float]]] = [[points[0]]]
    for prev, cur in zip(points, points[1:]):
        if abs(cur[0] - prev[0]) > width * 0.5:
            segments.append([cur])
        else:
            segments[-1].append(cur)
    return segments


@dataclass
class RenderOptions:
    width: int | None = None
    height: int | None = None
    supersample: int = 1
    show_hud: bool = True
    show_title_card: bool = True
    metric_hud: bool = False
    font_scale: float = 1.0
    grain: float = 1.0
    border_width: int = 2
    subtitles: list[SubtitleCue] | None = None


class FrameRenderer:
    def __init__(self, scenario: Scenario, options: RenderOptions | None = None) -> None:
        self.scenario = scenario
        self.options = options or RenderOptions()
        self.theme: Theme = get_theme(scenario.theme)
        self.width = int(self.options.width or scenario.width)
        self.height = int(self.options.height or scenario.height)
        self.region = load_region(scenario.region)
        land_geoms = []
        for poly in self.region.land:
            holes = [ring.tolist() for ring in poly.rings[1:]]
            land_geoms.append(make_valid(Polygon(poly.rings[0], holes)))
        self.land_union = unary_union(land_geoms) if land_geoms else None
        set_font_scale(self.options.font_scale or scenario.font_scale)
        self.metrics: MetricSeries | None = None
        if self.options.metric_hud or scenario.metric_hud:
            self.metrics = build_metric_series(scenario)

    def camera_at(self, t_norm: float) -> CameraState:
        return interpolate_camera(self.scenario.camera, t_norm)

    def render_time(self, t_norm: float) -> Image.Image:
        t_norm = 0.0 if self.scenario.frame_count == 1 else clamp01(t_norm)
        year = year_at_time(self.scenario, t_norm)
        return self.render_year(year, t_norm=t_norm)

    def render_year(self, year: float, t_norm: float | None = None) -> Image.Image:
        if t_norm is None:
            span = self.scenario.end_year - self.scenario.start_year
            t_norm = 0.0 if span == 0 else (year - self.scenario.start_year) / span
            t_norm = clamp01(t_norm)
        camera = self.camera_at(t_norm)
        scale = max(1, int(self.options.supersample))
        map_w, map_h = self.width * scale, self.height * scale
        frame = self._render_map(camera, year, t_norm, map_w, map_h)
        if scale != 1:
            frame = frame.resize((self.width, self.height), Image.Resampling.LANCZOS)
        rgba = frame.convert("RGBA")
        if self.options.show_hud:
            event = active_event(self.scenario, year)
            cue = None
            if self.options.subtitles and in_timeline(self.scenario, year):
                cue = cue_at_time(
                    self.options.subtitles, self.scenario.presentation_time(t_norm)
                )
            # On short frames the caption band overlaps the cards. Burn matching text once.
            compact_caption = cue.text if cue and self.height < 300 else None
            title_active = self.options.show_title_card and t_norm < 0.16 and event is None
            if not title_active:
                draw_legend(rgba, self.scenario, self.theme)
                if event is not None and compact_caption != event.caption:
                    draw_event_card(rgba, self.scenario, self.theme, year)
                placer = LabelPlacer(rgba, self.theme)
                placer.reserve_hud(metric_hud=self.metrics is not None)
                self._draw_place_callouts(placer, camera, year)
                self._draw_territory_callouts(placer, camera, year)
                placer.paint()
            title = f"{self.scenario.title}\n{self.scenario.subtitle}".rstrip()
            if title_active and compact_caption != title:
                draw_title_card(rgba, self.scenario, self.theme, t_norm)
            if self.metrics is not None and not title_active:
                draw_metric_hud(
                    rgba,
                    self.theme,
                    self.metrics,
                    t_norm,
                    font_scale=self.options.font_scale,
                )
            if cue is not None:
                draw_burned_caption(rgba, cue, self.theme, font_scale=self.options.font_scale)
            draw_timeline_hud(rgba, self.scenario, self.theme, year, t_norm)
        return rgba.convert("RGB")

    def _render_map(
        self,
        camera: CameraState,
        year: float,
        t_norm: float,
        width: int,
        height: int,
    ) -> Image.Image:
        theme = self.theme
        grain = self.options.grain if self.options.grain is not None else self.scenario.grain
        if theme.parchment:
            image = parchment_canvas(width, height, theme.land, grain_amount=grain)
        elif theme.nautical:
            image = nautical_wash(width, height, grain_amount=grain)
        else:
            image = dark_relief_canvas(width, height, grain_amount=grain)

        land_mask = Image.new("L", (width, height), 0)
        self._paint_ocean(image, camera, width, height)
        coast_rings = self._paint_land(image, land_mask, camera, width, height)
        self._paint_lakes(image, camera, width, height)

        ornaments = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw_graticule(ornaments, camera, theme, self.scenario.projection)
        if theme.rhumb:
            draw_rhumb_lines(ornaments, camera, theme, self.scenario.projection)
        if theme.hatch:
            draw_coast_hatching(ornaments, land_mask, coast_rings, theme)
        image = Image.alpha_composite(image.convert("RGBA"), ornaments).convert("RGB")

        if theme.nautical:
            draw_degree_ticks(image, camera, theme, self.scenario.projection)

        self._paint_territories(image, camera, year, width, height)
        self._paint_routes(image, camera, year, t_norm, width, height)

        compass_r = max(28, min(width, height) // 16)
        compass_x = compass_r + 28
        compass_y = height - compass_r - max(96, height // 10)
        draw_compass_rose(image, compass_x, compass_y, compass_r, theme)
        return image

    def _paint_ocean(
        self,
        image: Image.Image,
        camera: CameraState,
        width: int,
        height: int,
    ) -> None:
        theme = self.theme
        if not theme.bathymetry:
            overlay = Image.new("RGB", (width, height), theme.ocean)
            image.paste(overlay)
            if theme.parchment:
                wash = parchment_canvas(
                    width, height, theme.ocean, grain_amount=self.options.grain
                )
                image.paste(Image.blend(image, wash, 0.55))
            return

        raster = world_raster()
        from chronomap.projection import unproject_grid

        lon, lat = unproject_grid(
            width,
            height,
            camera_lon=camera.lon,
            camera_lat=camera.lat,
            zoom=camera.zoom,
            projection=self.scenario.projection,
        )
        land, dist = raster.sample(lon, lat)
        # Convert raster pixels to a soft shelf distance.
        shelf = np.clip(dist / 18.0, 0.0, 1.0)
        deep = np.array([78, 122, 148], dtype=np.float32)
        mid = np.array([126, 168, 186], dtype=np.float32)
        shallow = np.array([186, 214, 220], dtype=np.float32)
        colour = shallow + (mid - shallow) * np.clip(shelf * 1.6, 0, 1)[..., None]
        colour = colour + (deep - colour) * np.clip((shelf - 0.45) / 0.55, 0, 1)[..., None]
        land_col = np.array(theme.land, dtype=np.float32)
        rgb = np.where(land[..., None] > 0, land_col, colour)
        image.paste(Image.fromarray(rgb.astype(np.uint8), mode="RGB"))

    def _paint_land(
        self,
        image: Image.Image,
        land_mask: Image.Image,
        camera: CameraState,
        width: int,
        height: int,
    ) -> list[list[tuple[float, float]]]:
        draw = ImageDraw.Draw(image)
        mask_draw = ImageDraw.Draw(land_mask)
        coast_rings: list[list[tuple[float, float]]] = []
        fill = self.theme.land
        outline = self.theme.land_edge
        for poly in self.region.land:
            if not polygon_in_view(poly, camera, width, height, self.scenario.projection):
                continue
            exterior = project_ring(
                poly.rings[0], camera, width, height, self.scenario.projection
            )
            if len(exterior) < 3:
                continue
            draw.polygon(exterior, fill=fill)
            mask_draw.polygon(exterior, fill=255)
            for hole in poly.rings[1:]:
                hole_px = project_ring(hole, camera, width, height, self.scenario.projection)
                if len(hole_px) >= 3:
                    draw.polygon(hole_px, fill=self.theme.ocean)
                    mask_draw.polygon(hole_px, fill=0)
            border = max(1, int(self.options.border_width or self.scenario.border_width))
            if self.theme.dark:
                border = max(border, 2)
            draw.line(exterior + [exterior[0]], fill=outline, width=border)
            coast_rings.append(exterior)

        if self.theme.relief:
            arr = np.asarray(image).copy()
            mask = np.asarray(land_mask) > 0
            relieved = apply_land_relief(arr)
            arr[mask] = relieved[mask]
            image.paste(Image.fromarray(arr, mode="RGB"))
            # Re-ink luminous coasts after relief.
            draw = ImageDraw.Draw(image)
            border = max(1, int(self.options.border_width or self.scenario.border_width))
            for ring in coast_rings:
                draw.line(ring + [ring[0]], fill=self.theme.land_edge, width=max(border, 2))
        return coast_rings

    def _paint_lakes(
        self,
        image: Image.Image,
        camera: CameraState,
        width: int,
        height: int,
    ) -> None:
        draw = ImageDraw.Draw(image)
        for lake in self.region.lakes:
            if not polygon_in_view(lake, camera, width, height, self.scenario.projection):
                continue
            exterior = project_ring(
                lake.rings[0], camera, width, height, self.scenario.projection
            )
            if len(exterior) >= 3:
                draw.polygon(exterior, fill=self.theme.lake, outline=self.theme.land_edge)

    def _territory_ring(self, territory: Territory, year: float) -> list[tuple[float, float]]:
        if len(territory.keyframes) >= 2:
            frames = sorted(territory.keyframes, key=lambda k: k.year)
            if year <= frames[0].year:
                return frames[0].polygon
            if year >= frames[-1].year:
                return frames[-1].polygon
            for left, right in zip(frames, frames[1:]):
                if left.year <= year <= right.year:
                    span = right.year - left.year
                    u = 0.0 if span == 0 else (year - left.year) / span
                    return morph_rings(left.polygon, right.polygon, ease_in_out_cubic(u))
        return territory.polygon

    def _territory_progress(self, territory: Territory, year: float) -> float:
        if year < territory.start_year:
            return 0.0
        if year >= territory.full_year:
            return 1.0
        span = territory.full_year - territory.start_year
        if span <= 0:
            return 1.0
        return ease_out_cubic((year - territory.start_year) / span)

    def _paint_territories(
        self,
        image: Image.Image,
        camera: CameraState,
        year: float,
        width: int,
        height: int,
    ) -> None:
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        for territory in self.scenario.territories:
            progress = self._territory_progress(territory, year)
            if progress <= 0:
                continue
            ring = self._territory_ring(territory, year)
            parts = self._clip_territory_to_land(ring)
            if not parts:
                continue
            mask = Image.new("L", (width, height), 0)
            mask_draw = ImageDraw.Draw(mask)
            projected_pts: list[tuple[float, float]] = []
            for part in parts:
                px = project_ring(
                    np.asarray(part, dtype=np.float64),
                    camera,
                    width,
                    height,
                    self.scenario.projection,
                )
                if len(px) >= 3:
                    mask_draw.polygon(px, fill=255)
                    projected_pts.extend(px)
            if len(projected_pts) < 3:
                continue
            if territory.fill == "radial" and progress < 0.999:
                cap = project_lonlat(
                    territory.capital[0],
                    territory.capital[1],
                    camera_lon=camera.lon,
                    camera_lat=camera.lat,
                    zoom=camera.zoom,
                    width=width,
                    height=height,
                    projection=self.scenario.projection,
                )
                yy, xx = np.ogrid[:height, :width]
                dist = np.hypot(xx - cap[0], yy - cap[1])
                max_r = max(math.hypot(x - cap[0], y - cap[1]) for x, y in projected_pts) + 4.0
                radius = max_r * progress
                radial = (dist <= radius).astype(np.uint8) * 255
                mask_arr = np.minimum(np.asarray(mask), radial)
                mask = Image.fromarray(mask_arr, mode="L")
            alpha = 118 if not self.theme.dark else 130
            if territory.fill == "political":
                alpha = int(alpha * progress)
            colour = Image.new("RGBA", (width, height), (*territory.color, alpha))
            overlay.paste(colour, mask=mask)
            # Crisp hand-inked border of the currently filled frontier.
            edge = mask.filter(ImageFilter.FIND_EDGES)
            ink = (*self.theme.territory_edge, 230 if self.theme.dark else 210)
            edge_col = Image.new("RGBA", (width, height), ink)
            overlay.paste(edge_col, mask=edge)
            if self.theme.dark:
                glow = edge.filter(ImageFilter.GaussianBlur(radius=3))
                glow_col = Image.new("RGBA", (width, height), (*territory.color, 90))
                overlay.paste(glow_col, mask=glow)
        image.paste(Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB"))

    def _clip_territory_to_land(
        self, ring: list[tuple[float, float]]
    ) -> list[list[tuple[float, float]]]:
        if self.land_union is None:
            return [ring]
        geom = make_valid(Polygon(ring))
        if geom.is_empty:
            return []
        clipped = geom.intersection(self.land_union)
        return _polygons_as_rings(clipped)

    def _route_path(self, route) -> list[tuple[float, float]]:
        pts = [(wp.lon, wp.lat) for wp in route.waypoints]
        if route.style == "catmull-rom":
            return catmull_rom_lonlat(pts, samples_per_seg=10)
        return densify_great_circle(pts, km_per_sample=70.0)

    def _route_fraction(self, route, year: float) -> float:
        years = [wp.year for wp in route.waypoints]
        if year <= years[0]:
            return 0.0
        if year >= years[-1]:
            return 1.0
        # Map year onto waypoint index, then onto path fraction.
        for i in range(1, len(years)):
            if years[i] >= year:
                span = years[i] - years[i - 1]
                u = 0.0 if span == 0 else (year - years[i - 1]) / span
                return ((i - 1) + u) / (len(years) - 1)
        return 1.0

    def _paint_routes(
        self,
        image: Image.Image,
        camera: CameraState,
        year: float,
        t_norm: float,
        width: int,
        height: int,
    ) -> None:
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")
        for route in self.scenario.routes:
            path = self._route_path(route)
            frac = self._route_fraction(route, year)
            if frac <= 0:
                continue
            colour = route.color or self.theme.route
            projected = [
                project_lonlat(
                    lon,
                    lat,
                    camera_lon=camera.lon,
                    camera_lat=camera.lat,
                    zoom=camera.zoom,
                    width=width,
                    height=height,
                    projection=self.scenario.projection,
                )
                for lon, lat in path
            ]
            count = max(2, int(round(1 + (len(projected) - 1) * frac)))
            visible = projected[:count]
            segments = _split_dateline(visible, width)
            if self.theme.glow_routes:
                glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                gdraw = ImageDraw.Draw(glow, "RGBA")
                for segment in segments:
                    if len(segment) >= 2:
                        gdraw.line(segment, fill=(*self.theme.route_glow, 90), width=10)
                glow = glow.filter(ImageFilter.GaussianBlur(radius=4))
                overlay = Image.alpha_composite(overlay, glow)
                draw = ImageDraw.Draw(overlay, "RGBA")
            # Animated dashed wake.
            dash = 14
            gap = 9
            travelled = 0.0
            for segment in segments:
                for a, b in zip(segment, segment[1:]):
                    seg = math.hypot(b[0] - a[0], b[1] - a[1])
                    if seg <= 0:
                        continue
                    pos = 0.0
                    while pos < seg:
                        phase = (travelled + pos + t_norm * 80.0) % (dash + gap)
                        remain = (dash - phase) if phase < dash else (dash + gap - phase)
                        take = min(seg - pos, remain)
                        if phase < dash:
                            u0 = pos / seg
                            u1 = (pos + take) / seg
                            p0 = (a[0] + (b[0] - a[0]) * u0, a[1] + (b[1] - a[1]) * u0)
                            p1 = (a[0] + (b[0] - a[0]) * u1, a[1] + (b[1] - a[1]) * u1)
                            draw.line([p0, p1], fill=(*colour, 230), width=3)
                        pos += max(take, 0.6)
                    travelled += seg
            pos, heading = interpolate_along_path(path, frac)
            mx, my = project_lonlat(
                pos[0],
                pos[1],
                camera_lon=camera.lon,
                camera_lat=camera.lat,
                zoom=camera.zoom,
                width=width,
                height=height,
                projection=self.scenario.projection,
            )
            self._draw_marker(draw, mx, my, heading, self.theme.marker)
            if route.waypoints:
                last_passed = route.waypoints[0]
                for wp in route.waypoints:
                    if wp.year <= year:
                        last_passed = wp
                if last_passed.label:
                    lx, ly = project_lonlat(
                        last_passed.lon,
                        last_passed.lat,
                        camera_lon=camera.lon,
                        camera_lat=camera.lat,
                        zoom=camera.zoom,
                        width=width,
                        height=height,
                        projection=self.scenario.projection,
                    )
                    draw.ellipse((lx - 4, ly - 4, lx + 4, ly + 4), fill=(*self.theme.accent, 230))
        image.paste(Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB"))

    def _draw_marker(
        self,
        draw: ImageDraw.ImageDraw,
        x: float,
        y: float,
        heading: float,
        colour: tuple[int, int, int],
    ) -> None:
        ang = math.radians(-heading)
        pts = []
        for dx, dy in ((11, 0), (-8, 6), (-5, 0), (-8, -6)):
            rx = dx * math.cos(ang) - dy * math.sin(ang)
            ry = dx * math.sin(ang) + dy * math.cos(ang)
            pts.append((x + rx, y + ry))
        draw.polygon(pts, fill=(*colour, 240), outline=(255, 255, 255, 180))

    def _draw_place_callouts(
        self,
        placer: LabelPlacer,
        camera: CameraState,
        year: float,
    ) -> None:
        shown = 0
        for place in self.scenario.places:
            if place.appear_year is not None and year < place.appear_year:
                continue
            x, y = project_lonlat(
                place.lon,
                place.lat,
                camera_lon=camera.lon,
                camera_lat=camera.lat,
                zoom=camera.zoom,
                width=self.width,
                height=self.height,
                projection=self.scenario.projection,
            )
            if not (20 < x < self.width - 20 and 20 < y < self.height - 110):
                continue
            if placer.add(place.name, (x, y)):
                shown += 1
            if shown >= 6:
                break

    def _draw_territory_callouts(
        self,
        placer: LabelPlacer,
        camera: CameraState,
        year: float,
    ) -> None:
        newest = None
        for territory in self.scenario.territories:
            if territory.start_year <= year <= territory.full_year + 6:
                newest = territory
        if newest is None:
            return
        ring = self._territory_ring(newest, year)
        parts = self._clip_territory_to_land(ring)
        area = sum(ring_area_km2(part) for part in parts) if parts else ring_area_km2(ring)
        x, y = project_lonlat(
            newest.capital[0],
            newest.capital[1],
            camera_lon=camera.lon,
            camera_lat=camera.lat,
            zoom=camera.zoom,
            width=self.width,
            height=self.height,
            projection=self.scenario.projection,
        )
        label = f"{newest.name}  ·  {format_year(year)}  ·  {area:,.0f} km²"
        placer.add(label, (x, y), offsets=((48, -40), (-48, -40), (48, 28), (-160, 28)))


def render_frame(
    scenario: Scenario,
    *,
    year: float | None = None,
    t_norm: float | None = None,
    width: int | None = None,
    height: int | None = None,
    supersample: int = 2,
    show_hud: bool = True,
    metric_hud: bool | None = None,
    font_scale: float | None = None,
    grain: float | None = None,
    border_width: int | None = None,
    subtitles: list | None = None,
) -> Image.Image:
    renderer = FrameRenderer(
        scenario,
        RenderOptions(
            width=width,
            height=height,
            supersample=supersample,
            show_hud=show_hud,
            show_title_card=False,
            metric_hud=scenario.metric_hud if metric_hud is None else metric_hud,
            font_scale=scenario.font_scale if font_scale is None else font_scale,
            grain=scenario.grain if grain is None else grain,
            border_width=scenario.border_width if border_width is None else border_width,
            subtitles=subtitles,
        ),
    )
    if t_norm is not None:
        return renderer.render_time(t_norm)
    if year is None:
        year = year_at_time(scenario, 1.0)
    return renderer.render_year(year)
