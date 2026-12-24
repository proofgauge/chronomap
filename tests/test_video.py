from pathlib import Path

from chronomap.presets import load_preset
from chronomap.video import ffmpeg_available, render_scenario_mp4


def test_mp4_generation(tmp_path: Path) -> None:
    assert ffmpeg_available()
    scenario = load_preset("roman-empire")
    out = tmp_path / "demo.mp4"
    render_scenario_mp4(
        scenario,
        out,
        width=320,
        height=180,
        fps=4,
        duration=0.75,
        supersample=1,
    )
    assert out.is_file()
    assert out.stat().st_size > 1000
    header = out.read_bytes()[:32]
    assert b"ftyp" in header
