import math

from chronomap.projection import (
    interpolate_lon,
    inverse_mercator_y,
    mercator_y,
    project_lonlat,
    unproject_xy,
    wrap_lon,
)


def test_wrap_lon() -> None:
    assert wrap_lon(190) == -170
    assert wrap_lon(-190) == 170
    assert wrap_lon(0) == 0


def test_equirectangular_center_maps_to_viewport_center() -> None:
    x, y = project_lonlat(
        12.5,
        41.9,
        camera_lon=12.5,
        camera_lat=41.9,
        zoom=4.0,
        width=1920,
        height=1080,
        projection="equirectangular",
    )
    assert abs(x - 960) < 1e-6
    assert abs(y - 540) < 1e-6


def test_equirectangular_roundtrip() -> None:
    kwargs = dict(
        camera_lon=10.0,
        camera_lat=40.0,
        zoom=3.5,
        width=1280,
        height=720,
        projection="equirectangular",
    )
    x, y = project_lonlat(18.0, 36.0, **kwargs)
    lon, lat = unproject_xy(x, y, **kwargs)
    assert abs(lon - 18.0) < 1e-6
    assert abs(lat - 36.0) < 1e-6


def test_mercator_roundtrip() -> None:
    kwargs = dict(
        camera_lon=-9.0,
        camera_lat=20.0,
        zoom=1.4,
        width=1920,
        height=1080,
        projection="mercator",
    )
    x, y = project_lonlat(75.78, 11.25, **kwargs)
    lon, lat = unproject_xy(x, y, **kwargs)
    assert abs(lon - 75.78) < 1e-5
    assert abs(lat - 11.25) < 1e-5


def test_mercator_y_inverse() -> None:
    for lat in (-60.0, -12.5, 0.0, 33.3, 71.0):
        assert abs(inverse_mercator_y(mercator_y(lat)) - lat) < 1e-9


def test_interpolate_lon_crosses_dateline() -> None:
    mid = interpolate_lon(170.0, -170.0, 0.5)
    assert abs(abs(mid) - 180.0) < 1e-6 or abs(mid) > 179.0
    assert math.isfinite(mid)
