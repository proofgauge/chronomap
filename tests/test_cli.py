from pathlib import Path

from chronomap.cli import main


def test_presets_command(capsys) -> None:
    assert main(["presets"]) == 0
    out = capsys.readouterr().out
    assert "roman-empire" in out
    assert "age-of-discovery" in out
    assert "silk-road" in out


def test_frame_command(tmp_path: Path) -> None:
    out = tmp_path / "frame.png"
    code = main(
        [
            "frame",
            "--preset",
            "roman-empire",
            "--year",
            "117",
            "--width",
            "640",
            "--height",
            "360",
            "--supersample",
            "1",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()


def test_render_command(tmp_path: Path) -> None:
    out = tmp_path / "clip.mp4"
    code = main(
        [
            "render",
            "--preset",
            "silk-road",
            "--width",
            "320",
            "--height",
            "180",
            "--fps",
            "4",
            "--duration",
            "0.5",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()
