#!/usr/bin/env python3
"""Deterministic editorial SVG chart renderer for AI商业周刊.

Reproduces the house chart style (palette, typography, gridlines, zero axes,
legends, callout notes, wrapped source footnotes, viewBox) across all chart
spec types used in the publication:

  - hbar           : horizontal bar chart (positive, negative, or mixed)
  - column         : vertical single-series or grouped multi-series column chart
  - line           : single- or multi-series line chart with end labels & callout notes
  - dumbbell       : before/after or range comparison horizontal dumbbell chart
  - stacked_hbar   : 100% or absolute stacked horizontal bar chart
  - stacked_column : stacked vertical column chart
  - bignum         : big-number KPI infographic cards

Public API:
  render(spec: dict) -> str
  store_blob(data_bytes: bytes, ext: str, repo_root=None) -> tuple[str, str]

CLI:
  python3 scripts/gen/render/svgchart.py render <in.json> <out.svg>
  python3 scripts/gen/render/svgchart.py check-all [--out /tmp/svgcheck] [--compare-all | --compare N]
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import sys
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Design tokens (matching assets/blob/*.svg)
# ---------------------------------------------------------------------------

FONT_SANS = (
    "'Noto Sans SC','Noto Sans CJK SC','PingFang SC',"
    "'Hiragino Sans GB','Microsoft YaHei',sans-serif"
)
FONT_SERIF = "'Noto Serif SC','Noto Serif CJK SC','Songti SC',serif"

PALETTE = {
    "bg": "#f6f8f6",
    "accent": "#0d6a54",
    "alert": "#b0381f",
    "ink": "#36434c",
    "text": "#121b22",
    "sub": "#36434c",
    "muted_text": "#64717a",
    "muted": "#9aa6ad",
    "light": "#8fb8a8",
    "grid": "#d2d9d3",
    "callout": "#ffe24d",
}

DEFAULT_SERIES_COLORS = ["accent", "alert", "ink", "muted", "light"]

PAD_X = 32.0
TOP_BAR_W = 72.0
TOP_BAR_H = 9.0
NOTE_FS = 17
NOTE_LINE_H = 26.0


def resolve_color(name: str | None, default: str = "accent") -> str:
    if not name:
        return PALETTE[default]
    if name.startswith("#"):
        return name
    return PALETTE.get(name, PALETTE[default])


# ---------------------------------------------------------------------------
# Text measurement & wrapping helpers
# ---------------------------------------------------------------------------

def _char_width_factor(ch: str) -> float:
    o = ord(ch)
    if ch in " \t":
        return 0.30
    if ch in ".,:;!|'\"`ilI1·":
        return 0.32
    if ch in "()-[]/\\+-–—−%":
        return 0.44
    if o < 128:
        if ch.isupper():
            return 0.64
        return 0.55
    # Fullwidth punctuation slightly narrower visually, CJK ideographs ~1.0
    if ch in "，。、；：！？（）《》「」『』【】“”‘’":
        return 0.92
    return 1.0


def text_width(s: str, font_size: float) -> float:
    if not s:
        return 0.0
    return sum(_char_width_factor(ch) for ch in str(s)) * font_size


def wrap_text(s: str, max_width: float, font_size: float) -> list[str]:
    """Greedy line wrapper tuned for mixed CJK + ASCII footnotes."""
    if not s:
        return []
    lines: list[str] = []
    for para in str(s).splitlines():
        para = para.strip()
        if not para:
            continue
        cur = ""
        cur_w = 0.0
        for ch in para:
            cw = _char_width_factor(ch) * font_size
            if cur and cur_w + cw > max_width:
                lines.append(cur)
                cur = ch
                cur_w = cw
            else:
                cur += ch
                cur_w += cw
        if cur:
            lines.append(cur)
    return lines


def fmt_num(val: float, decimals: int | None = None, use_minus: bool = True) -> str:
    if val is None:
        return ""
    neg = val < 0
    av = abs(val)
    if decimals is None:
        if abs(av - round(av)) < 1e-9:
            s = f"{int(round(av)):,}"
        else:
            s = f"{av:,.2f}".rstrip("0").rstrip(".")
    elif decimals == 0:
        s = f"{int(round(av)):,}"
    else:
        s = f"{av:,.{decimals}f}"
    if neg and av != 0:
        return ("−" if use_minus else "-") + s
    return s


def fmt_tick(val: float, decimals: int | None = None) -> str:
    return fmt_num(val, decimals=decimals, use_minus=True)


def nice_scale(
    vmin: float,
    vmax: float,
    target_ticks: int = 5,
    force_min: float | None = None,
    force_max: float | None = None,
) -> tuple[float, float, list[float]]:
    """Compute clean axis bounds and tick marks."""
    lo = vmin if force_min is None else force_min
    hi = vmax if force_max is None else force_max
    if hi <= lo:
        hi = lo + 1.0
    span = hi - lo
    raw_step = span / max(target_ticks, 2)
    exp = math.floor(math.log10(raw_step))
    mag = 10.0 ** exp
    norm = raw_step / mag
    for cand in (1.0, 2.0, 2.5, 5.0, 10.0):
        if norm <= cand + 1e-9:
            step = cand * mag
            break
    else:
        step = 10.0 * mag

    tick_min = math.floor(lo / step + 1e-9) * step if force_min is None else force_min
    tick_max = math.ceil(hi / step - 1e-9) * step

    # If force_min is set, align ticks starting from force_min
    ticks: list[float] = []
    v = tick_min
    # Guard against floating point drift
    for _ in range(30):
        ticks.append(round(v, 10))
        if v >= tick_max - step * 1e-6:
            break
        v += step

    if ticks[-1] < hi - 1e-9:
        ticks.append(round(ticks[-1] + step, 10))

    return ticks[0], ticks[-1], ticks


# ---------------------------------------------------------------------------
# SVG element helpers
# ---------------------------------------------------------------------------

def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _rect(x: float, y: float, w: float, h: float, fill: str) -> str:
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}"></rect>'


def _line(x1: float, y1: float, x2: float, y2: float, stroke: str, width: float = 1.2) -> str:
    sw = f"{int(width)}" if float(width).is_integer() else f"{width:.1f}"
    return (
        f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
        f'stroke="{stroke}" stroke-width="{sw}"></line>'
    )


def _text(
    x: float,
    y: float,
    content: str,
    *,
    size: int = 18,
    fill: str = PALETTE["text"],
    anchor: str = "start",
    weight: int = 400,
    family: str = FONT_SANS,
) -> str:
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}" font-family="{family}">'
        f'{_esc(content)}</text>'
    )


def _render_legend(items: list[tuple[str, str]], right_x: float, y_top: float = 29.0) -> list[str]:
    """Render right-aligned legend swatches + labels on the header row."""
    if not items:
        return []
    swatch_w = 22.0
    swatch_h = 14.0
    swatch_gap = 8.0
    item_gap = 22.0
    fs = 19

    widths = [swatch_w + swatch_gap + text_width(name, fs) for name, _ in items]
    total_w = sum(widths) + item_gap * max(len(items) - 1, 0)
    x = right_x - total_w
    els: list[str] = []
    for (name, color), iw in zip(items, widths):
        els.append(_rect(x, y_top, swatch_w, swatch_h, color))
        els.append(_text(x + swatch_w + swatch_gap, y_top + 15.0, name, size=fs, fill=PALETTE["sub"]))
        x += iw + item_gap
    return els


def _render_footer(note: str | None, divider_y: float, width: float) -> tuple[list[str], int]:
    """Render footer rule and wrapped note lines. Returns (elements, total_height)."""
    els: list[str] = []
    if note:
        els.append(_line(PAD_X, divider_y, width - PAD_X, divider_y, PALETTE["grid"], 1.2))
        lines = wrap_text(note, width - 2 * PAD_X, NOTE_FS)
        y = divider_y + 30.0
        for line in lines:
            els.append(_text(PAD_X, y, line, size=NOTE_FS, fill=PALETTE["muted_text"]))
            y += NOTE_LINE_H
        total_h = int(round((y - NOTE_LINE_H) + 34.0))
    else:
        total_h = int(round(divider_y + 24.0))
    return els, total_h


def _wrap_svg(width: int, height: int, alt: str, body: list[str]) -> str:
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{_esc(alt)}">'
        f'<rect width="{width}" height="{height}" fill="{PALETTE["bg"]}"></rect>'
        f'<rect x="0" y="0" width="{int(TOP_BAR_W)}" height="{int(TOP_BAR_H)}" fill="{PALETTE["accent"]}"></rect>'
    )
    return head + "".join(body) + "</svg>"


def _resolve_width(spec: dict[str, Any]) -> int:
    w = spec.get("width", "wide")
    if isinstance(w, (int, float)):
        return int(w)
    if w == "narrow":
        return 760
    return 1200


def _is_highlighted(label: str, highlight: Any) -> bool:
    if not highlight:
        return False
    if isinstance(highlight, str):
        return label == highlight
    if isinstance(highlight, (list, tuple, set)):
        return label in highlight
    return False


# ---------------------------------------------------------------------------
# 1. HBAR renderer
# ---------------------------------------------------------------------------

def _render_hbar(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    rows = spec.get("data") or spec.get("rows") or []
    unit = spec.get("unit", "")
    decimals = spec.get("decimals")
    highlight = spec.get("highlight")
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "横条图")

    if not rows:
        raise ValueError("hbar spec has no data rows")

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=PALETTE["muted_text"]))

    label_fs = 21
    val_fs = 21
    row_step = 50.0
    bar_h = 34.0
    top_y = 74.0

    # Format value text for each row
    val_texts = [
        str(r["text"]) if r.get("text") is not None else fmt_num(r["value"], decimals=decimals)
        for r in rows
    ]
    vals = [float(r["value"]) for r in rows]

    # Measure label column width
    max_label_w = max(text_width(r["label"], label_fs) for r in rows)
    label_x = min(max(PAD_X + max_label_w + 6.0, 140.0), W * 0.36)
    plot_left = label_x + 18.0
    plot_right = W - PAD_X

    # Determine domain
    has_pos = any(v > 0 for v in vals)
    has_neg = any(v < 0 for v in vals)
    vmin = spec.get("min")
    vmax = spec.get("max")
    if vmin is None:
        vmin = min(0.0, min(vals))
    if vmax is None:
        vmax = max(0.0, max(vals))
    if vmax <= vmin:
        vmax = vmin + 1.0

    # Reserve space for value labels on positive (right) and negative (left) sides
    pos_label_pad = 0.0
    if has_pos or not has_neg:
        pos_texts = [t for v, t in zip(vals, val_texts) if v >= 0]
        if pos_texts:
            pos_label_pad = max(text_width(t, val_fs) for t in pos_texts) + 18.0
    neg_label_pad = 0.0
    if has_neg:
        neg_texts = [t for v, t in zip(vals, val_texts) if v < 0]
        if neg_texts:
            neg_label_pad = max(text_width(t, val_fs) for t in neg_texts) + 18.0

    bar_area_left = plot_left + (neg_label_pad if has_neg else 0.0)
    bar_area_right = plot_right - pos_label_pad
    if bar_area_right - bar_area_left < 120.0:
        bar_area_right = plot_right - min(pos_label_pad, 120.0)
        bar_area_left = plot_left + min(neg_label_pad, 120.0)
    bar_span = max(bar_area_right - bar_area_left, 80.0)

    def x_of(v: float) -> float:
        return bar_area_left + (v - vmin) / (vmax - vmin) * bar_span

    zero_x = x_of(0.0)

    for i, (r, v, vt) in enumerate(zip(rows, vals, val_texts)):
        y = top_y + i * row_step
        text_y = y + 24.0
        hl = _is_highlighted(r["label"], highlight) or bool(r.get("highlight"))
        color = PALETTE["alert"] if hl else resolve_color(r.get("color"), "accent")
        lweight = 700 if hl else 400

        els.append(_text(label_x, text_y, r["label"], size=label_fs, fill=PALETTE["text"], anchor="end", weight=lweight))

        xv = x_of(v)
        bx = min(zero_x, xv)
        bw = max(abs(xv - zero_x), 1.0 if v != 0 else 0.0)
        if bw > 0:
            els.append(_rect(bx, y, bw, bar_h, color))

        if v < 0:
            els.append(_text(bx - 9.0, text_y, vt, size=val_fs, fill=PALETTE["text"], anchor="end", weight=700))
        else:
            els.append(_text(bx + bw + 9.0, text_y, vt, size=val_fs, fill=PALETTE["text"], anchor="start", weight=700))

    axis_y1 = top_y - 8.0
    axis_y2 = top_y + (len(rows) - 1) * row_step + bar_h + 8.0
    els.append(_line(zero_x, axis_y1, zero_x, axis_y2, PALETTE["text"], 2.0))

    foot_els, H = _render_footer(note, axis_y2 + 16.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 2. COLUMN renderer (single-series or grouped multi-series)
# ---------------------------------------------------------------------------

def _render_column(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    xs = spec.get("x", [])
    series = spec.get("series", [])
    unit = spec.get("unit", "")
    decimals = spec.get("decimals")
    tick_decimals = spec.get("tickDecimals")
    highlight = spec.get("highlight")
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "柱状图")
    plot_h = float(spec.get("plotHeight", 380))

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=PALETTE["muted_text"]))

    if not xs or not series:
        foot_els, H = _render_footer(note, 96.0, W)
        return _wrap_svg(W, H, alt, els + foot_els)

    # Legend for multi-series
    if len(series) > 1:
        leg_items = [
            (s.get("name", f"系列{i+1}"), resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[i % len(DEFAULT_SERIES_COLORS)]))
            for i, s in enumerate(series)
        ]
        els.extend(_render_legend(leg_items, W - PAD_X))

    all_vals = [float(v) for s in series for v in s.get("values", []) if v is not None]
    vmin_data = min(0.0, min(all_vals)) if all_vals else 0.0
    vmax_data = max(0.0, max(all_vals)) if all_vals else 1.0
    ymin, ymax, ticks = nice_scale(
        vmin_data,
        vmax_data,
        target_ticks=5,
        force_min=spec.get("ymin", 0.0 if vmin_data >= 0 else None),
        force_max=spec.get("ymax"),
    )

    if tick_decimals is None:
        # Infer tick decimals from step
        step = ticks[1] - ticks[0] if len(ticks) > 1 else 1.0
        if abs(step - round(step)) < 1e-9:
            tick_decimals = 0
        else:
            tick_decimals = 1

    plot_top = 88.0
    plot_bot = plot_top + plot_h

    def y_of(v: float) -> float:
        return plot_bot - (v - ymin) / (ymax - ymin) * plot_h

    # Gridlines & tick labels
    for tv in ticks:
        gy = y_of(tv)
        is_zero = abs(tv) < 1e-9
        els.append(_line(PAD_X, gy, W - PAD_X, gy, PALETTE["text"] if is_zero else PALETTE["grid"], 2.0 if is_zero else 1.2))
        els.append(_text(PAD_X, gy - 7.0, fmt_tick(tv, decimals=tick_decimals), size=17, fill=PALETTE["muted_text"]))

    # Bars
    nx = len(xs)
    ns = len(series)
    area_left = PAD_X + 30.0
    area_right = W - PAD_X - 30.0
    group_w = (area_right - area_left) / nx
    inner_gap = 4.0 if ns > 1 else 0.0
    cluster_ratio = 0.60 if ns == 1 else 0.78
    cluster_w = group_w * cluster_ratio
    bar_w = (cluster_w - inner_gap * (ns - 1)) / ns
    val_fs = 18 if ns == 1 else 17
    zero_y = y_of(0.0)

    for xi, xlabel in enumerate(xs):
        cx = area_left + (xi + 0.5) * group_w
        start_x = cx - cluster_w / 2.0
        for si, s in enumerate(series):
            vals = s.get("values", [])
            if xi >= len(vals) or vals[xi] is None:
                continue
            v = float(vals[xi])
            bx = start_x + si * (bar_w + inner_gap)
            yv = y_of(v)
            by = min(zero_y, yv)
            bh = max(abs(zero_y - yv), 1.0 if v != 0 else 0.0)

            hl = (ns == 1) and _is_highlighted(xlabel, highlight)
            default_c = DEFAULT_SERIES_COLORS[si % len(DEFAULT_SERIES_COLORS)]
            color = PALETTE["alert"] if hl else resolve_color(s.get("color"), default_c)
            els.append(_rect(bx, by, bar_w, bh, color))

            labels_arr = s.get("labels")
            if labels_arr and xi < len(labels_arr) and labels_arr[xi] is not None:
                vtxt = str(labels_arr[xi])
            else:
                vtxt = fmt_num(v, decimals=decimals)
            vy = (by - 9.0) if v >= 0 else (by + bh + 20.0)
            els.append(_text(bx + bar_w / 2.0, vy, vtxt, size=val_fs, fill=PALETTE["text"], anchor="middle", weight=700))

    # X-axis labels
    x_label_y = plot_bot + 30.0
    for xi, xlabel in enumerate(xs):
        cx = area_left + (xi + 0.5) * group_w
        els.append(_text(cx, x_label_y, str(xlabel), size=18, fill=PALETTE["sub"], anchor="middle"))

    foot_els, H = _render_footer(note, plot_bot + 54.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 3. LINE renderer
# ---------------------------------------------------------------------------

def _render_line(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    xs = spec.get("x", [])
    series = spec.get("series", [])
    unit = spec.get("unit", "")
    decimals = spec.get("decimals")
    tick_decimals = spec.get("tickDecimals")
    notes = spec.get("notes", [])
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "折线图")
    plot_h = float(spec.get("plotHeight", 380))

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=PALETTE["muted_text"]))

    if not xs or not series:
        foot_els, H = _render_footer(note, 96.0, W)
        return _wrap_svg(W, H, alt, els + foot_els)

    if len(series) > 1:
        leg_items = [
            (s.get("name", f"系列{i+1}"), resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[i % len(DEFAULT_SERIES_COLORS)]))
            for i, s in enumerate(series)
        ]
        els.extend(_render_legend(leg_items, W - PAD_X))

    all_vals = [float(v) for s in series for v in s.get("values", []) if v is not None]
    vmin_data = min(all_vals) if all_vals else 0.0
    vmax_data = max(all_vals) if all_vals else 1.0
    ymin, ymax, ticks = nice_scale(
        vmin_data,
        vmax_data,
        target_ticks=5,
        force_min=spec.get("ymin"),
        force_max=spec.get("ymax"),
    )

    if tick_decimals is None:
        step = ticks[1] - ticks[0] if len(ticks) > 1 else 1.0
        if abs(step - round(step)) < 1e-9:
            tick_decimals = 0
        else:
            tick_decimals = 1

    plot_top = 88.0
    plot_bot = plot_top + plot_h

    def y_of(v: float) -> float:
        return plot_bot - (v - ymin) / (ymax - ymin) * plot_h

    # Gridlines & tick labels
    for tv in ticks:
        gy = y_of(tv)
        is_zero = abs(tv) < 1e-9 and ymin < 0
        els.append(_line(PAD_X, gy, W - PAD_X, gy, PALETTE["text"] if is_zero else PALETTE["grid"], 2.0 if is_zero else 1.2))
        els.append(_text(PAD_X, gy - 7.0, fmt_tick(tv, decimals=tick_decimals), size=17, fill=PALETTE["muted_text"]))

    # Compute end-of-line label width to reserve right space
    end_labels: list[tuple[int, int, float, str, str]] = []
    max_end_w = 0.0
    for si, s in enumerate(series):
        vals = s.get("values", [])
        last_idx = None
        for i in range(len(vals) - 1, -1, -1):
            if vals[i] is not None:
                last_idx = i
                break
        if last_idx is not None:
            v = float(vals[last_idx])
            txt = fmt_num(v, decimals=decimals)
            color = resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[si % len(DEFAULT_SERIES_COLORS)])
            end_labels.append((si, last_idx, v, txt, color))
            max_end_w = max(max_end_w, text_width(txt, 19))

    x_left = PAD_X + 10.0
    x_right = W - PAD_X - max(max_end_w + 22.0, 50.0)
    nx = len(xs)

    def x_of(i: int) -> float:
        if nx <= 1:
            return (x_left + x_right) / 2.0
        return x_left + i / (nx - 1) * (x_right - x_left)

    # Paths & end dots/labels
    end_y_used: list[float] = []
    for si, s in enumerate(series):
        vals = s.get("values", [])
        color = resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[si % len(DEFAULT_SERIES_COLORS)])
        sw = "4" if si == 0 else "3.2"
        # Split into contiguous segments around None
        seg: list[tuple[float, float]] = []
        segs: list[list[tuple[float, float]]] = []
        for i, v in enumerate(vals):
            if v is None:
                if seg:
                    segs.append(seg)
                    seg = []
            else:
                seg.append((x_of(i), y_of(float(v))))
        if seg:
            segs.append(seg)

        for sg in segs:
            if len(sg) >= 2:
                d_str = " ".join(
                    (f"M{px:.1f},{py:.1f}" if idx == 0 else f"L{px:.1f},{py:.1f}")
                    for idx, (px, py) in enumerate(sg)
                )
                els.append(
                    f'<path d="{d_str}" fill="none" stroke="{color}" stroke-width="{sw}" '
                    f'stroke-linejoin="round" stroke-linecap="round"></path>'
                )

    for si, last_idx, v, txt, color in end_labels:
        px = x_of(last_idx)
        py = y_of(v)
        els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{color}"></circle>')
        ly = py + 7.0
        # Avoid overlapping end labels
        for used in end_y_used:
            if abs(ly - used) < 22.0:
                ly = used + 22.0 if ly >= used else used - 22.0
        end_y_used.append(ly)
        els.append(_text(px + 12.0, ly, txt, size=19, fill=color, anchor="start", weight=700))

    # Callout notes
    for n in notes:
        si = int(n.get("s", 0))
        xi = int(n.get("x", 0))
        ntxt = str(n.get("text", ""))
        if si < len(series) and xi < len(series[si].get("values", [])):
            v = series[si]["values"][xi]
            if v is None:
                continue
            px = x_of(xi)
            py = y_of(float(v))
            els.append(
                f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7" fill="none" '
                f'stroke="{PALETTE["text"]}" stroke-width="2"></circle>'
            )
            bw = text_width(ntxt, 17) + 16.0
            bh = 30.0
            bx = min(max(px - bw / 2.0, PAD_X), W - PAD_X - bw)
            by = py - 52.0
            if by < plot_top - 10.0:
                by = py + 18.0
            els.append(_rect(bx, by, bw, bh, PALETTE["callout"]))
            els.append(_text(bx + 8.0, by + 21.0, ntxt, size=17, fill=PALETTE["text"]))

    # X-axis labels
    x_label_y = plot_bot + 30.0
    for xi, xlabel in enumerate(xs):
        els.append(_text(x_of(xi), x_label_y, str(xlabel), size=18, fill=PALETTE["sub"], anchor="middle"))

    foot_els, H = _render_footer(note, plot_bot + 54.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 4. DUMBBELL renderer (before/after or range comparison)
# ---------------------------------------------------------------------------

def _render_dumbbell(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    rows = spec.get("data") or spec.get("rows") or []
    unit = spec.get("unit", "")
    decimals = spec.get("decimals")
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "哑铃图")
    legend = spec.get("legend") if isinstance(spec.get("legend"), list) and len(spec.get("legend")) >= 2 else None
    start_name = spec.get("startName") or (str(legend[0]) if legend else "前期")
    end_name = spec.get("endName") or (str(legend[1]) if legend else "最新")
    start_color = resolve_color(spec.get("startColor"), "muted")
    end_color = resolve_color(spec.get("endColor"), "accent")

    if not rows:
        raise ValueError("dumbbell spec has no data rows")

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=PALETTE["muted_text"]))
    els.extend(_render_legend([(start_name, start_color), (end_name, end_color)], W - PAD_X))

    all_v = []
    for r in rows:
        s_val = float(r.get("start") if r.get("start") is not None else r["a"])
        e_val = float(r.get("end") if r.get("end") is not None else r["b"])
        all_v.extend([s_val, e_val])
    vmin = spec.get("min", min(0.0, min(all_v)))
    vmax = spec.get("max", max(all_v) * 1.1)
    if vmax <= vmin:
        vmax = vmin + 1.0

    label_fs = 21
    max_lw = max(text_width(r["label"], label_fs) for r in rows)
    label_x = min(max(PAD_X + max_lw + 6.0, 160.0), W * 0.35)
    plot_left = label_x + 40.0
    plot_right = W - PAD_X - 40.0
    row_step = 64.0
    top_y = 94.0

    def x_of(v: float) -> float:
        return plot_left + (v - vmin) / (vmax - vmin) * (plot_right - plot_left)

    for i, r in enumerate(rows):
        cy = top_y + i * row_step
        els.append(_line(plot_left, cy, plot_right, cy, PALETTE["grid"], 1.2))
        els.append(_text(label_x, cy + 7.0, r["label"], size=label_fs, fill=PALETTE["text"], anchor="end"))
        s_val = float(r.get("start") if r.get("start") is not None else r["a"])
        e_val = float(r.get("end") if r.get("end") is not None else r["b"])
        x1 = x_of(s_val)
        x2 = x_of(e_val)
        ec = PALETTE["alert"] if r.get("highlight") else end_color
        els.append(_line(x1, cy, x2, cy, ec, 4.0))
        els.append(f'<circle cx="{x1:.1f}" cy="{cy:.1f}" r="8" fill="{start_color}"></circle>')
        els.append(f'<circle cx="{x2:.1f}" cy="{cy:.1f}" r="8" fill="{ec}"></circle>')
        t1 = r.get("startText") or fmt_num(s_val, decimals=decimals)
        t2 = r.get("endText") or fmt_num(e_val, decimals=decimals)
        els.append(_text(x1, cy - 16.0, str(t1), size=17, fill=PALETTE["muted_text"], anchor="middle", weight=700))
        els.append(_text(x2, cy - 16.0, str(t2), size=17, fill=PALETTE["text"], anchor="middle", weight=700))

    last_y = top_y + (len(rows) - 1) * row_step + 32.0
    foot_els, H = _render_footer(note, last_y + 16.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 5. STACKED_HBAR renderer (100% or absolute stacked horizontal bar)
# ---------------------------------------------------------------------------

def _render_stacked_hbar(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    rows = spec.get("data") or spec.get("rows") or []
    series = spec.get("series") or [{"name": str(s)} for s in (spec.get("segments") or [])]
    unit = spec.get("unit", "")
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "堆叠横条图")
    percent = bool(spec.get("percent", True))

    if not rows:
        raise ValueError("stacked_hbar spec has no data rows")

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=PALETTE["muted_text"]))

    if series:
        leg_items = [
            (s.get("name", f"系列{i+1}"), resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[i % len(DEFAULT_SERIES_COLORS)]))
            for i, s in enumerate(series)
        ]
        els.extend(_render_legend(leg_items, W - PAD_X))

    label_fs = 21
    max_lw = max(text_width(r["label"], label_fs) for r in rows)
    label_x = min(max(PAD_X + max_lw + 6.0, 160.0), W * 0.34)
    bar_left = label_x + 16.0
    bar_right = W - PAD_X
    bar_span = bar_right - bar_left
    row_step = 62.0
    bar_h = 44.0
    top_y = 74.0

    max_total = max(sum(float(v) for v in r["values"]) for r in rows) or 1.0

    for i, r in enumerate(rows):
        y = top_y + i * row_step
        els.append(_text(label_x, y + 29.0, r["label"], size=label_fs, fill=PALETTE["text"], anchor="end"))
        vals = [float(v) for v in r["values"]]
        total = sum(vals) if percent else max_total
        total = total or 1.0
        cur_x = bar_left
        labels = r.get("labels", [])
        for si, v in enumerate(vals):
            bw = (v / total) * bar_span
            col_name = series[si].get("color") if si < len(series) else None
            color = resolve_color(col_name, DEFAULT_SERIES_COLORS[si % len(DEFAULT_SERIES_COLORS)])
            if bw > 0.5:
                els.append(_rect(cur_x, y, bw, bar_h, color))
                lbl = str(labels[si]) if si < len(labels) and labels[si] is not None else fmt_num(v, spec.get("decimals"))
                if bw >= text_width(lbl, 17) + 12.0:
                    els.append(_text(cur_x + bw / 2.0, y + 28.0, lbl, size=17, fill="#ffffff", anchor="middle", weight=700))
            cur_x += bw

    bot_y = top_y + (len(rows) - 1) * row_step + bar_h + 16.0
    foot_els, H = _render_footer(note, bot_y + 12.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 6. STACKED_COLUMN renderer
# ---------------------------------------------------------------------------

def _render_stacked_column(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    xs = spec.get("x", [])
    series = spec.get("series", [])
    unit = spec.get("unit", "")
    decimals = spec.get("decimals")
    tick_decimals = spec.get("tickDecimals")
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "堆叠柱状图")
    plot_h = float(spec.get("plotHeight", 380))

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=PALETTE["muted_text"]))

    if not xs or not series:
        foot_els, H = _render_footer(note, 96.0, W)
        return _wrap_svg(W, H, alt, els + foot_els)

    leg_items = [
        (s.get("name", f"系列{i+1}"), resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[i % len(DEFAULT_SERIES_COLORS)]))
        for i, s in enumerate(series)
    ]
    els.extend(_render_legend(leg_items, W - PAD_X))

    totals = [
        sum(float(s["values"][xi]) for s in series if xi < len(s.get("values", [])) and s["values"][xi] is not None)
        for xi in range(len(xs))
    ]
    ymin, ymax, ticks = nice_scale(0.0, max(totals) if totals else 1.0, target_ticks=5, force_min=0.0, force_max=spec.get("ymax"))
    if tick_decimals is None:
        step = ticks[1] - ticks[0] if len(ticks) > 1 else 1.0
        tick_decimals = 0 if abs(step - round(step)) < 1e-9 else 1

    plot_top = 88.0
    plot_bot = plot_top + plot_h

    def y_of(v: float) -> float:
        return plot_bot - (v - ymin) / (ymax - ymin) * plot_h

    for tv in ticks:
        gy = y_of(tv)
        is_zero = abs(tv) < 1e-9
        els.append(_line(PAD_X, gy, W - PAD_X, gy, PALETTE["text"] if is_zero else PALETTE["grid"], 2.0 if is_zero else 1.2))
        els.append(_text(PAD_X, gy - 7.0, fmt_tick(tv, decimals=tick_decimals), size=17, fill=PALETTE["muted_text"]))

    nx = len(xs)
    area_left = PAD_X + 30.0
    area_right = W - PAD_X - 30.0
    group_w = (area_right - area_left) / nx
    bar_w = min(group_w * 0.52, 220.0)

    for xi, xlabel in enumerate(xs):
        cx = area_left + (xi + 0.5) * group_w
        bx = cx - bar_w / 2.0
        acc = 0.0
        for si, s in enumerate(series):
            vals = s.get("values", [])
            if xi >= len(vals) or vals[xi] is None or float(vals[xi]) <= 0:
                continue
            v = float(vals[xi])
            y_bot = y_of(acc)
            acc += v
            y_top = y_of(acc)
            bh = y_bot - y_top
            color = resolve_color(s.get("color"), DEFAULT_SERIES_COLORS[si % len(DEFAULT_SERIES_COLORS)])
            els.append(_rect(bx, y_top, bar_w, bh, color))
            if bh >= 26.0:
                lbl = fmt_num(v, decimals=decimals)
                els.append(_text(cx, y_top + bh / 2.0 + 6.0, lbl, size=17, fill="#ffffff", anchor="middle", weight=700))
        if acc > 0:
            els.append(_text(cx, y_of(acc) - 9.0, fmt_num(acc, decimals=decimals), size=18, fill=PALETTE["text"], anchor="middle", weight=700))
        els.append(_text(cx, plot_bot + 30.0, str(xlabel), size=18, fill=PALETTE["sub"], anchor="middle"))

    foot_els, H = _render_footer(note, plot_bot + 54.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 7. BIGNUM renderer (big-number KPI cards)
# ---------------------------------------------------------------------------

def _render_bignum(spec: dict[str, Any]) -> str:
    W = _resolve_width(spec)
    items = spec.get("items") or spec.get("cards") or spec.get("data") or []
    unit = spec.get("unit", "")
    note = spec.get("note", "")
    alt = spec.get("alt", unit or "大数字信息图")

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 40.0, unit, size=19, fill=PALETTE["muted_text"]))

    if not items:
        raise ValueError("bignum spec has no items")

    n = len(items)
    gap = 36.0
    col_w = (W - 2 * PAD_X - gap * (n - 1)) / n
    max_y = 230.0

    for i, it in enumerate(items):
        x = PAD_X + i * (col_w + gap)
        els.append(_rect(x, 70.0, col_w, 4.0, PALETTE["text"]))
        color = resolve_color(it.get("color"), "alert" if i == 0 else "accent")
        els.append(_text(x, 136.0, str(it.get("value", "")), size=54, fill=color, weight=900, family=FONT_SERIF))
        y = 170.0
        for line in wrap_text(str(it.get("label", "")), col_w, 21):
            els.append(_text(x, y, line, size=21, fill=PALETTE["text"], weight=700))
            y += 30.0
        if it.get("sub"):
            for line in wrap_text(str(it["sub"]), col_w, 17):
                els.append(_text(x, y - 4.0, line, size=17, fill=PALETTE["muted_text"]))
                y += 24.0
        max_y = max(max_y, y)

    foot_els, H = _render_footer(note, max_y + 16.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

RENDERERS = {
    "hbar": _render_hbar,
    "column": _render_column,
    "bar": _render_column,
    "line": _render_line,
    "dumbbell": _render_dumbbell,
    "stacked_hbar": _render_stacked_hbar,
    "stacked_column": _render_stacked_column,
    "bignum": _render_bignum,
}


def render(spec: dict[str, Any]) -> str:
    """Render a chart spec dictionary into a deterministic SVG string."""
    if not isinstance(spec, dict):
        raise ValueError("Chart spec must be a dict")
    ctype = spec.get("type")
    if ctype not in RENDERERS:
        raise ValueError(f"Unsupported chart type: {ctype!r} (supported: {', '.join(RENDERERS)})")
    return RENDERERS[ctype](spec)


def store_blob(
    data_bytes: bytes,
    ext: str,
    repo_root: Path | str | None = None,
) -> tuple[str, str]:
    """Write content-addressed blob to assets/blob/<md5>.<ext>.

    Returns (blob_id, '/_blob/<blob_id>').
    """
    if isinstance(data_bytes, str):
        data_bytes = data_bytes.encode("utf-8")
    ext = ext.lstrip(".")
    blob_id = hashlib.md5(data_bytes).hexdigest()
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[3]
    blob_dir = root / "assets" / "blob"
    blob_dir.mkdir(parents=True, exist_ok=True)
    target = blob_dir / f"{blob_id}.{ext}"
    if not target.exists():
        target.write_bytes(data_bytes)
    return blob_id, f"/_blob/{blob_id}"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _cmd_render(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.input).read_text("utf-8"))
    spec = data["spec"] if isinstance(data, dict) and "spec" in data else data
    svg = render(spec)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg, "utf-8")
    print(f"Rendered {out} ({len(svg)} bytes)")
    return 0


def _cmd_check_all(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    dchart_files = sorted((repo / "data" / "dcharts").glob("*.json"))
    if not dchart_files:
        print(f"No dcharts found under {repo / 'data' / 'dcharts'}", file=sys.stderr)
        return 1

    rendered: list[tuple[str, str, Path, Path]] = []
    for f in dchart_files:
        d = json.loads(f.read_text("utf-8"))
        spec = d["spec"]
        ctype = spec["type"]
        orig_id = d["url"].split("/")[-1]
        orig_svg = repo / "assets" / "blob" / f"{orig_id}.svg"
        new_svg = out_dir / f"{f.stem}_{ctype}.svg"
        svg_text = render(spec)
        new_svg.write_text(svg_text, "utf-8")
        rendered.append((f.stem, ctype, orig_svg, new_svg))

    print(f"Re-rendered {len(rendered)} dcharts to {out_dir}")

    # Side-by-side rasterization with raster.py
    if args.compare_all or args.compare > 0:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import raster

        if args.compare_all:
            selected = rendered
        else:
            # Pick a representative sample across all chart types
            by_type: dict[str, list[tuple[str, str, Path, Path]]] = {}
            for item in rendered:
                by_type.setdefault(item[1], []).append(item)
            selected = []
            idx = 0
            while len(selected) < args.compare and any(idx < len(v) for v in by_type.values()):
                for ctype in ("hbar", "column", "line"):
                    items = by_type.get(ctype, [])
                    if idx < len(items) and len(selected) < args.compare:
                        selected.append(items[idx])
                idx += 1

        cmp_dir = out_dir / "compare"
        cmp_dir.mkdir(parents=True, exist_ok=True)
        for stem, ctype, orig_svg, new_svg in selected:
            out_png = cmp_dir / f"{stem}_{ctype}_compare.png"
            raster.compare(orig_svg, new_svg, out_png, labels=(f"原图 {stem} ({ctype})", f"新渲染 {stem} ({ctype})"))
            print(f"  compare: {out_png}")

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI商业周刊 SVG chart renderer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_render = sub.add_parser("render", help="Render a single spec JSON to SVG")
    p_render.add_argument("input", help="Input JSON file (either raw spec or dchart JSON with 'spec')")
    p_render.add_argument("output", help="Output SVG path")
    p_render.set_defaults(func=_cmd_render)

    p_check = sub.add_parser("check-all", help="Re-render all data/dcharts/*.json and generate visual comparisons")
    p_check.add_argument("--repo", default=str(Path(__file__).resolve().parents[3]), help="Repo root")
    p_check.add_argument("--out", default="/tmp/svgcheck", help="Output directory")
    p_check.add_argument("--compare", type=int, default=6, help="Number of side-by-side PNG comparisons to generate")
    p_check.add_argument("--compare-all", action="store_true", help="Generate side-by-side PNG comparisons for all dcharts")
    p_check.set_defaults(func=_cmd_check_all)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
