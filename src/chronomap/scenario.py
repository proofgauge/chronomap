"""YAML scenario schema for chronomap."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import yaml

from chronomap.camera import CameraKeyframe
from chronomap.geodata import VALID_REGIONS
from chronomap.projection import VALID_PROJECTIONS
from chronomap.themes import THEMES


@dataclass
class TerritoryKeyframe:
    year: float
    polygon: list[tuple[float, float]]


@dataclass
class Territory:
    name: str
    start_year: float
    full_year: float
    capital: tuple[float, float]
    color: tuple[int, int, int]
    polygon: list[tuple[float, float]]
    fill: str = "radial"
    keyframes: list[TerritoryKeyframe] = field(default_factory=list)


@dataclass
class RouteWaypoint:
    lon: float
    lat: float
    year: float
    label: str | None = None


@dataclass
class Route:
    name: str
    waypoints: list[RouteWaypoint]
    style: str = "great-circle"
    color: tuple[int, int, int] | None = None


@dataclass
class Place:
    name: str
    lon: float
    lat: float
    appear_year: float | None = None
    kind: str = "city"


@dataclass
class EventCard:
    year: float
    title: str
    text: str
    hold_years: float = 8.0

    @property
    def caption(self) -> str:
        return f"{self.title}\n{self.text}" if self.text else self.title


@dataclass
class EraLabel:
    year: float
    label: str


@dataclass
class LegendItem:
    label: str
    color: tuple[int, int, int]


@dataclass
class Scenario:
    id: str
    title: str
    subtitle: str
    theme: str
    region: str
    projection: str
    width: int
    height: int
    fps: int
    duration: float
    start_year: float
    end_year: float
    camera: list[CameraKeyframe]
    territories: list[Territory]
    routes: list[Route]
    places: list[Place]
    events: list[EventCard]
    eras: list[EraLabel]
    legend: list[LegendItem]
    chapter: str | None = None
    source_path: Path | None = None
    grain: float = 1.0
    border_width: int = 2
    font_scale: float = 1.0
    dpi: int = 96
    speed: float = 1.0
    metric_hud: bool = False
    audio: str | None = None
    subtitles: str | None = None
    extra_inputs: list[Path] = field(default_factory=list, repr=False, compare=False)

    @property
    def input_paths(self) -> tuple[Path, ...]:
        files = (self.source_path, self.audio, self.subtitles, *self.extra_inputs)
        return tuple(Path(path) for path in files if path)

    @property
    def frame_count(self) -> int:
        if self.duration <= 0 or not math.isfinite(self.duration):
            raise ValueError("duration must be positive and finite")
        if self.fps <= 0 or not math.isfinite(self.fps):
            raise ValueError("fps must be positive and finite")
        return max(1, int(round(self.duration * self.fps)))

    def presentation_time(self, progress: float) -> float:
        """The renderer samples both endpoints across N frames, at times 0 to (N-1)/fps."""
        return round(progress * (self.frame_count - 1) / self.fps, 9)


def _as_rgb(value: Any, default: tuple[int, int, int]) -> tuple[int, int, int]:
    if value is None:
        return default
    if isinstance(value, str) and value.startswith("#") and len(value) == 7:
        return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return int(value[0]), int(value[1]), int(value[2])
    raise ValueError(f"invalid colour: {value!r}")


def _as_lonlat(value: Any) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"expected [lon, lat], got {value!r}")
    return float(value[0]), float(value[1])


def _as_ring(value: Any) -> list[tuple[float, float]]:
    if not isinstance(value, list) or len(value) < 3:
        raise ValueError("polygon ring needs at least 3 points")
    return [_as_lonlat(pt) for pt in value]


def _require(data: dict, key: str) -> Any:
    if key not in data:
        raise ValueError(f"scenario missing required field '{key}'")
    return data[key]


def parse_scenario(data: dict, source_path: Path | None = None) -> Scenario:
    if not isinstance(data, dict):
        raise ValueError("scenario root must be a mapping")

    theme = str(data.get("theme", "parchment"))
    if theme not in THEMES:
        raise ValueError(f"unknown theme '{theme}'")
    region = str(data.get("region", "world"))
    if region not in VALID_REGIONS:
        raise ValueError(f"unknown region '{region}'")
    projection = str(data.get("projection", "equirectangular"))
    if projection not in VALID_PROJECTIONS:
        raise ValueError(f"unknown projection '{projection}'")

    output = data.get("output") or {}
    aspect = str(output.get("aspect", data.get("aspect", "16:9")))
    if aspect == "9:16":
        default_w, default_h = 1080, 1920
    else:
        default_w, default_h = 1920, 1080
    width = int(output.get("width", data.get("width", default_w)))
    height = int(output.get("height", data.get("height", default_h)))
    if width % 2 or height % 2:
        raise ValueError("output width and height must be even for yuv420p")

    timeline = data.get("timeline") or {}
    start_year = float(timeline.get("start_year", data.get("start_year", 0)))
    end_year = float(timeline.get("end_year", data.get("end_year", 1)))
    if not all(math.isfinite(y) for y in (start_year, end_year, end_year - start_year)):
        raise ValueError("timeline years and span must be finite")
    if end_year == start_year:
        raise ValueError("timeline start_year and end_year must differ")

    camera_raw = data.get("camera") or [{"t": 0.0, "lon": 0.0, "lat": 20.0, "zoom": 1.15}]
    camera = [
        CameraKeyframe(
            t=float(item.get("t", 0.0)),
            lon=float(item["lon"]),
            lat=float(item["lat"]),
            zoom=float(item.get("zoom", 1.2)),
        )
        for item in camera_raw
    ]

    territories: list[Territory] = []
    for item in data.get("territories") or []:
        keyframes = [
            TerritoryKeyframe(year=float(kf["year"]), polygon=_as_ring(kf["polygon"]))
            for kf in item.get("keyframes") or []
        ]
        polygon = _as_ring(item["polygon"]) if "polygon" in item else (
            keyframes[0].polygon if keyframes else None
        )
        if polygon is None:
            raise ValueError(f"territory '{item.get('name')}' needs a polygon or keyframes")
        territories.append(
            Territory(
                name=str(item.get("name", "Territory")),
                start_year=float(item.get("start_year", start_year)),
                full_year=float(item.get("full_year", item.get("start_year", start_year))),
                capital=_as_lonlat(item.get("capital", polygon[0])),
                color=_as_rgb(item.get("color"), (156, 48, 38)),
                polygon=polygon,
                fill=str(item.get("fill", "radial")),
                keyframes=keyframes,
            )
        )

    routes: list[Route] = []
    for item in data.get("routes") or []:
        waypoints = []
        for wp in item.get("waypoints") or item.get("points") or []:
            if isinstance(wp, dict):
                waypoints.append(
                    RouteWaypoint(
                        lon=float(wp["lon"]),
                        lat=float(wp["lat"]),
                        year=float(wp["year"]),
                        label=wp.get("label"),
                    )
                )
            else:
                lon, lat = _as_lonlat(wp)
                waypoints.append(RouteWaypoint(lon=lon, lat=lat, year=start_year))
        if len(waypoints) < 2:
            raise ValueError(f"route '{item.get('name')}' needs at least 2 waypoints")
        routes.append(
            Route(
                name=str(item.get("name", "Route")),
                waypoints=waypoints,
                style=str(item.get("style", "great-circle")),
                color=_as_rgb(item.get("color"), None) if item.get("color") is not None else None,
            )
        )

    places = [
        Place(
            name=str(item["name"]),
            lon=float(item["lon"]),
            lat=float(item["lat"]),
            appear_year=None if item.get("appear_year") is None else float(item["appear_year"]),
            kind=str(item.get("kind", "city")),
        )
        for item in data.get("places") or []
    ]
    events = [
        EventCard(
            year=float(item["year"]),
            title=str(item["title"]),
            text=str(item.get("text", "")),
            hold_years=float(item.get("hold_years", 8.0)),
        )
        for item in data.get("events") or []
    ]
    for event in events:
        if not math.isfinite(event.year):
            raise ValueError("event year must be finite")
        if not math.isfinite(event.hold_years) or event.hold_years < 0:
            raise ValueError("event hold_years must be finite and non-negative")
    eras = [
        EraLabel(year=float(item["year"]), label=str(item["label"]))
        for item in (timeline.get("eras") or data.get("eras") or [])
    ]
    if any(not math.isfinite(era.year) for era in eras):
        raise ValueError("era year must be finite")
    legend = [
        LegendItem(label=str(item["label"]), color=_as_rgb(item.get("color"), (156, 48, 38)))
        for item in data.get("legend") or []
    ]

    return Scenario(
        id=str(data.get("id", "scenario")),
        title=str(_require(data, "title")),
        subtitle=str(data.get("subtitle", "")),
        theme=theme,
        region=region,
        projection=projection,
        width=width,
        height=height,
        fps=int(output.get("fps", data.get("fps", 24))),
        duration=float(output.get("duration", data.get("duration", 8.0))),
        start_year=start_year,
        end_year=end_year,
        camera=camera,
        territories=territories,
        routes=routes,
        places=places,
        events=events,
        eras=eras,
        legend=legend,
        chapter=data.get("chapter"),
        source_path=source_path,
        grain=float(data.get("grain", 1.0)),
        border_width=int(data.get("border_width", 2)),
        font_scale=float(data.get("font_scale", 1.0)),
        dpi=int(data.get("dpi", 96)),
        speed=float(data.get("speed", 1.0)),
        metric_hud=bool(data.get("metric_hud", False)),
        audio=data.get("audio"),
        subtitles=data.get("subtitles"),
    )


def load_scenario(path: str | Path) -> Scenario:
    from chronomap.importers import apply_scenario_imports

    source = Path(path).absolute()
    with source.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    scenario = parse_scenario(data, source_path=source)
    apply_scenario_imports(scenario, data, source.parent)
    return scenario


def year_at_time(scenario: Scenario, t_norm: float) -> float:
    if t_norm <= 0 or scenario.frame_count == 1:
        return scenario.start_year
    if t_norm >= 1:
        return scenario.end_year
    return scenario.start_year + (scenario.end_year - scenario.start_year) * t_norm


def in_timeline(scenario: Scenario, year: float) -> bool:
    """Do any frames represent this part of the timeline?"""
    if scenario.frame_count == 1:
        return year == scenario.start_year
    low, high = sorted((scenario.start_year, scenario.end_year))
    return low <= year <= high


def frame_position(scenario: Scenario, year: float) -> float:
    """Fractional frame index in playback order, snapping numerical noise at ticks."""
    span = scenario.end_year - scenario.start_year
    last = scenario.frame_count - 1
    progress = min(1.0, max(0.0, (year - scenario.start_year) / span))
    position = progress * last
    nearest = round(position)
    if last and year == year_at_time(scenario, nearest / last):
        return float(nearest)
    return float(nearest) if abs(position - nearest) <= 1e-9 else position


@dataclass(frozen=True)
class EventWindow:
    event: EventCard
    first: int
    stop: int  # exclusive


_Marker = TypeVar("_Marker", EventCard, EraLabel)


def frame_markers(scenario: Scenario, markers: list[_Marker]) -> dict[int, _Marker]:
    """Later crossings win within a frame. A stable sort breaks exact ties by input."""
    direction = 1 if scenario.end_year > scenario.start_year else -1
    starts: dict[int, _Marker] = {}
    for marker in sorted(markers, key=lambda m: direction * m.year):
        if in_timeline(scenario, marker.year):
            starts[math.ceil(frame_position(scenario, marker.year))] = marker
    return starts


def event_windows(scenario: Scenario) -> list[EventWindow]:
    """Resolve the single event slot in playback order, before rendering or SRT export."""
    direction = 1 if scenario.end_year > scenario.start_year else -1
    starts = frame_markers(scenario, scenario.events)
    result = []
    next_start = scenario.frame_count
    for first, event in reversed(starts.items()):
        through = event.year + direction * event.hold_years
        stop = max(first + 1, math.floor(frame_position(scenario, through)) + 1)
        result.append(EventWindow(event, first, min(stop, next_start)))
        next_start = first
    return result[::-1]


def format_year(year: float) -> str:
    rounded = int(round(year))
    if rounded < 0:
        return f"{abs(rounded)} BCE"
    if rounded == 0:
        return "0"
    return f"{rounded} CE"


def era_at_year(scenario: Scenario, year: float) -> str:
    if not in_timeline(scenario, year):
        return ""
    reached = frame_position(scenario, year)
    for era in reversed(frame_markers(scenario, scenario.eras).values()):
        if frame_position(scenario, era.year) <= reached:
            return era.label
    return ""
