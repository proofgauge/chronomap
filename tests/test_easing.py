from chronomap.easing import ease_in_out_cubic, ease_out_cubic, lerp


def test_ease_in_out_cubic_endpoints_and_midpoint() -> None:
    assert ease_in_out_cubic(0.0) == 0.0
    assert ease_in_out_cubic(1.0) == 1.0
    assert abs(ease_in_out_cubic(0.5) - 0.5) < 1e-12
    assert ease_in_out_cubic(-1.0) == 0.0
    assert ease_in_out_cubic(2.0) == 1.0


def test_ease_in_out_cubic_is_slow_near_ends() -> None:
    assert ease_in_out_cubic(0.25) < 0.25
    assert ease_in_out_cubic(0.75) > 0.75


def test_ease_out_cubic_and_lerp() -> None:
    assert ease_out_cubic(0.0) == 0.0
    assert ease_out_cubic(1.0) == 1.0
    assert lerp(10.0, 20.0, 0.25) == 12.5
