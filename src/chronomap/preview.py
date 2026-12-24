"""Self-contained HTML timeline scrubber with embedded keyframe previews."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path

from chronomap.render import FrameRenderer, RenderOptions
from chronomap.scenario import Scenario, format_year, year_at_time


def _jpeg_data_uri(image) -> str:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=82, optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def build_preview_html(
    scenario: Scenario,
    *,
    width: int = 960,
    height: int = 540,
    keyframes: int = 12,
    supersample: int = 1,
) -> str:
    keyframes = max(2, int(keyframes))
    renderer = FrameRenderer(
        scenario,
        RenderOptions(
            width=width,
            height=height,
            supersample=supersample,
            show_hud=True,
            show_title_card=False,
            metric_hud=scenario.metric_hud,
            font_scale=scenario.font_scale,
            grain=scenario.grain,
            border_width=scenario.border_width,
        ),
    )
    frames = []
    for i in range(keyframes):
        t_norm = i / (keyframes - 1)
        year = year_at_time(scenario, t_norm)
        image = renderer.render_time(t_norm)
        frames.append(
            {
                "t": t_norm,
                "year": year,
                "label": format_year(year),
                "src": _jpeg_data_uri(image),
            }
        )
    chapters = []
    for event in scenario.events:
        span = scenario.end_year - scenario.start_year
        t_norm = 0.0 if span == 0 else (event.year - scenario.start_year) / span
        chapters.append({"title": event.title, "t": min(1.0, max(0.0, t_norm)), "year": event.year})
    for era in scenario.eras:
        span = scenario.end_year - scenario.start_year
        t_norm = 0.0 if span == 0 else (era.year - scenario.start_year) / span
        chapters.append({"title": era.label, "t": min(1.0, max(0.0, t_norm)), "year": era.year})
    payload = {
        "title": scenario.title,
        "subtitle": scenario.subtitle,
        "start": format_year(scenario.start_year),
        "end": format_year(scenario.end_year),
        "frames": frames,
        "chapters": chapters,
    }
    data = json.dumps(payload)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{scenario.title} · chronomap preview</title>
  <style>
    :root {{ color-scheme: dark; }}
    body {{
      margin: 0; font-family: "Noto Serif", Georgia, serif;
      background: #120e0b; color: #efe4cc;
    }}
    header {{ padding: 18px 24px 8px; }}
    h1 {{ margin: 0; font-size: 28px; }}
    p {{ margin: 6px 0 0; color: #c4b08a; }}
    main {{ padding: 12px 24px 28px; }}
    img#stage {{
      width: min(100%, 1100px); display: block; border: 1px solid #3a2c20;
      background: #000;
    }}
    .controls {{ display: flex; gap: 10px; align-items: center; margin: 14px 0; flex-wrap: wrap; }}
    button {{
      background: #2a2118; color: #efe4cc; border: 1px solid #6a5438;
      padding: 8px 14px; cursor: pointer; font: inherit;
    }}
    input[type=range] {{ width: min(640px, 100%); }}
    .chapters {{ display: flex; gap: 8px; flex-wrap: wrap; }}
    #year {{ min-width: 7em; font-variant-numeric: tabular-nums; }}
  </style>
</head>
<body>
  <header>
    <h1 id="title"></h1>
    <p id="subtitle"></p>
  </header>
  <main>
    <img id="stage" alt="chronomap keyframe preview"/>
    <div class="controls">
      <button id="play" type="button">Play</button>
      <span id="year"></span>
      <input id="scrub" type="range" min="0" max="1000" value="0"/>
      <span id="range"></span>
    </div>
    <div class="chapters" id="chapters"></div>
  </main>
  <script>
    const DATA = {data};
    const stage = document.getElementById("stage");
    const scrub = document.getElementById("scrub");
    const yearEl = document.getElementById("year");
    const playBtn = document.getElementById("play");
    document.getElementById("title").textContent = DATA.title;
    document.getElementById("subtitle").textContent = DATA.subtitle || "";
    document.getElementById("range").textContent = DATA.start + " – " + DATA.end;
    let playing = false;
    let timer = null;
    function frameAt(t) {{
      const frames = DATA.frames;
      let best = frames[0];
      for (const frame of frames) {{
        if (Math.abs(frame.t - t) < Math.abs(best.t - t)) best = frame;
      }}
      return best;
    }}
    function show(t) {{
      const frame = frameAt(t);
      stage.src = frame.src;
      yearEl.textContent = frame.label;
      scrub.value = String(Math.round(t * 1000));
    }}
    function setPlaying(next) {{
      playing = next;
      playBtn.textContent = playing ? "Pause" : "Play";
      if (timer) {{ clearInterval(timer); timer = null; }}
      if (!playing) return;
      timer = setInterval(() => {{
        let t = Number(scrub.value) / 1000 + 0.02;
        if (t >= 1) {{ t = 1; setPlaying(false); }}
        show(t);
      }}, 80);
    }}
    playBtn.addEventListener("click", () => setPlaying(!playing));
    scrub.addEventListener("input", () => {{
      setPlaying(false);
      show(Number(scrub.value) / 1000);
    }});
    const chapters = document.getElementById("chapters");
    for (const chapter of DATA.chapters) {{
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = chapter.title;
      button.addEventListener("click", () => {{
        setPlaying(false);
        show(chapter.t);
      }});
      chapters.appendChild(button);
    }}
    show(0);
  </script>
</body>
</html>
"""


def write_preview_html(
    scenario: Scenario,
    output: str | Path,
    *,
    width: int = 960,
    height: int = 540,
    keyframes: int = 12,
    supersample: int = 1,
) -> Path:
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    html = build_preview_html(
        scenario,
        width=width,
        height=height,
        keyframes=keyframes,
        supersample=supersample,
    )
    out.write_text(html, encoding="utf-8")
    return out
