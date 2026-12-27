import json
import subprocess
import wave

import pytest
from PIL import Image

from chronomap.presets import load_preset
from chronomap.video import render_scenario_mp4, write_mp4


def test_preview_overrides_are_local(tmp_path):
    scene = load_preset("roman-empire")
    before = (scene.width, scene.height, scene.fps, scene.duration)
    render_scenario_mp4(
        scene, tmp_path / "preview.mp4", width=320, height=180, fps=4, duration=0.75
    )
    assert (scene.width, scene.height, scene.fps, scene.duration) == before


@pytest.mark.parametrize("option", ["fps", "width", "height", "duration"])
def test_invalid_preview_keeps_source_and_output(option, tmp_path):
    scene = load_preset("roman-empire")
    old = getattr(scene, option)
    out = tmp_path / "preview.mp4"
    out.write_bytes(b"previous")
    with pytest.raises(ValueError):
        render_scenario_mp4(scene, out, **{option: 0})
    assert getattr(scene, option) == old
    assert out.read_bytes() == b"previous"


def test_excerpt_audio_matches_actual_frame_count(tmp_path):
    class Excerpt:
        scenario = load_preset("roman-empire")

        def render_time(self, t):
            return Image.new("RGB", (64, 36), (0, round(t * 255), 0))

    audio = tmp_path / "short.wav"
    with wave.open(str(audio), "wb") as track:
        track.setparams((1, 2, 16000, 0, "NONE", ""))
        track.writeframes(bytes(3200))
    out = write_mp4(
        None,
        tmp_path / "excerpt.mp4",
        width=64,
        height=36,
        fps=10,
        renderer=Excerpt(),
        frame_count=7,
        audio=audio,
    )
    streams = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)]
        )
    )["streams"]
    assert {stream["codec_type"] for stream in streams} == {"audio", "video"}
    for stream in streams:
        assert float(stream["duration"]) == pytest.approx(0.7, abs=0.04)
