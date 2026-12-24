from chronomap.camera import CameraKeyframe, interpolate_camera
from chronomap.easing import ease_in_out_cubic


def test_camera_holds_endpoints() -> None:
    frames = [
        CameraKeyframe(0.0, 12.0, 42.0, 6.0),
        CameraKeyframe(1.0, 18.0, 38.0, 3.0),
    ]
    start = interpolate_camera(frames, 0.0)
    end = interpolate_camera(frames, 1.0)
    assert start.lon == 12.0 and start.zoom == 6.0
    assert end.lon == 18.0 and end.lat == 38.0


def test_camera_uses_cubic_easing() -> None:
    frames = [
        CameraKeyframe(0.0, 0.0, 0.0, 1.0),
        CameraKeyframe(1.0, 10.0, 20.0, 4.0),
    ]
    mid = interpolate_camera(frames, 0.25)
    e = ease_in_out_cubic(0.25)
    assert abs(mid.lon - 10.0 * e) < 1e-9
    assert abs(mid.lat - 20.0 * e) < 1e-9
    expected_zoom = 1.0 * ((4.0 / 1.0) ** e)
    assert abs(mid.zoom - expected_zoom) < 1e-9
