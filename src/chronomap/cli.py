"""Command-line interface for chronomap."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from chronomap.presets import list_presets, load_preset
from chronomap.render import render_frame
from chronomap.scenario import Scenario, load_scenario
from chronomap.video import render_scenario_mp4


def _load(args: argparse.Namespace) -> Scenario:
    if getattr(args, "preset", None):
        scenario = load_preset(args.preset)
    elif getattr(args, "scenario", None):
        scenario = load_scenario(args.scenario)
    else:
        raise SystemExit("provide a scenario YAML path or --preset")
    if getattr(args, "theme", None):
        scenario.theme = args.theme
    if getattr(args, "shorts", False):
        scenario.width, scenario.height = 1080, 1920
    if getattr(args, "width", None):
        scenario.width = args.width
    if getattr(args, "height", None):
        scenario.height = args.height
    if getattr(args, "fps", None):
        scenario.fps = args.fps
    if getattr(args, "duration", None):
        scenario.duration = args.duration
    if scenario.width % 2 or scenario.height % 2:
        raise SystemExit("width and height must be even")
    return scenario


def cmd_presets(_: argparse.Namespace) -> int:
    for preset_id in list_presets():
        scenario = load_preset(preset_id)
        print(f"{preset_id:20}  {scenario.theme:16}  {scenario.title}")
    return 0


def cmd_frame(args: argparse.Namespace) -> int:
    scenario = _load(args)
    image = render_frame(
        scenario,
        year=args.year,
        width=scenario.width,
        height=scenario.height,
        supersample=args.supersample,
        show_hud=not args.no_hud,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out, format="PNG")
    print(f"wrote {out}")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    scenario = _load(args)
    out = Path(args.out)
    render_scenario_mp4(
        scenario,
        out,
        width=scenario.width,
        height=scenario.height,
        fps=scenario.fps,
        duration=scenario.duration,
        supersample=args.supersample,
    )
    print(f"wrote {out}")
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
        p.add_argument("--width", type=int)
        p.add_argument("--height", type=int)
        p.add_argument("--shorts", action="store_true", help="1080x1920 vertical output")
        p.add_argument("--supersample", type=int, default=1)

    frame = sub.add_parser("frame", help="render a high-resolution poster PNG")
    add_common(frame)
    frame.add_argument("--year", type=float, help="historical year to render")
    frame.add_argument("--out", required=True, help="output PNG path")
    frame.add_argument("--no-hud", action="store_true")
    frame.set_defaults(func=cmd_frame, supersample=2)

    render = sub.add_parser("render", help="render an H.264 MP4 timelapse")
    add_common(render)
    render.add_argument("--out", required=True, help="output MP4 path")
    render.add_argument("--fps", type=int)
    render.add_argument("--duration", type=float)
    render.set_defaults(func=cmd_render)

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
