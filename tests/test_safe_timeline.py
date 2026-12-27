"""Synthetic chapter and file checks without rendering a geographic dataset."""

import json
from pathlib import Path

import pytest
from PIL import Image

from chronomap import cli, preview, video
from chronomap.scenario import format_year, load_scenario, parse_scenario
from chronomap.subtitles import cue_at_time, dump_srt, generate_scenario_srt, parse_srt


def scene():
    return {
        "title": "Atlas",
        "timeline": {"start_year": 2000, "end_year": 2010},
        "output": {"duration": 5, "fps": 10, "width": 64, "height": 36},
        "events": [{"year": 2010, "title": "End"}],
    }


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "atlas.yaml"
    path.write_text(json.dumps(scene()), encoding="utf-8")
    return path


def unexpected(*args, **kwargs):
    pytest.fail("Conflicting files must be rejected before rendering")


@pytest.mark.parametrize("command", ["frame", "render", "preview-html"])
@pytest.mark.parametrize("flag", ["--out", "--export-srt"])
def test_no_output_may_alias_scenario(source, command, flag, monkeypatch, capsys):
    monkeypatch.setattr(cli, "render_frame", unexpected)
    monkeypatch.setattr(cli, "render_scenario_mp4", unexpected)
    monkeypatch.setattr(cli, "write_preview_html", unexpected)
    alias = source.with_name("output")
    alias.hardlink_to(source)
    original = source.read_bytes()
    other = source.with_name("separate")
    args = [command, str(source), flag, str(alias)]
    if flag == "--export-srt":
        args += ["--out", str(other), "--subtitles", str(source.with_name("missing.srt"))]
    assert cli.main(args) == 1
    assert "separate" in capsys.readouterr().err
    assert source.read_bytes() == original and alias.samefile(source)
    assert not other.exists()


@pytest.mark.parametrize("flag", ["--subtitles", "--audio", "--config", "--geojson"])
def test_protect_auxiliary_inputs(source, flag, monkeypatch):
    monkeypatch.setattr(cli, "render_frame", unexpected)
    other = source.with_name("data.geojson")
    data = {"type": "FeatureCollection", "features": []} if flag == "--geojson" else {}
    original = json.dumps(data).encode()
    other.write_bytes(original)
    target = source.with_name("still.png")
    args = ["frame", str(source), flag, str(other), "--export-srt", str(other)]
    assert cli.main([*args, "--out", str(target)]) == 1
    assert other.read_bytes() == original and not target.exists()


def test_declared_import_protected_by_python_exports(source, monkeypatch):
    geography = source.with_name("data.geojson")
    geography.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
    source.write_text(json.dumps({**scene(), "imports": [geography.name]}), encoding="utf-8")
    scenario = load_scenario(source)
    monkeypatch.setattr(preview, "build_preview_html", unexpected)
    monkeypatch.setattr(video, "FrameRenderer", unexpected)
    with pytest.raises(ValueError, match="separate"):
        preview.write_preview_html(scenario, geography)
    with pytest.raises(ValueError, match="separate"):
        video.render_scenario_mp4(scenario, geography)


def test_missing_primary_and_srt_alias(source, monkeypatch):
    monkeypatch.setattr(cli, "render_frame", unexpected)
    out = source.with_name("frame.png")
    alias = out.parent / "unused" / ".." / out.name
    assert cli.main(["frame", str(source), "--out", str(out), "--export-srt", str(alias)]) == 1
    assert not out.exists()


@pytest.mark.parametrize("failure", ["missing_input", "captions", "rename"])
def test_failed_export_keeps_both_files_and_can_retry(source, monkeypatch, failure):
    png, srt = source.with_name("map.png"), source.with_name("map.srt")
    png.write_bytes(b"old image")
    srt.write_bytes(b"old captions")
    args = ["frame", str(source), "--out", str(png), "--export-srt", str(srt)]
    monkeypatch.setattr(cli, "render_frame", lambda *a, **kw: Image.new("RGB", (64, 36)))
    original = Path.replace

    def fail_publish(path, target):
        if target == png:
            raise OSError("rename failed")
        return original(path, target)

    def fail_captions(path, cues):
        path.write_bytes(b"partial")
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        more = []
        if failure == "missing_input":
            more = ["--subtitles", str(source.with_name("missing.srt"))]
        elif failure == "captions":
            patch.setattr(cli, "write_srt", fail_captions)
        else:
            patch.setattr(Path, "replace", fail_publish)
        assert cli.main([*args, *more]) == 1
    assert png.read_bytes() == b"old image"
    assert srt.read_bytes() == b"old captions"
    assert set(source.parent.iterdir()) == {source, png, srt}
    assert cli.main(args) == 0
    with Image.open(png) as image:
        image.verify()
    assert "00:00:04,900 --> 00:00:05,000" in srt.read_text(encoding="utf-8")


@pytest.mark.parametrize(("start", "end"), [(-10, 0), (12, 0), (0, 10)])
def test_captions_match_the_final_frame_in_both_directions(start, end):
    data = scene()
    data["timeline"] = {"start_year": start, "end_year": end}
    data["output"].update(duration=1.18, fps=3)
    data["events"] = [{"year": end, "title": "Final"}, {"year": 100, "title": "Outside"}]
    scenario = parse_scenario(data)
    cues = parse_srt(dump_srt(generate_scenario_srt(scenario)))
    assert scenario.frame_count == 4
    assert cues[-1].start == 1 and cues[-1].end == pytest.approx(1.333)
    assert cue_at_time(cues, scenario.presentation_time(1)).text == "Final"
    assert cue_at_time(cues, cues[-1].end) is None
    assert all(0 <= c.start < c.end <= 4 / 3 and "Outside" not in c.text for c in cues)
    assert format_year(0) == "0" and format_year(-1) == "1 BCE"


def test_one_frame_only_represents_the_opening_year():
    data = scene()
    data["output"].update(duration=0.01, fps=24)
    cues = generate_scenario_srt(parse_scenario(data))
    assert [(cue.text, cue.start, cue.end) for cue in cues] == [("Atlas", 0.0, 0.041)]
