"""Command-line interface for chronomap."""

from __future__ import annotations

import argparse
import math
import sys
from contextlib import contextmanager
from pathlib import Path

from chronomap._output import staged_files
from chronomap.config import load_config
from chronomap.importers import load_geo_file, merge_imported
from chronomap.presets import list_presets, load_preset
from chronomap.preview import write_preview_html
from chronomap.projection import VALID_PROJECTIONS
from chronomap.render import render_frame
from chronomap.scenario import Scenario, load_scenario, parse_scenario
from chronomap.studio import DEFAULT_HOST, DEFAULT_PORT, serve_studio
from chronomap.subtitles import generate_scenario_srt, load_srt, write_srt
from chronomap.video import render_scenario_mp4


def _even(value: int) -> int:
    return value if value % 2 == 0 else value + 1


def _apply_config(args: argparse.Namespace) -> None:
    config_path = getattr(args, "config", None)
    if not config_path:
        return
    data = load_config(config_path)
    for key, value in data.items():
        attr = key.replace("-", "_")
        if not hasattr(args, attr):
            continue
        current = getattr(args, attr)
        if isinstance(current, bool):
            if value and not current:
                setattr(args, attr, True)
        elif current is None:
            setattr(args, attr, value)


def _default_scenario_from_imports(args: argparse.Namespace) -> Scenario:
    return parse_scenario(
        {
            "id": "imported",
            "title": "Imported geography",
            "theme": getattr(args, "theme", None) or "nautical",
            "region": "world",
            "projection": getattr(args, "projection", None) or "equirectangular",
            "timeline": {"start_year": 0, "end_year": 1},
            "output": {"width": 1280, "height": 720, "fps": 12, "duration": 4},
        }
    )


def _load(args: argparse.Namespace) -> Scenario:
    _apply_config(args)
    if getattr(args, "preset", None):
        scenario = load_preset(args.preset)
    elif getattr(args, "scenario", None):
        scenario = load_scenario(args.scenario)
    elif any(getattr(args, key, None) for key in ("geojson", "gpx", "kml")):
        scenario = _default_scenario_from_imports(args)
    else:
        raise SystemExit("provide a scenario YAML path, --preset, or a geographic import")

    if getattr(args, "theme", None):
        scenario.theme = args.theme
    if getattr(args, "projection", None):
        if args.projection not in VALID_PROJECTIONS:
            raise SystemExit(f"unknown projection '{args.projection}'")
        scenario.projection = args.projection
    if getattr(args, "shorts", False):
        scenario.width, scenario.height = 1080, 1920
    if getattr(args, "width", None):
        scenario.width = args.width
    if getattr(args, "height", None):
        scenario.height = args.height
    if getattr(args, "fps", None) is not None:
        scenario.fps = int(args.fps)
    if getattr(args, "duration", None) is not None:
        scenario.duration = float(args.duration)
    if getattr(args, "speed", None) is not None:
        scenario.speed = float(args.speed)
    if not math.isfinite(scenario.speed) or scenario.speed <= 0:
        raise ValueError("speed must be positive and finite")
    if not math.isfinite(scenario.duration) or scenario.duration <= 0:
        raise ValueError("duration must be positive and finite")
    if scenario.fps <= 0:
        raise ValueError("fps must be positive")
    if scenario.speed != 1.0:
        scenario.duration = max(0.1, scenario.duration / float(scenario.speed))
    if getattr(args, "dpi", None):
        scenario.dpi = int(args.dpi)
        if not getattr(args, "width", None) and not getattr(args, "height", None):
            scale = scenario.dpi / 96.0
            scenario.width = _even(int(round(scenario.width * scale)))
            scenario.height = _even(int(round(scenario.height * scale)))
    if getattr(args, "grain", None) is not None:
        scenario.grain = float(args.grain)
    if getattr(args, "border_width", None) is not None:
        scenario.border_width = int(args.border_width)
    if getattr(args, "font_scale", None) is not None:
        scenario.font_scale = float(args.font_scale)
    if getattr(args, "metric_hud", False):
        scenario.metric_hud = True
    # Keep source paths even if the CLI overrides a scenario option.
    scenario.extra_inputs.extend(
        Path(path).absolute()
        for path in (args.config, args.scenario, scenario.audio, scenario.subtitles)
        if path
    )
    if getattr(args, "audio", None):
        scenario.audio = args.audio
    if getattr(args, "subtitles", None):
        scenario.subtitles = args.subtitles

    for key in ("geojson", "gpx", "kml"):
        paths = getattr(args, key, None) or []
        if isinstance(paths, str):
            paths = [paths]
        for path in paths:
            imported = load_geo_file(
                path, start_year=scenario.start_year, end_year=scenario.end_year
            )
            merge_imported(scenario, imported)
            scenario.extra_inputs.append(Path(path).absolute())

    if scenario.width % 2 or scenario.height % 2:
        raise SystemExit("width and height must be even")
    return scenario


@contextmanager
def _export(args: argparse.Namespace, scenario: Scenario):
    target = Path(args.out)
    subtitle = Path(args.export_srt) if args.export_srt else None
    with staged_files(target, subtitle, inputs=scenario.input_paths) as (output, captions):
        yield output
        if captions is not None:
            write_srt(captions, generate_scenario_srt(scenario))
    if subtitle is not None:
        print(f"wrote {subtitle}")
    print(f"wrote {target}")


def cmd_presets(_: argparse.Namespace) -> int:
    for preset_id in list_presets():
        scenario = load_preset(preset_id)
        print(f"{preset_id:20}  {scenario.theme:16}  {scenario.title}")
    return 0


def cmd_frame(args: argparse.Namespace) -> int:
    scenario = _load(args)
    with _export(args, scenario) as out:
        subtitles = load_srt(scenario.subtitles) if scenario.subtitles else None
        image = render_frame(
            scenario,
            year=args.year,
            width=scenario.width,
            height=scenario.height,
            supersample=args.supersample,
            show_hud=not args.no_hud,
            metric_hud=scenario.metric_hud,
            font_scale=scenario.font_scale,
            grain=scenario.grain,
            border_width=scenario.border_width,
            subtitles=subtitles,
        )
        image.save(out, format="PNG", dpi=(scenario.dpi, scenario.dpi))
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    scenario = _load(args)
    with _export(args, scenario) as out:
        subtitles = load_srt(scenario.subtitles) if scenario.subtitles else None
        render_scenario_mp4(
            scenario,
            out,
            width=scenario.width,
            height=scenario.height,
            fps=scenario.fps,
            duration=scenario.duration,
            supersample=args.supersample,
            audio=scenario.audio,
            subtitles=subtitles,
            metric_hud=scenario.metric_hud,
            font_scale=scenario.font_scale,
            grain=scenario.grain,
            border_width=scenario.border_width,
        )
    return 0


def cmd_studio(args: argparse.Namespace) -> int:
    serve_studio(host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


def cmd_preview_html(args: argparse.Namespace) -> int:
    scenario = _load(args)
    with _export(args, scenario) as out:
        width = scenario.width if args.width or args.dpi else min(scenario.width, 960)
        height = scenario.height if args.height or args.dpi else min(scenario.height, 540)
        if width % 2:
            width += 1
        if height % 2:
            height += 1
        write_preview_html(
            scenario,
            out,
            width=width,
            height=height,
            keyframes=args.keyframes,
            supersample=args.supersample,
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chronomap",
        description="Museum-grade historical map, territory, and voyage timelapse engine.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    presets = sub.add_parser("presets", help="list built-in historical presets")
    presets.set_defaults(func=cmd_presets)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("scenario", nargs="?", help="YAML scenario path")
        p.add_argument("--preset", choices=list_presets(), help="built-in preset id")
        p.add_argument("--theme", choices=["parchment", "nautical", "satellite-dark"])
        p.add_argument("--projection", choices=list(VALID_PROJECTIONS))
        p.add_argument("--width", type=int)
        p.add_argument("--height", type=int)
        p.add_argument("--shorts", action="store_true", help="1080x1920 vertical output")
        p.add_argument("--supersample", type=int, default=1)
        p.add_argument("--dpi", type=int, help="raster density; values above 96 scale output")
        p.add_argument("--grain", type=float, help="paper/relief grain intensity")
        p.add_argument("--border-width", type=int, dest="border_width")
        p.add_argument("--font-scale", type=float, dest="font_scale")
        p.add_argument("--metric-hud", action="store_true", dest="metric_hud")
        p.add_argument("--config", help="JSON or YAML parameter overlay")
        p.add_argument("--geojson", action="append", help="GeoJSON file to import")
        p.add_argument("--gpx", action="append", help="GPX track file to import")
        p.add_argument("--kml", action="append", help="KML file to import")
        p.add_argument("--export-srt", dest="export_srt", help="write generated SRT chapters")
        p.add_argument("--subtitles", help="SRT file to burn into frames")
        p.add_argument("--audio", help="narration or BGM file to mux into MP4")
        p.add_argument("--fps", type=int)
        p.add_argument("--duration", type=float)
        p.add_argument("--speed", type=float, help="playback speed multiplier")

    frame = sub.add_parser("frame", help="render a high-resolution poster PNG")
    add_common(frame)
    frame.add_argument("--year", type=float, help="historical year to render")
    frame.add_argument("--out", required=True, help="output PNG path")
    frame.add_argument("--no-hud", action="store_true")
    frame.set_defaults(func=cmd_frame, supersample=2)

    render = sub.add_parser("render", help="render an H.264 MP4 timelapse")
    add_common(render)
    render.add_argument("--out", required=True, help="output MP4 path")
    render.set_defaults(func=cmd_render)

    preview = sub.add_parser("preview-html", help="export a self-contained HTML timeline scrubber")
    add_common(preview)
    preview.add_argument("--out", required=True, help="output HTML path")
    preview.add_argument("--keyframes", type=int, default=12)
    preview.set_defaults(func=cmd_preview_html)

    studio = sub.add_parser("studio", help="launch the local interactive studio UI")
    studio.add_argument("--host", default=DEFAULT_HOST)
    studio.add_argument("--port", type=int, default=DEFAULT_PORT)
    studio.add_argument("--no-open", action="store_true", help="do not open a browser")
    studio.set_defaults(func=cmd_studio)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:  # noqa: BLE001 - CLI boundary
        print(f"chronomap: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
