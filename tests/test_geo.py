from chronomap.geo import (
    densify_great_circle,
    morph_rings,
    ring_area_km2,
    slerp_lonlat,
)
from chronomap.scenario import format_year


def test_slerp_midpoint_stays_on_sphere() -> None:
    lon, lat = slerp_lonlat((0.0, 0.0), (90.0, 0.0), 0.5)
    assert abs(lon - 45.0) < 1e-6
    assert abs(lat) < 1e-6


def test_great_circle_densify_increases_points() -> None:
    pts = densify_great_circle([(-9.14, 38.72), (75.78, 11.25)], km_per_sample=200)
    assert len(pts) > 10
    assert pts[0] == (-9.14, 38.72)


def test_morph_rings_and_area() -> None:
    a = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]
    b = [(0.0, 0.0), (4.0, 0.0), (4.0, 2.0), (0.0, 2.0)]
    mid = morph_rings(a, b, 0.5, count=32)
    assert len(mid) == 32
    assert ring_area_km2(a) > 0
    assert ring_area_km2(b) > ring_area_km2(a)


def test_format_year() -> None:
    assert format_year(-264) == "264 BCE"
    assert format_year(117) == "117 CE"
