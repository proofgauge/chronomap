"""Local studio server for interactive chronomap previews."""

from __future__ import annotations

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from chronomap.presets import list_presets, load_preset
from chronomap.projection import VALID_PROJECTIONS
from chronomap.render import render_frame
from chronomap.scenario import Scenario, format_year
from chronomap.themes import THEMES
from chronomap.video import render_scenario_mp4

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def _studio_html() -> str:
    return files("chronomap").joinpath("studio.html").read_text(encoding="utf-8")


def _even(value: int) -> int:
    value = max(2, int(value))
    return value if value % 2 == 0 else value + 1


def scenario_from_payload(payload: dict[str, Any]) -> Scenario:
    preset = str(payload.get("preset") or "roman-empire")
    scenario = load_preset(preset)
    theme = payload.get("theme")
    if theme:
        if theme not in THEMES:
            raise ValueError(f"unknown theme '{theme}'")
        scenario.theme = str(theme)
    projection = payload.get("projection")
    if projection:
        if projection not in VALID_PROJECTIONS:
            raise ValueError(f"unknown projection '{projection}'")
        scenario.projection = str(projection)
    if payload.get("dpi") is not None:
        scenario.dpi = int(payload["dpi"])
    if payload.get("grain") is not None:
        scenario.grain = float(payload["grain"])
    if payload.get("border_width") is not None:
        scenario.border_width = int(payload["border_width"])
    if payload.get("font_scale") is not None:
        scenario.font_scale = float(payload["font_scale"])
    if "metric_hud" in payload:
        scenario.metric_hud = bool(payload["metric_hud"])
    if payload.get("fps") is not None:
        scenario.fps = int(payload["fps"])
    if payload.get("duration") is not None:
        scenario.duration = float(payload["duration"])
    return scenario


def preview_size(payload: dict[str, Any], scenario: Scenario) -> tuple[int, int]:
    width = int(payload.get("width") or 960)
    height = int(payload.get("height") or 540)
    dpi = int(payload.get("dpi") or scenario.dpi or 96)
    if dpi != 96 and not payload.get("width") and not payload.get("height"):
        scale = dpi / 96.0
        width = int(round(width * scale))
        height = int(round(height * scale))
    width = min(_even(width), 1280)
    height = min(_even(height), 720)
    return width, height


def render_preview_png(payload: dict[str, Any]) -> bytes:
    scenario = scenario_from_payload(payload)
    width, height = preview_size(payload, scenario)
    year = payload.get("year")
    image = render_frame(
        scenario,
        year=None if year is None else float(year),
        width=width,
        height=height,
        supersample=1,
        metric_hud=scenario.metric_hud,
        font_scale=scenario.font_scale,
        grain=scenario.grain,
        border_width=scenario.border_width,
    )
    buffer = BytesIO()
    image.save(buffer, format="PNG", dpi=(scenario.dpi, scenario.dpi))
    return buffer.getvalue()


def render_full(payload: dict[str, Any]) -> dict[str, Any]:
    scenario = scenario_from_payload(payload)
    width = _even(int(payload.get("width") or scenario.width))
    height = _even(int(payload.get("height") or scenario.height))
    out = Path(payload.get("out") or "chronomap-studio.mp4")
    render_scenario_mp4(
        scenario,
        out,
        width=width,
        height=height,
        fps=scenario.fps,
        duration=scenario.duration,
        supersample=1,
        metric_hud=scenario.metric_hud,
        font_scale=scenario.font_scale,
        grain=scenario.grain,
        border_width=scenario.border_width,
    )
    return {"ok": True, "path": str(out.resolve()), "width": width, "height": height}


def preset_catalog() -> list[dict[str, Any]]:
    catalog = []
    for preset_id in list_presets():
        scenario = load_preset(preset_id)
        catalog.append(
            {
                "id": preset_id,
                "title": scenario.title,
                "subtitle": scenario.subtitle,
                "theme": scenario.theme,
                "projection": scenario.projection,
                "start_year": scenario.start_year,
                "end_year": scenario.end_year,
                "start_label": format_year(scenario.start_year),
                "end_label": format_year(scenario.end_year),
                "fps": scenario.fps,
                "duration": scenario.duration,
            }
        )
    return catalog


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "chronomap-studio/2.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except BrokenPipeError:
            return

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            self._send(200, _studio_html().encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/favicon.ico":
            self._send(204, b"", "image/x-icon")
            return
        if path == "/api/presets":
            body = json.dumps({"presets": preset_catalog()}).encode("utf-8")
            self._send(200, body, "application/json")
            return
        self._send(404, b'{"error":"not found"}', "application/json")

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
            if path == "/api/preview":
                png = render_preview_png(payload)
                self._send(200, png, "image/png")
                return
            if path == "/api/render":
                result = render_full(payload)
                self._send(200, json.dumps(result).encode("utf-8"), "application/json")
                return
            self._send(404, b'{"error":"not found"}', "application/json")
        except Exception as exc:  # noqa: BLE001 - API boundary
            body = json.dumps({"error": str(exc)}).encode("utf-8")
            self._send(400, body, "application/json")


def create_studio_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), StudioHandler)


def serve_studio(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    *,
    open_browser: bool = True,
) -> None:
    server = create_studio_server(host, port)
    bound_host, bound_port = server.server_address[:2]
    url = f"http://{bound_host}:{bound_port}/"
    print(f"chronomap studio at {url}")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down studio")
    finally:
        server.server_close()
