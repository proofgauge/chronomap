"""Live territory-area and route-distance metrics for the HUD."""

from __future__ import annotations

from dataclasses import dataclass

from chronomap.easing import ease_out_cubic
from chronomap.geo import densify_great_circle, path_length_km, ring_area_km2
from chronomap.scenario import Scenario, year_at_time


@dataclass(frozen=True)
class MetricSample:
    t_norm: float
    year: float
    value: float


@dataclass(frozen=True)
class MetricSeries:
    label: str
    unit: str
    samples: list[MetricSample]

    def value_at(self, t_norm: float) -> float:
        if not self.samples:
            return 0.0
        if t_norm <= self.samples[0].t_norm:
            return self.samples[0].value
        if t_norm >= self.samples[-1].t_norm:
            return self.samples[-1].value
        for left, right in zip(self.samples, self.samples[1:]):
            if left.t_norm <= t_norm <= right.t_norm:
                span = right.t_norm - left.t_norm
                u = 0.0 if span <= 0 else (t_norm - left.t_norm) / span
                return left.value + (right.value - left.value) * u
        return self.samples[-1].value


def territory_area_km2(scenario: Scenario, year: float) -> float:
    total = 0.0
    for territory in scenario.territories:
        if year < territory.start_year:
            continue
        if year >= territory.full_year:
            progress = 1.0
        else:
            span = territory.full_year - territory.start_year
            raw = 0.0 if span <= 0 else (year - territory.start_year) / span
            progress = ease_out_cubic(raw)
            # Keep the opening HUD from reading as empty on the annexation year.
            progress = max(progress, 0.08)
        total += ring_area_km2(territory.polygon) * max(0.0, min(1.0, progress))
    return total


def route_distance_km(scenario: Scenario, year: float) -> float:
    total = 0.0
    for route in scenario.routes:
        years = [wp.year for wp in route.waypoints]
        if year <= years[0]:
            continue
        pts = [(wp.lon, wp.lat) for wp in route.waypoints]
        path = densify_great_circle(pts, km_per_sample=90.0)
        if year >= years[-1]:
            total += path_length_km(path)
            continue
        frac = 0.0
        for i in range(1, len(years)):
            if years[i] >= year:
                span = years[i] - years[i - 1]
                u = 0.0 if span == 0 else (year - years[i - 1]) / span
                frac = ((i - 1) + u) / (len(years) - 1)
                break
        count = max(2, int(round(1 + (len(path) - 1) * frac)))
        total += path_length_km(path[:count])
    return total


def build_metric_series(scenario: Scenario, samples: int = 48) -> MetricSeries:
    samples = max(2, samples)
    use_area = bool(scenario.territories)
    label = "Territory area" if use_area else "Route distance"
    unit = "km²" if use_area else "km"
    series: list[MetricSample] = []
    for i in range(samples):
        t_norm = i / (samples - 1)
        year = year_at_time(scenario, t_norm)
        if use_area:
            value = territory_area_km2(scenario, year)
        else:
            value = route_distance_km(scenario, year)
        series.append(MetricSample(t_norm=t_norm, year=year, value=value))
    return MetricSeries(label=label, unit=unit, samples=series)
