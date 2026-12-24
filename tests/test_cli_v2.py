from pathlib import Path

from chronomap.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def test_cli_imports_and_parameters(tmp_path: Path) -> None:
    out = tmp_path / "frame.png"
    srt = tmp_path / "chapters.srt"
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
            "--projection",
            "mercator",
            "--metric-hud",
            "--grain",
            "1.2",
            "--border-width",
            "2",
            "--font-scale",
            "1.1",
            "--geojson",
            str(FIXTURES / "sample.geojson"),
            "--gpx",
            str(FIXTURES / "sample.gpx"),
            "--kml",
            str(FIXTURES / "sample.kml"),
            "--subtitles",
            str(FIXTURES / "sample.srt"),
            "--export-srt",
            str(srt),
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()
    assert srt.is_file()
    assert "First Punic War" in srt.read_text(encoding="utf-8")


def test_preview_html_command(tmp_path: Path) -> None:
    out = tmp_path / "preview.html"
    code = main(
        [
            "preview-html",
            "--preset",
            "silk-road",
            "--width",
            "480",
            "--height",
            "270",
            "--keyframes",
            "3",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()
    assert "chronomap preview" in out.read_text(encoding="utf-8")


def test_config_overlay_and_audio_mux(tmp_path: Path) -> None:
    config = tmp_path / "cfg.yaml"
    config.write_text("metric_hud: true\nfps: 4\nduration: 0.5\n", encoding="utf-8")
    audio = tmp_path / "tone.wav"
    import subprocess

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.4",
            str(audio),
        ],
        check=True,
        capture_output=True,
    )
    out = tmp_path / "clip.mp4"
    code = main(
        [
            "render",
            "--preset",
            "roman-empire",
            "--width",
            "320",
            "--height",
            "180",
            "--config",
            str(config),
            "--audio",
            str(audio),
            "--speed",
            "1.0",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type"],
        capture_output=True,
        text=True,
        check=False,
    )
    # Probe the written file specifically.
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "audio" in probe.stdout
