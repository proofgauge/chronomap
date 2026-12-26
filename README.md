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

## Replacing an existing export

For map videos with looped audio, choose a regular file in a writable directory with enough room for a new copy. The exporter prepares the replacement beside the destination. It only replaces the previous file after a successful write and a nonempty result. Symlinks and directory destinations are rejected for these file outputs. A nonempty file can still contain invalid media.

Use the number of frames sent to FFmpeg for an implicit frame-list duration. The encoder now drains diagnostics to a file and closes on renderer errors. Audio muxing uses separate scratch space even when replacing a video in place.

Covered entry points include `write_mp4`, `mux_audio`. Run `python -m pytest -q tests/test_output_commit.py` to exercise interrupted and successful writes.

## Preview timing

Dimensions, frame rate and duration passed to `render_scenario_mp4` apply only
to that render. The original scenario can be reused for the master export.
Specify positive values. When rendering fewer frames with `write_mp4`, the
default audio duration is the number of frames actually sent divided by the
frame rate. An explicit `duration` on that low-level function still controls muxing.
