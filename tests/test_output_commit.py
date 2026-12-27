"""Verify the publication boundary without requiring an encoder binary."""

import pytest

from chronomap._output import staged_output


def test_interrupted_export_preserves_existing_result(tmp_path):
    out = tmp_path / "見本 1.mp4"
    out.write_bytes(b"approved")
    with pytest.raises(OSError, match="encoder interrupted"), staged_output(out) as stage:
        assert stage.name == out.name and stage != out
        stage.write_bytes(b"incomplete")
        assert out.read_bytes() == b"approved"
        raise OSError("encoder interrupted")
    assert out.read_bytes() == b"approved"
    assert list(tmp_path.iterdir()) == [out]


def test_empty_export_is_not_a_delivery(tmp_path):
    out = tmp_path / "out.mp4"
    with pytest.raises(RuntimeError, match="No data"), staged_output(out) as stage:
        stage.touch()
    assert not list(tmp_path.iterdir())


def test_replace_only_on_success(tmp_path):
    out = tmp_path / "sub" / "result.mp4"
    with staged_output(out) as stage:
        stage.write_bytes(b"first")
        assert not out.exists()
    with staged_output(out) as stage:
        stage.write_bytes(b"second")
        assert out.read_bytes() == b"first"
    assert out.read_bytes() == b"second"
    assert list(out.parent.iterdir()) == [out]


def test_list_with_audio_preserves_full_duration_and_neighbor(tmp_path):
    import json
    import shutil
    import subprocess
    import wave

    from PIL import Image

    from chronomap.video import write_mp4

    if not all(shutil.which(exe) for exe in ("ffmpeg", "ffprobe")):
        pytest.skip("needs ffmpeg and ffprobe")
    audio = tmp_path / "silence.wav"
    with wave.open(str(audio), "wb") as stream:
        stream.setparams((1, 2, 16000, 0, "NONE", "uncompressed"))
        stream.writeframes(bytes(16000))
    out = tmp_path / "map.mp4"
    neighbor = tmp_path / "map.mux.mp4"
    neighbor.write_bytes(b"neighbor")
    frames = [Image.new("RGB", (64, 36), (i * 12, 20, 70)) for i in range(12)]
    assert write_mp4(frames, out, width=64, height=36, fps=12, audio=audio) == out
    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)]
    )
    streams = {s["codec_type"]: s for s in json.loads(probe)["streams"]}
    assert int(streams["video"]["nb_frames"]) == 12
    for kind in ("audio", "video"):
        assert float(streams[kind]["duration"]) == pytest.approx(1.0, abs=0.03)
    assert neighbor.read_bytes() == b"neighbor"


def test_renderer_exception_keeps_previous_movie(tmp_path):
    from PIL import Image

    from chronomap.video import ffmpeg_available, write_mp4

    if not ffmpeg_available():
        pytest.skip("needs ffmpeg")

    class BrokenScene:
        def render_time(self, t):
            if t > 0:
                raise RuntimeError("scene interrupted")
            return Image.new("RGB", (64, 36))

    out = tmp_path / "map.mp4"
    out.write_bytes(b"approved")
    with pytest.raises(RuntimeError, match="scene interrupted"):
        write_mp4(None, out, width=64, height=36, fps=12, renderer=BrokenScene(), frame_count=3)
    assert out.read_bytes() == b"approved"
    assert list(tmp_path.iterdir()) == [out]
