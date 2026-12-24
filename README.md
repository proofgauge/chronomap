# chronomap

Museum-grade, CPU-only Python engine for historical map, territory-expansion, and maritime-voyage timelapse videos.

Runtime rendering is fully offline. Coastlines are bundled from Natural Earth 1:50m (public domain). Frames are piped to `ffmpeg` for H.264 MP4.

## Install

```bash
pip install -e ".[dev]"
```

`ffmpeg` must be on `PATH` for MP4 output.

## CLI

```bash
chronomap presets
chronomap render --preset roman-empire --out roman-empire.mp4
chronomap render scenario.yaml --out video.mp4
chronomap frame --preset roman-empire --year 117 --out poster.png
chronomap render --preset silk-road --shorts --out silk-road-vertical.mp4
```

Supported themes: `parchment`, `nautical`, `satellite-dark`.

Output aspects: 16:9 (`1920x1080`) and 9:16 YouTube Shorts (`1080x1920`).

## Scenario YAML

A scenario describes the timeline, camera keyframes, territories, routes, places, events, and legend. Camera motion uses `ease_in_out_cubic`. Territory fill can be `radial`, `political`, or `morph`. Routes follow great circles or Catmull-Rom splines.

## Built-in presets

- `roman-empire` — Mediterranean expansion from the Republic to 117 CE
- `age-of-discovery` — Vasco da Gama and Magellan–Elcano on a nautical chart
- `silk-road` — Eurasian overland and maritime routes on a dark documentary map

## Development

```bash
ruff check
pytest
```
