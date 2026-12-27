"""Documentary HUD: title card, year counter, legend, events, scrubber."""

from __future__ import annotations

from PIL import Image, ImageDraw

from chronomap.easing import clamp01, ease_out_cubic
from chronomap.fonts import load_font
from chronomap.scenario import (
    EventCard,
    Scenario,
    era_at_year,
    event_windows,
    format_year,
    frame_position,
    in_timeline,
)
from chronomap.themes import Theme


def _text_size(draw: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def draw_title_card(image: Image.Image, scenario: Scenario, theme: Theme, t_norm: float) -> None:
    if t_norm > 0.16:
        return
    fade = 1.0 if t_norm < 0.10 else 1.0 - (t_norm - 0.10) / 0.06
    fade = clamp01(fade)
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = image.size
    veil = (*theme.hud_bg[:3], int(128 * fade))
    draw.rectangle((0, 0, width, height), fill=veil)
    title_font = load_font("display", max(36, width // 22))
    sub_font = load_font("serif-italic", max(18, width // 55))
    tw, th = _text_size(draw, scenario.title, title_font)
    draw.text(
        ((width - tw) / 2, height * 0.42 - th / 2),
        scenario.title,
        font=title_font,
        fill=(*theme.hud_fg, int(255 * fade)),
    )
    if scenario.subtitle:
        sw, _ = _text_size(draw, scenario.subtitle, sub_font)
        draw.text(
            ((width - sw) / 2, height * 0.42 + th * 0.7),
            scenario.subtitle,
            font=sub_font,
            fill=(*theme.hud_muted, int(255 * fade)),
        )
    image.alpha_composite(overlay)


def draw_timeline_hud(
    image: Image.Image,
    scenario: Scenario,
    theme: Theme,
    year: float,
    t_norm: float,
) -> None:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = image.size
    bar_h = max(78, height // 12)
    top = height - bar_h
    draw.rectangle((0, top, width, height), fill=theme.hud_bg)
    draw.line((0, top, width, top), fill=(*theme.accent, 180), width=2)

    year_font = load_font("serif-bold", max(28, width // 38))
    era_font = load_font("serif-italic", max(16, width // 70))
    small = load_font("sans", max(12, width // 110))
    year_label = format_year(year)
    draw.text((28, top + 12), year_label, font=year_font, fill=theme.hud_fg)
    era = era_at_year(scenario, year)
    era_w = 0
    year_w, _ = _text_size(draw, year_label, year_font)
    if era:
        draw.text((28, top + 12 + year_font.size + 4), era, font=era_font, fill=theme.hud_muted)
        era_w, _ = _text_size(draw, era, era_font)

    margin = max(220, 56 + max(year_w, era_w))
    track_y = top + bar_h // 2 + 8
    x0, x1 = margin, width - 36
    draw.line((x0, track_y, x1, track_y), fill=(*theme.hud_muted, 160), width=3)
    prog = x0 + (x1 - x0) * clamp01(t_norm)
    draw.line((x0, track_y, prog, track_y), fill=(*theme.accent, 230), width=3)
    draw.ellipse((prog - 7, track_y - 7, prog + 7, track_y + 7), fill=theme.accent)

    start_label = format_year(scenario.start_year)
    end_label = format_year(scenario.end_year)
    draw.text((x0, track_y + 12), start_label, font=small, fill=theme.hud_muted)
    ew, _ = _text_size(draw, end_label, small)
    draw.text((x1 - ew, track_y + 12), end_label, font=small, fill=theme.hud_muted)

    if scenario.chapter and active_event(scenario, year) is None:
        chap_font = load_font("sans", max(13, width // 100))
        draw.text((width - 36, 22), scenario.chapter, font=chap_font, fill=theme.ink, anchor="ra")

    image.alpha_composite(overlay)


def draw_legend(image: Image.Image, scenario: Scenario, theme: Theme) -> None:
    if not scenario.legend:
        return
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    font = load_font("sans", max(13, image.size[0] // 110))
    x, y = 28, 28
    pad = 10
    line_h = font.size + 8
    box_h = pad * 2 + line_h * len(scenario.legend)
    box_w = 210
    draw.rounded_rectangle((x, y, x + box_w, y + box_h), radius=6, fill=theme.hud_bg)
    for i, item in enumerate(scenario.legend):
        yy = y + pad + i * line_h
        draw.rectangle((x + 12, yy + 3, x + 28, yy + 17), fill=(*item.color, 230))
        draw.text((x + 36, yy), item.label, font=font, fill=theme.hud_fg)
    image.alpha_composite(overlay)


def active_event(scenario: Scenario, year: float) -> EventCard | None:
    """Select the card for a sampled frame, or a requested year between samples."""
    if not in_timeline(scenario, year):
        return None
    position = frame_position(scenario, year)
    for window in reversed(event_windows(scenario)):
        if position.is_integer():
            if window.first <= position < window.stop:
                return window.event
        else:
            # An explicit still can land between movie frames. Respect the exact year.
            event = window.event
            if frame_position(scenario, event.year) <= position:
                return event if abs(year - event.year) <= event.hold_years else None
    return None


def draw_event_card(image: Image.Image, scenario: Scenario, theme: Theme, year: float) -> None:
    event = active_event(scenario, year)
    if event is None:
        return
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = image.size
    card_w = min(460, int(width * 0.38))
    compact = height < 300
    card_h = (58 if event.text else 32) if compact else 118
    x = width - card_w - 28
    y = 8 if compact else 28
    draw.rounded_rectangle((x, y, x + card_w, y + card_h), radius=8, fill=theme.hud_bg)
    draw.rectangle((x, y, x + 6, y + card_h), fill=(*theme.accent, 240))
    title_font = load_font("serif-bold", max(18, width // 70))
    body_font = load_font("serif", max(14, width // 90))
    draw.text((x + 20, y + (4 if compact else 14)), event.title, font=title_font, fill=theme.hud_fg)
    if event.text:
        draw.text(
            (x + 20, y + (29 if compact else 48)), event.text, font=body_font, fill=theme.hud_muted
        )
    image.alpha_composite(overlay)


class LabelPlacer:
    """Greedy callout placement that keeps documentary labels from colliding."""

    def __init__(self, image: Image.Image, theme: Theme) -> None:
        self.image = image
        self.theme = theme
        self.font = load_font("serif", max(14, image.size[0] // 95))
        self.occupied: list[tuple[float, float, float, float]] = []
        self.items: list[tuple[str, tuple[float, float], tuple[float, float]]] = []

    def reserve_hud(self, metric_hud: bool = False) -> None:
        width, height = self.image.size
        bar_h = max(78, height // 12)
        self.occupied.append((0, height - bar_h, width, height))
        self.occupied.append((0, 0, 240, 120))
        self.occupied.append((width - 500, 0, width, 160))
        if metric_hud:
            box_w = min(280, int(width * 0.28))
            box_h = 118
            x0 = width - box_w - 24
            y0 = height - bar_h - box_h - 16
            self.occupied.append((x0, y0, x0 + box_w, y0 + box_h))
        # Burned-in captions occupy the lower centre band.
        self.occupied.append((width * 0.12, height - bar_h - 90, width * 0.88, height - bar_h))

    def _box(self, text: str, tx: float, ty: float) -> tuple[float, float, float, float]:
        dummy = ImageDraw.Draw(self.image)
        tw, th = _text_size(dummy, text, self.font)
        pad = 6
        return tx - pad, ty - pad, tx + tw + pad, ty + th + pad

    def _overlaps(self, box: tuple[float, float, float, float]) -> bool:
        ax0, ay0, ax1, ay1 = box
        width, height = self.image.size
        if ax0 < 8 or ay0 < 8 or ax1 > width - 8 or ay1 > height - 8:
            return True
        for bx0, by0, bx1, by1 in self.occupied:
            if ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0:
                return True
        return False

    def add(
        self,
        text: str,
        anchor: tuple[float, float],
        offsets: tuple[tuple[float, float], ...] = (
            (36, -28),
            (-36, -28),
            (36, 18),
            (-120, 18),
            (20, -48),
            (-80, -48),
        ),
    ) -> bool:
        ax, ay = anchor
        for ox, oy in offsets:
            tx, ty = ax + ox, ay + oy
            box = self._box(text, tx, ty)
            if self._overlaps(box):
                continue
            self.occupied.append(box)
            self.items.append((text, anchor, (tx, ty)))
            return True
        return False

    def paint(self) -> None:
        overlay = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")
        for text, (ax, ay), (tx, ty) in self.items:
            draw.line((ax, ay, tx, ty + 8), fill=(*self.theme.ink, 200), width=1)
            tw, th = _text_size(draw, text, self.font)
            pad = 6
            draw.rounded_rectangle(
                (tx - pad, ty - pad, tx + tw + pad, ty + th + pad),
                radius=4,
                fill=self.theme.hud_bg,
            )
            draw.text((tx, ty), text, font=self.font, fill=self.theme.hud_fg)
        self.image.alpha_composite(overlay)


def draw_callout(
    image: Image.Image,
    text: str,
    anchor: tuple[float, float],
    theme: Theme,
    offset: tuple[float, float] = (36, -28),
) -> None:
    placer = LabelPlacer(image, theme)
    placer.add(text, anchor, offsets=(offset,))
    placer.paint()


def fade_in(t_norm: float, start: float = 0.12, length: float = 0.08) -> float:
    if t_norm <= start:
        return 0.0
    return ease_out_cubic((t_norm - start) / length)


def draw_metric_hud(
    image: Image.Image,
    theme: Theme,
    series,
    t_norm: float,
    font_scale: float = 1.0,
) -> None:
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    width, height = image.size
    box_w = min(280, int(width * 0.28))
    box_h = 118
    x0 = width - box_w - 24
    y0 = height - max(78, height // 12) - box_h - 16
    draw.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=8, fill=theme.hud_bg)
    title_font = load_font("sans", max(12, int(13 * font_scale)))
    value_font = load_font("serif-bold", max(16, int(18 * font_scale)))
    value = series.value_at(t_norm)
    draw.text((x0 + 12, y0 + 8), series.label, font=title_font, fill=theme.hud_muted)
    draw.text(
        (x0 + 12, y0 + 26),
        f"{value:,.0f} {series.unit}",
        font=value_font,
        fill=theme.hud_fg,
    )
    plot = (x0 + 12, y0 + 56, x0 + box_w - 12, y0 + box_h - 12)
    draw.rectangle(plot, outline=(*theme.hud_muted, 120))
    values = [sample.value for sample in series.samples]
    peak = max(values) if values else 1.0
    peak = peak if peak > 0 else 1.0
    px0, py0, px1, py1 = plot
    pw, ph = px1 - px0, py1 - py0
    points = []
    visible = [sample for sample in series.samples if sample.t_norm <= t_norm + 1e-9]
    if not visible:
        visible = series.samples[:1]
    for sample in visible:
        x = px0 + pw * sample.t_norm
        y = py1 - ph * (sample.value / peak)
        points.append((x, y))
    if len(points) >= 2:
        draw.line(points, fill=(*theme.accent, 230), width=2)
    # Live bars under the sparkline for the latest samples.
    bar_n = min(12, len(visible))
    if bar_n:
        slot = pw / bar_n
        for i, sample in enumerate(visible[-bar_n:]):
            bh = ph * 0.45 * (sample.value / peak)
            bx = px0 + i * slot + 1
            draw.rectangle((bx, py1 - bh, bx + slot - 2, py1), fill=(*theme.accent, 90))
    image.alpha_composite(overlay)
