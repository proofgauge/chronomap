"""Exercise the real HUD and SRT timing on a blank canvas without geographic data."""

import json
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from chronomap import preview, render
from chronomap.hud import active_event
from chronomap.scenario import era_at_year, parse_scenario, year_at_time
from chronomap.subtitles import cue_at_time, dump_srt, generate_scenario_srt, parse_srt


def scene(start, end, events, *, count=5, fps=4, **extra):
    return parse_scenario(
        {
            "title": "Glow",
            "chapter": "Chapter",
            "timeline": {"start_year": start, "end_year": end},
            "output": {"duration": count / fps, "fps": fps, "width": 320, "height": 180},
            "events": events,
            **extra,
        }
    )


def check_frames(scenario, expected):
    original = generate_scenario_srt(scenario)
    saved = parse_srt(dump_srt(original))
    assert len(expected) == scenario.frame_count
    assert original == saved
    assert all(0 <= c.start < c.end <= len(expected) / scenario.fps for c in saved)
    names = {event.title for event in scenario.events}
    for index, name in enumerate(expected):
        progress = index / max(1, len(expected) - 1)
        year = year_at_time(scenario, progress)
        card = active_event(scenario, year)
        assert (card.title if card else None) == name, (index, year)
        for t in (index / scenario.fps, scenario.presentation_time(progress)):
            cue = cue_at_time(saved, t)
            visible = [c for c in saved if c.start <= t < c.end]
            if name is None:
                assert not names.intersection(c.text.splitlines()[0] for c in visible)
            else:
                assert visible == [cue]
                assert cue.text.splitlines()[0] == name


@pytest.mark.parametrize(("start", "end"), [(2, 0), (0, 2), (-2, 0), (0, -2)])
def test_no_early_final_card_or_subtitle(start, end):
    s = scene(start, end, [{"year": end, "title": "Final"}], count=3)
    s.duration = 0.72  # Does not divide evenly into frames.
    check_frames(s, [None, None, "Final"])
    cues = generate_scenario_srt(s)
    assert [cue_at_time(cues, i / 4).text for i in range(3)] == ["Glow", "Glow", "Final"]
    assert (cues[-1].start, cues[-1].end) == (0.5, 0.75)


@pytest.mark.parametrize(("start", "end"), [(0, 4), (4, 0)])
@pytest.mark.parametrize("fps", [1, 3, 24, 30, 1000])
def test_unsorted_holds_follow_playback_and_do_not_resurface(start, end, fps):
    direction = 1 if end > start else -1
    s = scene(
        start,
        end,
        [
            {"year": start + 2 * direction, "title": "Second", "hold_years": 1},
            {"year": start + direction, "title": "First", "hold_years": 10},
        ],
        fps=fps,
    )
    check_frames(s, [None, "First", "Second", "Second", None])


@pytest.mark.parametrize(("start", "end"), [(0, 4), (4, 0)])
def test_outside_markers_cannot_leak_into_the_clip(start, end):
    s = scene(
        start,
        end,
        [{"year": y, "title": "Outside", "hold_years": 10} for y in (-1, 5)],
        eras=[{"year": -1, "label": "Earlier"}, {"year": 5, "label": "Later"}],
    )
    check_frames(s, [None] * 5)
    assert not any(era_at_year(s, year) for year in range(-1, 6))
    assert active_event(s, -1) is None and active_event(s, 5) is None


@pytest.mark.parametrize(("start", "end"), [(0, 4), (4, 0)])
def test_same_year_last_declaration_wins_for_one_frame(start, end):
    s = scene(
        start,
        end,
        [
            {"year": 2, "title": "Old", "hold_years": 6},
            {"year": 2, "title": "New", "hold_years": 0, "text": "Detail"},
        ],
        fps=1,
    )
    check_frames(s, [None, None, "New", None, None])
    cues = generate_scenario_srt(s)
    assert cue_at_time(cues, 2).text == "New\nDetail"
    assert "Old" not in dump_srt(cues)


@pytest.mark.parametrize(("start", "end", "a", "b"), [(0, 8, 1, 2), (8, 0, 7, 6)])
def test_two_crossings_between_frames_show_only_the_last_reached_event(start, end, a, b):
    s = scene(
        start,
        end,
        [
            {"year": b, "title": "Last", "hold_years": 0},
            {"year": a, "title": "Skipped"},
        ],
        count=3,
    )
    check_frames(s, [None, "Last", None])


@pytest.mark.parametrize(("start", "end"), [(0.1, 0.9), (0.9, 0.1)])
def test_fractional_years_and_inclusive_hold_endpoints(start, end):
    s = scene(start, end, [{"year": 0.5, "title": "Peak", "hold_years": 0.2}])
    check_frames(s, [None, None, "Peak", "Peak", None])


def test_era_markers_change_when_the_playback_reaches_them():
    s = scene(
        4,
        0,
        [],
        eras=[
            {"year": 1, "label": "Lower"},
            {"year": 3, "label": "Earlier label"},
            {"year": 3, "label": "Upper"},
        ],
    )
    assert [era_at_year(s, year) for year in range(4, -1, -1)] == [
        "",
        "Upper",
        "Upper",
        "Lower",
        "Lower",
    ]
    cues = generate_scenario_srt(s)
    assert "Earlier label" not in dump_srt(cues)
    assert cue_at_time(cues, 0.25).text.startswith("Upper")
    assert cue_at_time(cues, 0.75).text.startswith("Lower")


def test_card_has_priority_over_a_title_era_and_route():
    s = scene(
        4,
        0,
        [{"year": 4, "title": "Opening", "hold_years": 1}],
        eras=[{"year": 3, "label": "Phase"}],
        routes=[
            {
                "name": "Trip",
                "waypoints": [
                    {"year": 4, "lon": 0, "lat": 0, "label": "A"},
                    {"year": 3, "lon": 0, "lat": 1, "label": "B"},
                ],
            }
        ],
    )
    check_frames(s, ["Opening", "Opening", None, None, None])


def test_one_frame_can_only_represent_the_opening_year():
    s = scene(2, 0, [{"year": 0, "title": "Final"}, {"year": 2, "title": "Start"}], count=1)
    check_frames(s, ["Start"])
    assert active_event(s, 0) is None
    assert year_at_time(s, 1) == 2


@pytest.mark.parametrize(
    "field,value",
    [
        ("year", float("nan")),
        ("year", float("inf")),
        ("hold_years", float("inf")),
        ("hold_years", -1),
    ],
)
def test_bad_event_timing_rejected(field, value):
    with pytest.raises(ValueError, match=field):
        scene(2, 0, [{"year": 0, "title": "Invalid", field: value}])


@pytest.fixture
def blank_map(monkeypatch):
    monkeypatch.setattr(render, "load_region", lambda _: SimpleNamespace(land=[]))
    monkeypatch.setattr(
        render.FrameRenderer, "_render_map", lambda *args: Image.new("RGB", (320, 180))
    )


@pytest.mark.parametrize("burn", [False, True])
def test_painted_text_and_chapter_visibility_match_the_frame(burn, blank_map, monkeypatch):
    s = scene(2, 0, [{"year": 0, "title": "Final"}], count=3)
    labels = []
    original = ImageDraw.ImageDraw.text

    def record(self, xy, text, *args, **kwargs):
        labels.append(text)
        return original(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", record)
    opts = render.RenderOptions(subtitles=generate_scenario_srt(s) if burn else None)
    renderer = render.FrameRenderer(s, opts)
    for i, year in enumerate(("2 CE", "1 CE", "0")):
        labels.clear()
        image = renderer.render_time(i / 2)
        assert image.size == (320, 180)
        assert year in labels
        assert labels.count("Final") == int(i == 2)
        if burn:
            assert labels.count("Glow") == int(i < 2)
        assert ("Chapter" in labels) == (i != 2)


def test_opening_card_is_not_hidden_by_the_title(blank_map, monkeypatch):
    s = scene(2, 0, [{"year": 2, "title": "Opening"}], count=1)
    calls = []
    monkeypatch.setattr(render, "draw_event_card", lambda *_: calls.append("event"))
    monkeypatch.setattr(render, "draw_title_card", lambda *_: calls.append("title"))
    render.FrameRenderer(s).render_time(0)
    assert calls == ["event"]


@pytest.mark.parametrize("count", [1, 3, 5])
def test_preview_links_to_actual_frames_in_playback_order(count, blank_map):
    s = scene(
        2,
        0,
        [
            {"year": 0, "title": "Final"},
            {"year": 1, "title": "Old"},
            {"year": 1, "title": "Middle"},
            {"year": 2, "title": "First"},
            {"year": 3, "title": "Outside"},
        ],
        count=count,
    )
    html = preview.build_preview_html(s, width=320, height=180, keyframes=6)
    data = json.loads(html.split("const DATA = ", 1)[1].split(";\n", 1)[0])
    assert len(data["frames"]) == count
    assert [m["title"] for m in data["chapters"]] == (
        ["First"] if count == 1 else ["First", "Middle", "Final"]
    )
    by_time = {frame["t"]: frame["year"] for frame in data["frames"]}
    for chapter in data["chapters"]:
        event = active_event(s, by_time[chapter["t"]])
        assert event.title == chapter["title"]
