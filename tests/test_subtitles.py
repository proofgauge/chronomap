from pathlib import Path

from chronomap.presets import load_preset
from chronomap.subtitles import (
    dump_srt,
    generate_scenario_srt,
    load_srt,
    parse_srt,
    parse_timestamp,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_and_roundtrip_srt() -> None:
    cues = load_srt(FIXTURES / "sample.srt")
    assert len(cues) == 2
    assert cues[0].text.startswith("The Roman Empire")
    assert parse_timestamp("00:00:01,200") == 1.2
    again = parse_srt(dump_srt(cues))
    assert again[1].text.endswith("western sea.")


def test_generate_scenario_srt_includes_events() -> None:
    scenario = load_preset("roman-empire")
    scenario.duration = 6.0
    cues = generate_scenario_srt(scenario)
    texts = " ".join(cue.text for cue in cues)
    assert "The Roman Empire" in texts
    assert "First Punic War" in texts
    assert cues[0].start == 0.0
    assert all(cue.end > cue.start for cue in cues)
