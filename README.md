# chronomap

![chronomap demo](docs/demo.gif)

![chronomap proof sheet](docs/proof-sheet.png)

Museum-grade, CPU-only Python engine for historical map, territory-expansion, and maritime-voyage timelapse videos.

**v2.1 Studio UI** adds a local interactive studio, plus GeoJSON/GPX/KML import, audio muxing, SRT captions, a live metric HUD, and a self-contained HTML timeline scrubber.

Runtime rendering is fully offline. Coastlines are bundled from Natural Earth 1:50m (public domain). Frames are piped to `ffmpeg` for H.264 MP4.

## Install

```bash
pip install -e ".[dev]"
```

`ffmpeg` must be on `PATH` for MP4 output and audio muxing.

## Studio UI

```bash
chronomap studio
chronomap studio --host 127.0.0.1 --port 8765 --no-open
```

The studio serves a dark-mode page at `http://127.0.0.1:8765/` with preset, theme, projection, year scrubber, DPI, grain, border width, font scale, and metric HUD controls. Live frames come from `POST /api/preview`. **Copy CLI Command** writes the matching `chronomap render` invocation, and **Render MP4** calls `POST /api/render`.

## CLI

```bash
chronomap presets
chronomap render --preset roman-empire --out roman-empire.mp4
chronomap render scenario.yaml --out video.mp4
chronomap frame --preset roman-empire --year 117 --out poster.png
chronomap render --preset silk-road --shorts --out silk-road-vertical.mp4
```

### Imports, audio, captions, and HUD

```bash
chronomap render scenario.yaml --geojson borders.geojson --gpx voyage.gpx --kml route.kml --out video.mp4
chronomap render --preset roman-empire --audio narration.wav --subtitles captions.srt --out video.mp4
chronomap render --preset roman-empire --export-srt chapters.srt --out video.mp4
chronomap frame --preset roman-empire --year 117 --metric-hud --out poster.png
chronomap preview-html --preset age-of-discovery --out preview.html
```

### Styling and camera parameters

```bash
chronomap render --preset silk-road \
  --projection mercator \
  --dpi 96 \
  --grain 1.1 \
  --border-width 2 \
  --font-scale 1.05 \
  --fps 24 \
  --duration 8 \
  --speed 1.0 \
  --config style.yaml \
  --metric-hud \
  --out silk-road.mp4
```

Supported themes: `parchment`, `nautical`, `satellite-dark`.

Projections: `equirectangular`, `mercator`.

Output aspects: 16:9 (`1920x1080`) and 9:16 YouTube Shorts (`1080x1920`).

`--speed` shortens duration (`duration / speed`). `--dpi` above 96 scales output resolution when width and height are omitted. `--config` accepts JSON or YAML overlays for the same flags.

## Scenario YAML

A scenario describes the timeline, camera keyframes, territories, routes, places, events, and legend. Camera motion uses `ease_in_out_cubic`. Territory fill can be `radial`, `political`, or `morph`. Routes follow great circles or Catmull-Rom splines.

```yaml
title: Custom Voyage
theme: nautical
projection: mercator
metric_hud: true
grain: 1.0
border_width: 2
font_scale: 1.0
audio: score.wav
subtitles: captions.srt
geojson: borders.geojson
gpx: voyage.gpx
imports:
  - kml: route.kml
timeline:
  start_year: 1497
  end_year: 1522
camera:
  - {t: 0.0, lon: -9.1, lat: 38.7, zoom: 3.4}
  - {t: 1.0, lon: 20.0, lat: 8.0, zoom: 1.25}
```

## Built-in presets

- `roman-empire` — Mediterranean expansion from the Republic to 117 CE
- `age-of-discovery` — Vasco da Gama and Magellan–Elcano on a nautical chart
- `silk-road` — Eurasian overland and maritime routes on a dark documentary map

## HTML preview

`chronomap preview-html` writes a zero-dependency HTML file with embedded keyframe JPEGs, play/pause, a year scrubber, and chapter jump buttons.

## Development

```bash
ruff check
pytest
```

## Protecting sources and captions

Choose distinct, regular files for `--out` and `--export-srt`. The CLI checks
both against the scenario, configuration, geographic imports, source SRT
and audio paths. It rejects aliases such as hard links and paths through a
linked directory. Existing unrelated regular files can be updated. The
low-level `mux_audio` helper still supports replacing the video in place and
protects its audio input.

Allow room for a new output and caption file, plus a backup of the previous
SRT. The CLI finishes both writes before replacing either file. If the main
rename fails, it attempts to restore the previous captions. This cannot
guarantee a consistent pair after a crash or concurrent edits. Avoid moving
or editing the inputs and outputs during a run.

### Subtitle timing

For a clip with N frames, the first and last timeline years appear at frame
0 and frame N−1. Generated cues start on the first frame reaching their year
and stop by N divided by the frame rate. Time stamps use millisecond precision.
For example, a five-second clip at 10 fps shows a final-year event from
4.900 to 5.000 seconds. The end time is exclusive. Cues outside the timeline
are omitted. A single frame represents the opening year. A literal year
zero is displayed as `0`, distinct from `1 BCE` and `1 CE`.

Run the local regression checks with the development dependencies installed.
The video checks use FFmpeg and ffprobe when available.

```sh
python -m pytest -q tests/test_safe_timeline.py tests/test_output_commit.py
```

### Event cards and chapter markers

Events and era labels follow playback order. For a reverse timeline, specify
the year where each marker should appear as the year counter decreases.
An event starts on the first frame that reaches or passes its year. The
HUD and generated event captions use the same frames. An event outside
the clip is ignored even if its hold would extend into the clip.

- `hold_years` is a finite, non-negative distance along the timeline.
  The last year of the hold is included. A zero hold or a hold shorter
  than the frame spacing still shows the event on its first frame.
- A new card replaces the previous one permanently. If multiple events
  fall on one frame, the last one reached wins. For equal years the last
  entry in `events` wins. Era markers use the same tie rule.
- An opening event takes priority over the title card. Generated title,
  era and waypoint cues use only the time left outside event captions.
  An imported SRT keeps its own timing. On frames under 300 pixels high,
  an identical burned caption replaces the duplicate card to prevent overlap.

A short reverse timeline makes the frame boundary easy to check.

```yaml
title: Glow
timeline: {start_year: 2, end_year: 0}
output: {duration: 0.72, fps: 4, width: 320, height: 180}
events:
  - {year: 0, title: Final}
```

| Frame time | Display year | Event card | Generated caption |
| --- | --- | --- | --- |
| 0 ms | 2 CE | None | Glow |
| 250 ms | 1 CE | None | Glow |
| 500 ms | 0 | Final | Final |

The HTML preview samples actual movie frames. It keeps the endpoints and
uses nearby interior samples for event starts. Chapter buttons link only
to markers visible in those samples. Increase `--keyframes` if a short
event falls between samples. A one-frame clip shows just the opening year.

The event tests draw the HUD on a blank canvas. No map data or video
encoder is needed for these checks.

```sh
python -m pytest -q tests/test_event_timeline.py
```

## Preview timing

Dimensions, frame rate and duration passed to `render_scenario_mp4` apply only
to that render. The original scenario can be reused for the master export.
Specify positive values. When rendering fewer frames with `write_mp4`, the
default audio duration is the number of frames actually sent divided by the
frame rate. An explicit `duration` on that low-level function still controls muxing.
