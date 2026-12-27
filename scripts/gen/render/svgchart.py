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
import re
import sys
import threading
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Design tokens & multi-theme editorial palettes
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
    "muted_text": "#475863",
    "muted": "#9aa6ad",
    "light": "#8fb8a8",
    "grid": "#d2d9d3",
    "callout": "#ffe24d",
}

THEMES: dict[str, dict[str, str]] = {
    "house": dict(PALETTE),
    "ft_warm": {
        "bg": "#f9f4ec",
        "accent": "#1d3557",
        "alert": "#c44536",
        "ink": "#2a6f68",
        "text": "#1a1a1a",
        "sub": "#4a453e",
        "muted_text": "#60584e",
        "muted": "#a69c8e",
        "light": "#d48c29",
        "grid": "#e3dacb",
        "callout": "#fde68a",
    },
    "slate_eng": {
        "bg": "#f4f7fa",
        "accent": "#275282",
        "alert": "#c84b31",
        "ink": "#1e3a5f",
        "text": "#0f172a",
        "sub": "#334155",
        "muted_text": "#47566d",
        "muted": "#94a3b8",
        "light": "#2d8a8a",
        "grid": "#d8e1eb",
        "callout": "#fef08a",
    },
    "indigo_tech": {
        "bg": "#f8f9fb",
        "accent": "#1e3a8a",
        "alert": "#b91c1c",
        "ink": "#0f766e",
        "text": "#111827",
        "sub": "#374151",
        "muted_text": "#4c5665",
        "muted": "#9ca3af",
        "light": "#b45309",
        "grid": "#d1d5db",
        "callout": "#fde68a",
    },
}

_THEME_TLS = threading.local()


def _pal() -> dict[str, str]:
    return getattr(_THEME_TLS, "pal", PALETTE)


DEFAULT_SERIES_COLORS = ["accent", "alert", "ink", "muted", "light"]

PAD_X = 32.0
TOP_BAR_W = 72.0
TOP_BAR_H = 9.0
NOTE_FS = 20
NOTE_LINE_H = 30.0


def resolve_color(name: str | None, default: str = "accent") -> str:
    pal = _pal()
    if not name:
        return pal[default]
    if name.startswith("#"):
        return name
    return pal.get(name, pal[default])


# ---------------------------------------------------------------------------
# Text measurement & wrapping helpers
# ---------------------------------------------------------------------------

def _char_width_factor(ch: str) -> float:
    """Conservative advances for Noto CJK, with fallback font headroom."""
    if ch in " \t":
        return 0.34
    if ch in ".,:;!|'\"`ilI":
        return 0.36
    if ch in "WMmw@%":
        return 0.98
    if ch in "()-[]/":
        return 0.48
    if ord(ch) < 128:
        return 0.77 if ch.isupper() else 0.62
    return 1.02


def text_width(s: str, font_size: float) -> float:
    return sum(_char_width_factor(ch) for ch in str(s)) * font_size if s else 0.0


def wrap_text(s: str, max_width: float, font_size: float) -> list[str]:
    """Keep words and decimals together when possible. Never truncate a label."""
    lines = []
    for para in str(s or "").splitlines():
        tokens = re.findall(r"（[^（）]{1,10}）|[A-Za-z0-9]+(?:[.,/-][A-Za-z0-9]+)*%?|.", para.strip())
        cur = ""
        for tok in tokens:
            for part in ([tok] if text_width(tok, font_size) <= max_width else tok):
                if cur and text_width(cur + part, font_size) > max_width:
                    if len(cur) > 1 and (part in "。，；：、！）》】%,." or cur[-1] in "（《【("):
                        lines.append(cur[:-1].rstrip())
                        cur = cur[-1]
                    else:
                        lines.append(cur.rstrip())
                        cur = ""
                cur += part if cur else part.lstrip()
        if cur.strip():
            lines.append(cur.strip())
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
    pal = _pal()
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
        els.append(_text(x + swatch_w + swatch_gap, y_top + 15.0, name, size=fs, fill=pal["sub"]))
        x += iw + item_gap
    return els


def _render_footer(note: str | None, divider_y: float, width: float) -> tuple[list[str], int]:
    """Render footer rule and wrapped note lines. Returns (elements, total_height)."""
    pal = _pal()
    els: list[str] = []
    if note:
        els.append(_line(PAD_X, divider_y, width - PAD_X, divider_y, pal["grid"], 1.2))
        available = width - 2 * PAD_X - 24
        lines = wrap_text(note, available, NOTE_FS)
        # Balance the final two lines instead of leaving one or two characters.
        if len(lines) > 1 and text_width(lines[-1], NOTE_FS) < available * .28:
            for ratio in (.65, .75, .85, .95):
                balanced = wrap_text(note, available * ratio, NOTE_FS)
                if len(balanced) == len(lines):
                    lines = balanced
                    break
        y = divider_y + 34.0
        for line in lines:
            els.append(_text(PAD_X, y, line, size=NOTE_FS, fill=pal["muted_text"]))
            y += NOTE_LINE_H
        total_h = int(round((y - NOTE_LINE_H) + 34.0))
    else:
        total_h = int(round(divider_y + 24.0))
    return els, total_h


def _wrap_svg(width: int, height: int, alt: str, body: list[str]) -> str:
    pal = _pal()
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-label="{_esc(alt)}">'
        f'<title>{_esc(alt)}</title>'
        f'<rect width="{width}" height="{height}" fill="{pal["bg"]}"></rect>'
        f'<rect x="0" y="0" width="{int(TOP_BAR_W)}" height="{int(TOP_BAR_H)}" fill="{pal["accent"]}"></rect>'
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
    header_lines = wrap_text(unit, W - 2 * PAD_X, 21)
    for j, label in enumerate(header_lines):
        els.append(_text(PAD_X, 44 + j * 29, label, size=21, fill=_pal()["muted_text"], weight=600))

    label_fs = 23
    val_fs = 24
    note_fs = 19
    bar_h = 34.0
    top_y = 66 + 29 * (len(header_lines) - 1)

    # Format value text for each row
    val_texts = [
        str(r["text"]) if r.get("text") is not None else fmt_num(r["value"], decimals=decimals)
        for r in rows
    ]
    vals = [float(r["value"]) for r in rows]

    # Measure label column width
    max_label_w = max(max(text_width(r["label"], label_fs), text_width(r.get("note"), note_fs)) for r in rows)
    label_x = min(max(PAD_X + max_label_w + 6.0, 140.0), W * 0.36)
    plot_left = label_x + 18.0
    plot_right = W - PAD_X

    # Determine domain
    has_neg = any(v < 0 for v in vals)
    if not all(math.isfinite(v) for v in vals):
        raise ValueError("Non-finite bar value")
    vmin = spec.get("min")
    vmax = spec.get("max")
    if vmin is None:
        vmin = min(0.0, min(vals))
    if vmax is None:
        vmax = max(0.0, max(vals))
    # Length encodes magnitude. Never let an explicit crop remove the zero baseline.
    vmin, vmax = min(0, min(vals), vmin), max(0, max(vals), vmax)
    if vmax <= vmin:
        vmax = vmin + 1.0

    # Reserve space for value labels on positive (right) and negative (left) sides
    pos_label_pad = 0.0
    if any(v >= 0 for v in vals):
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

    cursor = top_y
    label_width = label_x - PAD_X
    for r, v, vt in zip(rows, vals, val_texts):
        labels = wrap_text(str(r["label"]), label_width, label_fs)
        notes = wrap_text(r.get("note"), label_width, note_fs)
        row_height = max(58, 29 * len(labels) + 25 * len(notes) + 18)
        y = cursor + (row_height - bar_h) / 2
        text_y = y + 25
        hl = _is_highlighted(r["label"], highlight) or bool(r.get("highlight"))
        color = _pal()["alert"] if hl else resolve_color(r.get("color"), "accent")
        if cursor > top_y:
            els.append(_line(PAD_X, cursor, W - PAD_X, cursor, _pal()["grid"], 1))
        baseline = cursor + (row_height - 29 * len(labels) - 25 * len(notes)) / 2 + 23
        for label in labels:
            els.append(_text(label_x, baseline, label, size=label_fs, fill=_pal()["text"],
                             anchor="end", weight=700 if hl else 500))
            baseline += 29
        for note_line in notes:
            els.append(_text(label_x, baseline - 4, note_line, size=note_fs,
                             fill=_pal()["muted_text"], anchor="end"))
            baseline += 25
        cursor += row_height

        xv = x_of(v)
        bx = min(zero_x, xv)
        bw = max(abs(xv - zero_x), 1.0 if v != 0 else 0.0)
        if bw > 0:
            els.append(_rect(bx, y, bw, bar_h, color))

        if v < 0:
            els.append(_text(bx - 9.0, text_y, vt, size=val_fs, fill=_pal()["text"], anchor="end", weight=700))
        else:
            els.append(_text(bx + bw + 9.0, text_y, vt, size=val_fs, fill=_pal()["text"], anchor="start", weight=700))

    axis_y1 = top_y - 8.0
    axis_y2 = cursor
    els.append(_line(zero_x, axis_y1, zero_x, axis_y2, _pal()["text"], 2.0))

    foot_els, H = _render_footer(note, axis_y2 + 16.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 2. COLUMN renderer (single-series or grouped multi-series)
# ---------------------------------------------------------------------------

def _series_key(series, width, top, lines=False):
    """Allow multi-line legends and use matching dash keys for print."""
    els = []
    x = PAD_X
    if len(series) <= 1:
        return els, top
    for i, item in enumerate(series):
        color = resolve_color(item.get("color"), DEFAULT_SERIES_COLORS[i % len(DEFAULT_SERIES_COLORS)])
        name = item.get("name") or f"系列{i+1}"
        for part in wrap_text(name, width - 2 * PAD_X - 76, 20):
            span = text_width(part, 20) + 76
            if x > PAD_X and x + span > width - PAD_X:
                top += 32
                x = PAD_X
            if lines:
                els.append(f'<path d="M{x} {top-7}h42" fill="none" stroke="{color}" stroke-width="4"{_dash(i)}/>')
            else:
                els.append(_rect(x, top - 15, 36, 15, color))
            els.append(_text(x+50, top, part, size=20, fill=_pal()["text"]))
            x += span
    return els, top + 32


def _dash(i: int) -> str:
    pattern = ("", "13 6", "3 6", "14 5 3 5", "6 5")[i % 5]
    return f' stroke-dasharray="{pattern}"' if pattern else ""


def _axis_labels(xs, centers, step, y, els):
    depth = 0
    for label, cx in zip(xs, centers):
        parts = wrap_text(str(label), max(step - 12, 36), 20)
        depth = max(depth, len(parts))
        for row, part in enumerate(parts):
            els.append(_text(cx, y + row * 26, part, size=20, fill=_pal()["text"], anchor="middle"))
    return y + max(depth-1, 0) * 26 + 22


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
    header_lines = wrap_text(unit, W - 2 * PAD_X, 21)
    for j, label in enumerate(header_lines):
        els.append(_text(PAD_X, 44 + j * 29, label, size=21, fill=_pal()["muted_text"], weight=600))

    if not xs or not series or any(len(s.get("values", [])) != len(xs) for s in series):
        raise ValueError("Each series must have one value per category (use null for missing values)")
    if any(v is not None and not math.isfinite(float(v)) for s in series for v in s["values"]):
        raise ValueError("Non-finite chart value")
    if not any(v is not None for s in series for v in s["values"]):
        raise ValueError("Chart must contain at least one numeric value")

    # Legend for multi-series
    key, key_bottom = _series_key(series, W, 45 + 29 * len(header_lines), lines=False)
    els.extend(key)

    all_vals = [float(v) for s in series for v in s.get("values", []) if v is not None]
    vmin_data = min(0.0, min(all_vals)) if all_vals else 0.0
    vmax_data = max(0.0, max(all_vals)) if all_vals else 1.0
    ymin, ymax, ticks = nice_scale(
        vmin_data,
        vmax_data,
        target_ticks=5,
        force_min=min(vmin_data, float(spec["ymin"])) if spec.get("ymin") is not None else (0.0 if vmin_data >= 0 else None),
        force_max=max(vmax_data, float(spec["ymax"])) if spec.get("ymax") is not None else None,
    )

    if tick_decimals is None:
        # Infer tick decimals from step
        step = ticks[1] - ticks[0] if len(ticks) > 1 else 1.0
        tick_decimals = next((i for i in range(10) if abs(round(step, i)-step) < 1e-10), 10)

    plot_top = key_bottom + 30
    plot_bot = plot_top + plot_h

    def y_of(v: float) -> float:
        return plot_bot - (v - ymin) / (ymax - ymin) * plot_h

    ticks_w = max(text_width(fmt_tick(v, decimals=tick_decimals), 19) for v in ticks)
    plot_left = PAD_X + ticks_w + 16
    # Gridlines & tick labels
    for tv in ticks:
        gy = y_of(tv)
        is_zero = abs(tv) < 1e-9
        els.append(_line(plot_left, gy, W - PAD_X, gy, _pal()["text"] if is_zero else _pal()["grid"], 2.0 if is_zero else 1.2))
        els.append(_text(plot_left - 12, gy + 6, fmt_tick(tv, decimals=tick_decimals), size=19, anchor="end", fill=_pal()["muted_text"]))

    # Bars
    nx = len(xs)
    ns = len(series)
    area_left = plot_left
    area_right = W - PAD_X
    group_w = (area_right - area_left) / nx
    inner_gap = 4.0 if ns > 1 else 0.0
    cluster_ratio = 0.60 if ns == 1 else 0.78
    cluster_w = group_w * cluster_ratio
    bar_w = (cluster_w - inner_gap * (ns - 1)) / ns
    val_fs = 21 if ns == 1 else 19
    zero_y = y_of(0.0)
    label_boxes = []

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
            color = _pal()["alert"] if hl else resolve_color(s.get("color"), default_c)
            els.append(_rect(bx, by, bar_w, bh, color))

            labels_arr = s.get("labels")
            if labels_arr and xi < len(labels_arr) and labels_arr[xi] is not None:
                vtxt = str(labels_arr[xi])
            else:
                vtxt = fmt_num(v, decimals=decimals)
            vy = (by - 9.0) if v >= 0 else (by + bh + 20.0)
            # Keep neighboring values apart when grouped bars are nearly equal.
            cxv = bx + bar_w / 2
            half = text_width(vtxt, val_fs) / 2 + 3
            while any(abs(vy-py) < val_fs+2 and abs(cxv-px) < half+ph for px,py,ph in label_boxes):
                vy += (-1 if v >= 0 else 1) * (val_fs + 3)
            label_boxes.append((cxv, vy, half))
            els.append(_text(cxv, vy, vtxt, size=val_fs, fill=_pal()["text"], anchor="middle", weight=700))

    centers = [area_left + (i + .5) * group_w for i in range(nx)]
    bottom = max([plot_bot] + [r[1] for r in label_boxes])
    footer_y = _axis_labels(xs, centers, group_w, bottom + 34, els)
    foot_els, H = _render_footer(note, footer_y, W)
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
    header_lines = wrap_text(unit, W - 2 * PAD_X, 21)
    for j, label in enumerate(header_lines):
        els.append(_text(PAD_X, 44 + j * 29, label, size=21, fill=_pal()["muted_text"], weight=600))

    if not xs or not series or any(len(s.get("values", [])) != len(xs) for s in series):
        raise ValueError("Each series must have one value per category (use null for missing values)")
    if any(v is not None and not math.isfinite(float(v)) for s in series for v in s["values"]):
        raise ValueError("Non-finite chart value")
    if not any(v is not None for s in series for v in s["values"]):
        raise ValueError("Chart must contain at least one numeric value")

    key, key_bottom = _series_key(series, W, 45 + 29 * len(header_lines), lines=True)
    els.extend(key)

    all_vals = [float(v) for s in series for v in s.get("values", []) if v is not None]
    vmin_data = min(all_vals) if all_vals else 0.0
    vmax_data = max(all_vals) if all_vals else 1.0
    ymin, ymax, ticks = nice_scale(
        vmin_data,
        vmax_data,
        target_ticks=5,
        force_min=min(vmin_data, float(spec["ymin"])) if spec.get("ymin") is not None else None,
        force_max=max(vmax_data, float(spec["ymax"])) if spec.get("ymax") is not None else None,
    )

    if tick_decimals is None:
        step = ticks[1] - ticks[0] if len(ticks) > 1 else 1.0
        tick_decimals = next((i for i in range(10) if abs(round(step, i)-step) < 1e-10), 10)

    plot_top = key_bottom + 30
    plot_bot = plot_top + plot_h

    def y_of(v: float) -> float:
        return plot_bot - (v - ymin) / (ymax - ymin) * plot_h

    ticks_w = max(text_width(fmt_tick(v, decimals=tick_decimals), 19) for v in ticks)
    plot_left = PAD_X + ticks_w + 16
    # Gridlines & tick labels
    for tv in ticks:
        gy = y_of(tv)
        is_zero = abs(tv) < 1e-9 and ymin < 0
        els.append(_line(plot_left, gy, W - PAD_X, gy, _pal()["text"] if is_zero else _pal()["grid"], 2.0 if is_zero else 1.2))
        els.append(_text(plot_left - 12, gy + 6, fmt_tick(tv, decimals=tick_decimals), size=19, anchor="end", fill=_pal()["muted_text"]))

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

    x_left = max(plot_left + 8, min(W * .16, PAD_X + text_width(xs[0],20) / 2))
    x_right = W - PAD_X - max(max_end_w + 22.0, min(W * .16, text_width(xs[-1],20) / 2), 50.0)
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
            if len(sg) == 1:
                px, py = sg[0]
                els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{color}"></circle>')
            if len(sg) >= 2:
                d_str = " ".join(
                    (f"M{px:.1f},{py:.1f}" if idx == 0 else f"L{px:.1f},{py:.1f}")
                    for idx, (px, py) in enumerate(sg)
                )
                els.append(
                    f'<path d="{d_str}" fill="none" stroke="{color}" stroke-width="{sw}" '
                    f'stroke-linejoin="round" stroke-linecap="round"{_dash(si)}></path>'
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
                f'stroke="{_pal()["text"]}" stroke-width="2"></circle>'
            )
            bw = text_width(ntxt, 17) + 16.0
            bh = 30.0
            bx = min(max(px - bw / 2.0, PAD_X), W - PAD_X - bw)
            by = py - 52.0
            if by < plot_top - 10.0:
                by = py + 18.0
            els.append(_rect(bx, by, bw, bh, _pal()["callout"]))
            els.append(_text(bx + 8.0, by + 21.0, ntxt, size=17, fill=_pal()["text"]))

    step = (x_right - x_left) / max(1, nx - 1)
    room = min(step, 2 * (x_left - PAD_X), 2 * (W - PAD_X - x_right))
    footer_y = _axis_labels(xs, [x_of(i) for i in range(nx)], room,
                            max([plot_bot] + end_y_used) + 34, els)
    foot_els, H = _render_footer(note, footer_y, W)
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

    if not xs or not series or any(len(s.get("values", [])) != len(xs) for s in series):
        raise ValueError("Each series must have one value per category (use null for missing values)")
    if any(v is not None and not math.isfinite(float(v)) for s in series for v in s["values"]):
        raise ValueError("Non-finite chart value")
    if not any(v is not None for s in series for v in s["values"]):
        raise ValueError("Chart must contain at least one numeric value")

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
# 8. waterfall  (成本拆解桥 / 利润桥 / 现金流增减)
# ---------------------------------------------------------------------------

def _render_waterfall(spec: dict[str, Any]) -> str:
    pal = _pal()
    W = _resolve_width(spec)
    raw = spec.get("steps") or spec.get("bars") or spec.get("rows") or spec.get("data") or []
    items = [x for x in raw if isinstance(x, dict) and (x.get("label") or x.get("name"))]
    if not items:
        raise ValueError("waterfall chart requires non-empty 'steps' (or 'bars'/'data')")

    unit = spec.get("unit") or ""
    note = spec.get("note")
    alt = spec.get("alt") or unit or "瀑布拆解图"
    decimals = spec.get("decimals", 2)
    prefix = str(spec.get("prefix") or "")
    suffix = str(spec.get("suffix") or "")

    # Compute running start/end values cleanly
    computed: list[dict[str, Any]] = []
    running = 0.0
    for idx, it in enumerate(items):
        kind = str(it.get("kind") or ("total" if idx == 0 else "delta")).lower()
        is_total = kind in ("total", "base", "subtotal") or bool(it.get("total"))
        val = float(it.get("value") if it.get("value") is not None else (it.get("end", 0) - it.get("start", 0)))
        if it.get("start") is not None and it.get("end") is not None:
            st, en = float(it["start"]), float(it["end"])
            delta = en - st
        elif is_total:
            st, en = 0.0, val
            delta = val
            running = val
        else:
            st = running
            en = running + val
            delta = val
            running = en
        computed.append({
            "label": str(it.get("label") or it.get("name")),
            "sub": str(it.get("sublabel") or it.get("sub") or ""),
            "st": st,
            "en": en,
            "delta": delta,
            "is_total": is_total,
            "color": it.get("color"),
            "highlight": bool(it.get("highlight")),
        })

    all_vals = [0.0] + [c["st"] for c in computed] + [c["en"] for c in computed]
    vmin, vmax = min(all_vals), max(all_vals)
    if vmin == vmax:
        vmax = vmin + 1.0
    y_lo, y_hi, ticks = nice_scale(vmin, vmax, target_ticks=5)
    y_hi = max(y_hi, vmax * 1.14)

    pad_l, pad_r = 96.0, 40.0
    plot_top = 104.0 if unit else 86.0
    plot_bot = 430.0
    def y_of(v: float) -> float:
        return plot_bot - ((v - y_lo) / (y_hi - y_lo)) * (plot_bot - plot_top)

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=pal["muted_text"]))

    # Gridlines
    for tv in ticks:
        if tv > y_hi:
            continue
        gy = y_of(tv)
        is_zero = abs(tv) < 1e-9
        els.append(_line(pad_l, gy, W - pad_r, gy, pal["text"] if is_zero else pal["grid"], 2.0 if is_zero else 1.2))
        els.append(_text(pad_l - 12.0, gy + 6.0, f"{prefix}{fmt_tick(tv)}{suffix}", size=17, fill=pal["muted_text"], anchor="end"))

    n = len(computed)
    slot = (W - pad_l - pad_r) / n
    bar_w = min(118.0, slot * 0.56)

    # Optional group highlight dashed zone
    gh = spec.get("group_highlight")
    if isinstance(gh, dict):
        si = max(0, int(gh.get("start_idx", 1)))
        ei = min(n - 1, int(gh.get("end_idx", max(1, n - 2))))
        if si <= ei:
            gx1 = pad_l + si * slot + (slot - bar_w) / 2.0 - 12.0
            gx2 = pad_l + ei * slot + (slot + bar_w) / 2.0 + 12.0
            els.append(
                f'<rect x="{gx1:.1f}" y="{plot_top - 8.0:.1f}" width="{gx2 - gx1:.1f}" '
                f'height="{plot_bot - plot_top + 8.0:.1f}" rx="8" fill="{pal["alert"]}" fill-opacity="0.06" '
                f'stroke="{pal["alert"]}" stroke-dasharray="5 4" stroke-opacity="0.5"></rect>'
            )
            if gh.get("label"):
                els.append(_text((gx1 + gx2) / 2.0, plot_top + 16.0, str(gh["label"]), size=16, fill=pal["alert"], anchor="middle", weight=700))

    prev_x = None
    prev_y = None
    for i, c in enumerate(computed):
        cx = pad_l + (i + 0.5) * slot
        bx = cx - bar_w / 2.0
        y1, y2 = y_of(max(c["st"], c["en"])), y_of(min(c["st"], c["en"]))
        bh = max(4.0, y2 - y1)
        if prev_x is not None:
            conn_y = y_of(c["en"]) if c["is_total"] else prev_y
            els.append(f'<line x1="{prev_x:.1f}" y1="{conn_y:.1f}" x2="{bx:.1f}" y2="{conn_y:.1f}" stroke="{pal["muted"]}" stroke-width="1.2" stroke-dasharray="4 3"></line>')

        if c["color"]:
            col = resolve_color(c["color"])
        elif c["is_total"]:
            col = pal["accent"]
        elif c["highlight"]:
            col = pal["alert"]
        elif c["delta"] < 0:
            col = pal["alert"]
        else:
            col = pal["light"] if i % 2 == 1 else pal["ink"]

        els.append(f'<rect x="{bx:.1f}" y="{y1:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="3" fill="{col}"></rect>')
        if c["is_total"]:
            vtxt = f"{prefix}{fmt_num(c['en'], decimals=decimals)}{suffix}"
        else:
            sign = "+" if c["delta"] >= 0 else "-"
            vtxt = f"{sign}{prefix}{fmt_num(abs(c['delta']), decimals=decimals)}{suffix}"
        els.append(_text(cx, y1 - 10.0, vtxt, size=18, fill=col if not c["is_total"] else pal["text"], anchor="middle", weight=700))
        els.append(_text(cx, plot_bot + 28.0, c["label"], size=17, fill=pal["text"], anchor="middle", weight=700))
        if c["sub"]:
            els.append(_text(cx, plot_bot + 50.0, c["sub"], size=15, fill=pal["muted_text"], anchor="middle"))
        prev_x = bx + bar_w
        prev_y = y_of(c["en"])

    foot_els, H = _render_footer(note, plot_bot + 76.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 9. funnel  (供需漏斗 / 转化衰减图)
# ---------------------------------------------------------------------------

def _render_funnel(spec: dict[str, Any]) -> str:
    pal = _pal()
    W = _resolve_width(spec)
    raw = spec.get("stages") or spec.get("rows") or spec.get("data") or []
    stages = [x for x in raw if isinstance(x, dict) and (x.get("label") or x.get("name")) and x.get("value") is not None]
    if not stages:
        raise ValueError("funnel chart requires non-empty 'stages' (or 'rows'/'data')")

    unit = spec.get("unit") or ""
    note = spec.get("note")
    alt = spec.get("alt") or unit or "漏斗衰减图"
    suffix = str(spec.get("suffix") or "")
    decimals = spec.get("decimals", 1)

    vmax = max(abs(float(s["value"])) for s in stages) or 1.0
    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=pal["muted_text"]))

    cx = W * 0.45
    max_w = W * 0.40
    y0 = 84.0
    row_h = 66.0
    gap = 12.0
    tones = [pal["ink"], pal["accent"], pal["light"], "#2d8a8a", pal["alert"]]

    for i, s in enumerate(stages):
        y = y0 + i * (row_h + gap)
        val = float(s["value"])
        w = max(140.0, (abs(val) / vmax) * max_w)
        is_cmp = bool(s.get("compare"))
        col = resolve_color(s.get("color")) if s.get("color") else (pal["alert"] if is_cmp else tones[min(i, len(tones) - 1)])

        if is_cmp:
            els.append(f'<line x1="{PAD_X}" y1="{y - 6.0:.1f}" x2="{W - PAD_X}" y2="{y - 6.0:.1f}" stroke="{pal["alert"]}" stroke-width="1.3" stroke-dasharray="6 4" stroke-opacity="0.65"></line>')
            bx = cx - w / 2.0
            els.append(f'<rect x="{bx:.1f}" y="{y + 4.0:.1f}" width="{w:.1f}" height="{row_h - 8.0:.1f}" rx="6" fill="{col}"></rect>')
        else:
            if i < len(stages) - 1 and not stages[i + 1].get("compare"):
                nw = max(140.0, (abs(float(stages[i + 1]["value"])) / vmax) * max_w)
            else:
                nw = w * 0.90
            pts = f"{cx - w / 2.0:.1f},{y:.1f} {cx + w / 2.0:.1f},{y:.1f} {cx + nw / 2.0:.1f},{y + row_h:.1f} {cx - nw / 2.0:.1f},{y + row_h:.1f}"
            els.append(f'<polygon points="{pts}" fill="{col}" fill-opacity="0.94"></polygon>')

        ty = y + row_h / 2.0 + 4.0
        vtxt = f"{fmt_num(val, decimals=decimals)}{suffix}"
        pct = str(s.get("pct") or f"{(val / vmax * 100):.0f}%")
        els.append(_text(cx, ty - 6.0, vtxt, size=22, fill="#ffffff", anchor="middle", weight=700))
        els.append(_text(cx, ty + 16.0, pct, size=14, fill="#e5e7eb", anchor="middle"))
        els.append(_text(PAD_X, ty + 2.0, str(s.get("label") or s.get("name")), size=18, fill=pal["text"], weight=700))
        desc = str(s.get("desc") or s.get("note") or "")
        if desc:
            els.append(_text(cx + max_w / 2.0 + 28.0, ty + 2.0, desc, size=16, fill=pal["sub"]))

    bottom_y = y0 + len(stages) * (row_h + gap) + 12.0
    foot_els, H = _render_footer(note, bottom_y, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 10. scatter  (散点 / 四象限气泡图)
# ---------------------------------------------------------------------------

def _render_scatter(spec: dict[str, Any]) -> str:
    pal = _pal()
    W = _resolve_width(spec)
    raw = spec.get("points") or spec.get("data") or []
    pts = [p for p in raw if isinstance(p, dict) and p.get("x") is not None and p.get("y") is not None]
    if not pts:
        raise ValueError("scatter chart requires non-empty 'points' (or 'data') with x and y")

    unit = spec.get("unit") or ""
    note = spec.get("note")
    alt = spec.get("alt") or unit or "散点象限图"
    x_label = str(spec.get("x_label") or "")
    y_label = str(spec.get("y_label") or "")

    xs = [float(p["x"]) for p in pts]
    ys = [float(p["y"]) for p in pts]
    x_lo, x_hi, xt = nice_scale(min(xs), max(xs), target_ticks=5)
    y_lo, y_hi, yt = nice_scale(min(ys), max(ys), target_ticks=5)
    if x_lo == x_hi:
        x_hi = x_lo + 1.0
    if y_lo == y_hi:
        y_hi = y_lo + 1.0

    pad_l, pad_r, top, bot = 92.0, 56.0, 96.0, 440.0
    def x_of(v: float) -> float:
        return pad_l + ((v - x_lo) / (x_hi - x_lo)) * (W - pad_l - pad_r)
    def y_of(v: float) -> float:
        return bot - ((v - y_lo) / (y_hi - y_lo)) * (bot - top)

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=pal["muted_text"]))

    for tv in yt:
        gy = y_of(tv)
        els.append(_line(pad_l, gy, W - pad_r, gy, pal["grid"], 1.1))
        els.append(_text(pad_l - 10.0, gy + 5.0, fmt_tick(tv), size=16, fill=pal["muted_text"], anchor="end"))
    for tv in xt:
        gx = x_of(tv)
        els.append(_line(gx, top, gx, bot, pal["grid"], 1.1))
        els.append(_text(gx, bot + 24.0, fmt_tick(tv), size=16, fill=pal["muted_text"], anchor="middle"))

    # Optional reference crosshairs
    if spec.get("x_ref") is not None:
        xr = x_of(float(spec["x_ref"]))
        els.append(f'<line x1="{xr:.1f}" y1="{top}" x2="{xr:.1f}" y2="{bot}" stroke="{pal["sub"]}" stroke-width="1.5" stroke-dasharray="6 4"></line>')
    if spec.get("y_ref") is not None:
        yr = y_of(float(spec["y_ref"]))
        els.append(f'<line x1="{pad_l}" y1="{yr:.1f}" x2="{W - pad_r}" y2="{yr:.1f}" stroke="{pal["sub"]}" stroke-width="1.5" stroke-dasharray="6 4"></line>')

    quads = spec.get("quadrants")
    if isinstance(quads, list) and len(quads) == 4:
        qpos = [(pad_l + 14, top + 22, "start"), (W - pad_r - 14, top + 22, "end"), (pad_l + 14, bot - 12, "start"), (W - pad_r - 14, bot - 12, "end")]
        for qtxt, (qx, qy, qa) in zip(quads, qpos):
            els.append(_text(qx, qy, str(qtxt), size=15, fill=pal["muted_text"], anchor=qa, weight=700))

    els.append(_line(pad_l, bot, W - pad_r, bot, pal["text"], 1.8))
    els.append(_line(pad_l, top, pad_l, bot, pal["text"], 1.8))

    for p in pts:
        px, py = x_of(float(p["x"])), y_of(float(p["y"]))
        r = max(7.0, min(26.0, float(p.get("r", 10.0))))
        col = resolve_color(p.get("color"), "alert" if p.get("highlight") else "accent")
        els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{col}" fill-opacity="0.82" stroke="#ffffff" stroke-width="2"></circle>')
        lab = str(p.get("label") or "")
        if lab:
            els.append(_text(px, py - r - 7.0, lab, size=16, fill=pal["text"], anchor="middle", weight=700 if p.get("highlight") else 400))

    if x_label:
        els.append(_text((pad_l + W - pad_r) / 2.0, bot + 52.0, x_label, size=17, fill=pal["sub"], anchor="middle", weight=700))
    if y_label:
        els.append(_text(PAD_X, top - 16.0, y_label, size=16, fill=pal["sub"], weight=700))

    foot_els, H = _render_footer(note, bot + 76.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 11. donut  (环形占比图 + 右侧结构明细)
# ---------------------------------------------------------------------------

def _render_donut(spec: dict[str, Any]) -> str:
    pal = _pal()
    W = _resolve_width(spec)
    raw = spec.get("slices") or spec.get("segments") or spec.get("data") or []
    slices = [s for s in raw if isinstance(s, dict) and s.get("value") is not None and float(s["value"]) > 0]
    if not slices:
        raise ValueError("donut chart requires non-empty positive 'slices' (or 'segments'/'data')")

    unit = spec.get("unit") or ""
    note = spec.get("note")
    alt = spec.get("alt") or unit or "环形占比图"
    total = sum(float(s["value"]) for s in slices)
    suffix = str(spec.get("suffix") or "")
    decimals = spec.get("decimals", 1)

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=pal["muted_text"]))

    cx, cy = W * 0.28, 255.0
    r_out, r_in = 148.0, 86.0
    colors = [pal["accent"], pal["alert"], pal["ink"], pal["light"], pal["muted"], "#5c7a89"]

    angle = -math.pi / 2.0
    for i, s in enumerate(slices):
        val = float(s["value"])
        frac = val / total
        sweep = max(0.01, frac * 2.0 * math.pi)
        end_a = angle + sweep
        large = 1 if sweep > math.pi else 0
        x1, y1 = cx + r_out * math.cos(angle), cy + r_out * math.sin(angle)
        x2, y2 = cx + r_out * math.cos(end_a), cy + r_out * math.sin(end_a)
        x3, y3 = cx + r_in * math.cos(end_a), cy + r_in * math.sin(end_a)
        x4, y4 = cx + r_in * math.cos(angle), cy + r_in * math.sin(angle)
        col = resolve_color(s.get("color")) if s.get("color") else colors[i % len(colors)]
        d_path = (
            f"M {x1:.1f} {y1:.1f} A {r_out:.1f} {r_out:.1f} 0 {large} 1 {x2:.1f} {y2:.1f} "
            f"L {x3:.1f} {y3:.1f} A {r_in:.1f} {r_in:.1f} 0 {large} 0 {x4:.1f} {y4:.1f} Z"
        )
        els.append(f'<path d="{d_path}" fill="{col}" stroke="{pal["bg"]}" stroke-width="2.5"></path>')
        angle = end_a

    c_val = str(spec.get("center_value") or f"{fmt_num(total, decimals=decimals)}{suffix}")
    c_lab = str(spec.get("center_label") or "合计")
    els.append(_text(cx, cy + 4.0, c_val, size=30, fill=pal["text"], anchor="middle", weight=700))
    els.append(_text(cx, cy + 30.0, c_lab, size=16, fill=pal["muted_text"], anchor="middle"))

    # Right-side breakdown table
    lx = W * 0.54
    ly = 116.0
    row_step = max(46.0, min(64.0, 290.0 / max(len(slices), 1)))
    for i, s in enumerate(slices):
        y = ly + i * row_step
        val = float(s["value"])
        pct = val / total * 100.0
        col = resolve_color(s.get("color")) if s.get("color") else colors[i % len(colors)]
        els.append(_rect(lx, y - 14.0, 18.0, 18.0, col))
        els.append(_text(lx + 28.0, y + 1.0, str(s.get("label") or s.get("name")), size=18, fill=pal["text"], weight=700))
        vstr = f"{fmt_num(val, decimals=decimals)}{suffix}（{pct:.1f}%）"
        els.append(_text(W - PAD_X, y + 1.0, vstr, size=18, fill=col, anchor="end", weight=700))
        if s.get("note"):
            els.append(_text(lx + 28.0, y + 23.0, str(s["note"]), size=14, fill=pal["muted_text"]))
        els.append(_line(lx, y + row_step - 18.0, W - PAD_X, y + row_step - 18.0, pal["grid"], 0.9))

    foot_els, H = _render_footer(note, max(428.0, ly + len(slices) * row_step + 12.0), W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# 12. infographic / compare_cards  (双栏机制流程图与方案对比卡)
# ---------------------------------------------------------------------------

def _render_infographic(spec: dict[str, Any]) -> str:
    pal = _pal()
    W = _resolve_width(spec)
    left_nodes = spec.get("left_steps") or spec.get("left_nodes") or spec.get("steps") or []
    right_cards = spec.get("right_cards") or spec.get("cards") or []
    if not left_nodes and not right_cards:
        raise ValueError("infographic requires 'left_steps'/'left_nodes' or 'right_cards'/'cards'")

    unit = spec.get("unit") or ""
    note = spec.get("note")
    alt = spec.get("alt") or unit or "机制对比信息图"
    left_title = str(spec.get("left_title") or "核心机制流程")

    els: list[str] = []
    if unit:
        els.append(_text(PAD_X, 44.0, unit, size=19, fill=pal["muted_text"]))

    top_y = 76.0
    col_gap = 28.0
    left_w = (W - 2 * PAD_X - col_gap) * 0.46 if right_cards else (W - 2 * PAD_X)
    right_x = PAD_X + left_w + col_gap
    right_w = W - PAD_X - right_x

    # Left panel: vertical flow cards with arrows
    left_bottom = top_y
    if left_nodes:
        node_h = 74.0
        node_gap = 24.0
        panel_h = 56.0 + len(left_nodes) * node_h + max(0, len(left_nodes) - 1) * node_gap + 20.0
        els.append(f'<rect x="{PAD_X}" y="{top_y}" width="{left_w:.1f}" height="{panel_h:.1f}" rx="10" fill="#ffffff" stroke="{pal["grid"]}" stroke-width="1.4"></rect>')
        els.append(_text(PAD_X + 20.0, top_y + 34.0, left_title, size=19, fill=pal["accent"], weight=700))
        cy = top_y + 56.0
        for idx, nd in enumerate(left_nodes):
            title = str(nd.get("title") or nd.get("label") or nd) if isinstance(nd, dict) else str(nd)
            detail = str(nd.get("detail") or nd.get("text") or "") if isinstance(nd, dict) else ""
            tone = resolve_color(nd.get("color"), "alert" if (isinstance(nd, dict) and nd.get("highlight")) else "accent") if isinstance(nd, dict) else pal["accent"]
            els.append(f'<rect x="{PAD_X + 20.0}" y="{cy:.1f}" width="{left_w - 40.0:.1f}" height="{node_h:.1f}" rx="8" fill="{pal["bg"]}" stroke="{tone}" stroke-width="1.6"></rect>')
            els.append(_rect(PAD_X + 20.0, cy, 6.0, node_h, tone))
            els.append(_text(PAD_X + 38.0, cy + 28.0, title, size=17, fill=pal["text"], weight=700))
            if detail:
                els.append(_text(PAD_X + 38.0, cy + 54.0, detail[:44], size=15, fill=pal["sub"]))
            if idx < len(left_nodes) - 1:
                mx = PAD_X + left_w / 2.0
                els.append(_line(mx, cy + node_h, mx, cy + node_h + node_gap - 4.0, pal["muted"], 1.8))
                els.append(f'<polygon points="{mx - 6:.1f},{cy + node_h + node_gap - 8:.1f} {mx + 6:.1f},{cy + node_h + node_gap - 8:.1f} {mx:.1f},{cy + node_h + node_gap:.1f}" fill="{pal["muted"]}"></polygon>')
            cy += node_h + node_gap
        left_bottom = top_y + panel_h

    # Right panel: stacked comparison cards
    right_bottom = top_y
    if right_cards:
        ry = top_y
        for idx, card in enumerate(right_cards):
            if not isinstance(card, dict):
                continue
            ctitle = str(card.get("title") or f"方案 {idx + 1}")
            bullets = [str(b) for b in (card.get("bullets") or card.get("items") or []) if str(b).strip()][:5]
            cfoot = str(card.get("footer") or "")
            tone = resolve_color(card.get("color"), "ink" if idx % 2 == 0 else "accent")
            ch = 52.0 + len(bullets) * 30.0 + (28.0 if cfoot else 12.0)
            els.append(f'<rect x="{right_x:.1f}" y="{ry:.1f}" width="{right_w:.1f}" height="{ch:.1f}" rx="10" fill="#ffffff" stroke="{tone}" stroke-width="1.6"></rect>')
            els.append(f'<rect x="{right_x:.1f}" y="{ry:.1f}" width="{right_w:.1f}" height="40" rx="10" fill="{tone}"></rect>')
            els.append(f'<rect x="{right_x:.1f}" y="{ry + 28:.1f}" width="{right_w:.1f}" height="12" fill="{tone}"></rect>')
            els.append(_text(right_x + 18.0, ry + 27.0, ctitle, size=18, fill="#ffffff", weight=700))
            by = ry + 66.0
            for b in bullets:
                els.append(_text(right_x + 18.0, by, f"• {b[:46]}", size=16, fill=pal["text"]))
                by += 30.0
            if cfoot:
                els.append(_text(right_x + 18.0, by + 4.0, cfoot[:50], size=14, fill=pal["muted_text"]))
            ry += ch + 18.0
        right_bottom = ry - 18.0

    foot_els, H = _render_footer(note, max(left_bottom, right_bottom) + 22.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# Editorial Infographic Renderers (Visual Capitalist × FT/Economist style)
# ---------------------------------------------------------------------------

def _render_relay(spec: dict[str, Any]) -> str:
    """产业链卡点接力图（3–5 节点横向阶梯卡 + 上下游方向轴 + 底部关键读数条）。"""
    pal = _pal()
    W = 1200
    stages = spec.get("stages") or spec.get("nodes") or spec.get("items") or []
    if not stages:
        raise ValueError("relay infographic requires non-empty 'stages'")
    stages = [s for s in stages if isinstance(s, dict)][:5]
    if not stages:
        raise ValueError("relay infographic 'stages' has no valid dicts")

    title = str(spec.get("title") or spec.get("unit") or "").strip()
    subtitle = str(spec.get("subtitle") or "").strip()
    left_dir = str(spec.get("left_label") or "上游供给与器件").strip()
    right_dir = str(spec.get("right_label") or "下游交付与验收").strip()
    callout = str(spec.get("callout") or "").strip()
    note = spec.get("note")
    alt = str(spec.get("alt") or title or "产业链卡点接力信息图")

    els: list[str] = []
    y = 42.0
    if title:
        els.append(_text(PAD_X, y, title[:48], size=26, fill=pal["text"], weight=700))
        y += 30.0
    if subtitle:
        els.append(_text(PAD_X, y, subtitle[:76], size=16, fill=pal["sub"]))
        y += 28.0
    else:
        y += 8.0

    # Direction axis
    els.append(_text(PAD_X, y, left_dir, size=14, fill=pal["accent"], weight=700))
    els.append(_text(W - PAD_X - 16.0, y, right_dir, size=14, fill=pal["alert"], anchor="end", weight=700))
    axis_y = y + 8.0
    els.append(_line(PAD_X, axis_y, W - PAD_X - 12.0, axis_y, pal["accent"], 1.8))
    els.append(f'<polygon points="{W - PAD_X - 12:.1f},{axis_y - 5:.1f} {W - PAD_X:.1f},{axis_y:.1f} {W - PAD_X - 12:.1f},{axis_y + 5:.1f}" fill="{pal["accent"]}"></polygon>')

    # Cards
    n = len(stages)
    gap = 20.0
    card_w = (W - 2 * PAD_X - gap * (n - 1)) / n
    card_y = axis_y + 20.0
    card_h = 248.0
    tones = ["accent", "ink", "light", "alert", "sub"]

    for i, st in enumerate(stages):
        cx = PAD_X + i * (card_w + gap)
        tone = resolve_color(st.get("color"), tones[i % len(tones)])
        num = str(st.get("num") or f"{i + 1:02d}")
        name = str(st.get("name") or st.get("label") or f"环节 {i + 1}")
        tag = str(st.get("tag") or "").strip()
        metric = str(st.get("metric") or st.get("value") or "")
        detail = str(st.get("detail") or st.get("sub") or "")

        els.append(f'<rect x="{cx:.1f}" y="{card_y:.1f}" width="{card_w:.1f}" height="{card_h:.1f}" rx="8" fill="#ffffff" stroke="{pal["grid"]}" stroke-width="1.4"></rect>')
        els.append(f'<rect x="{cx:.1f}" y="{card_y:.1f}" width="{card_w:.1f}" height="40" rx="8" fill="{tone}"></rect>')
        els.append(f'<rect x="{cx:.1f}" y="{card_y + 28:.1f}" width="{card_w:.1f}" height="12" fill="{tone}"></rect>')
        els.append(_text(cx + 14.0, card_y + 27.0, f"{num} · {name[:12]}", size=16, fill="#ffffff", weight=700))

        inner_y = card_y + 62.0
        if tag:
            tw = min(card_w - 28.0, max(76.0, text_width(tag, 13) + 20.0))
            els.append(f'<rect x="{cx + 14:.1f}" y="{inner_y - 16:.1f}" width="{tw:.1f}" height="24" rx="4" fill="{pal["bg"]}" stroke="{tone}" stroke-width="1.1"></rect>')
            els.append(_text(cx + 14.0 + tw / 2.0, inner_y + 1.0, tag[:10], size=13, fill=tone, anchor="middle", weight=700))
            inner_y += 38.0
        else:
            inner_y += 12.0

        els.append(_text(cx + 14.0, inner_y + 14.0, metric[:14], size=28, fill=pal["text"], weight=700))
        els.append(_line(cx + 14.0, inner_y + 30.0, cx + card_w - 14.0, inner_y + 30.0, pal["grid"], 1.0))

        d_lines = wrap_text(detail, card_w - 28.0, 14)[:3]
        dy = inner_y + 54.0
        for dl in d_lines:
            els.append(_text(cx + 14.0, dy, dl, size=14, fill=pal["sub"]))
            dy += 22.0

        if i < n - 1:
            ax = cx + card_w + 4.0
            ay = card_y + card_h / 2.0
            els.append(f'<polygon points="{ax:.1f},{ay - 8:.1f} {ax + gap - 8:.1f},{ay:.1f} {ax:.1f},{ay + 8:.1f}" fill="{pal["muted"]}"></polygon>')

    bottom_y = card_y + card_h + 18.0
    if callout:
        els.append(f'<rect x="{PAD_X:.1f}" y="{bottom_y:.1f}" width="{W - 2 * PAD_X:.1f}" height="44" rx="6" fill="#ffffff" stroke="{pal["accent"]}" stroke-width="1.3"></rect>')
        els.append(_rect(PAD_X, bottom_y, 6.0, 44.0, pal["accent"]))
        els.append(_text(PAD_X + 18.0, bottom_y + 28.0, callout[:78], size=15, fill=pal["accent"], weight=700))
        bottom_y += 58.0

    foot_els, H = _render_footer(note, bottom_y + 10.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


def _render_prop_blocks(spec: dict[str, Any]) -> str:
    """面积比例块图（左一大块 + 右列 2–3 块，支持 dashed=True 虚线框标识或有/表外项）。"""
    pal = _pal()
    W = 1200
    primary = spec.get("primary") or {}
    secondary = spec.get("secondary") or spec.get("items") or []
    if not isinstance(primary, dict) or not primary.get("value"):
        raise ValueError("prop_blocks requires 'primary' dict with 'value'")
    secondary = [b for b in secondary if isinstance(b, dict)][:3]
    if not secondary:
        raise ValueError("prop_blocks requires non-empty 'secondary' list")

    title = str(spec.get("title") or spec.get("unit") or "").strip()
    subtitle = str(spec.get("subtitle") or "").strip()
    note = spec.get("note")
    alt = str(spec.get("alt") or title or "面积比例块信息图")

    els: list[str] = []
    y = 42.0
    if title:
        els.append(_text(PAD_X, y, title[:48], size=26, fill=pal["text"], weight=700))
        y += 30.0
    if subtitle:
        els.append(_text(PAD_X, y, subtitle[:78], size=16, fill=pal["sub"]))
        y += 28.0
    else:
        y += 10.0

    top_y = y + 6.0
    total_h = 310.0
    left_w = 560.0
    gap = 20.0
    right_x = PAD_X + left_w + gap
    right_w = W - PAD_X - right_x

    # Left primary block
    p_tone = resolve_color(primary.get("color"), "accent")
    els.append(f'<rect x="{PAD_X:.1f}" y="{top_y:.1f}" width="{left_w:.1f}" height="{total_h:.1f}" rx="8" fill="{p_tone}"></rect>')
    els.append(_text(PAD_X + 24.0, top_y + 38.0, str(primary.get("label") or "")[:36], size=16, fill="#e2e8f0", weight=600))
    els.append(_text(PAD_X + 24.0, top_y + 96.0, str(primary.get("value") or "")[:18], size=46, fill="#ffffff", weight=700))
    if primary.get("sub"):
        els.append(_text(PAD_X + 24.0, top_y + 132.0, str(primary["sub"])[:40], size=17, fill="#f1f5f9"))
    bullets = [str(b) for b in (primary.get("bullets") or []) if str(b).strip()][:3]
    if bullets:
        by = top_y + 162.0
        els.append(f'<rect x="{PAD_X + 24:.1f}" y="{by - 12:.1f}" width="{left_w - 48:.1f}" height="{len(bullets) * 28 + 18:.1f}" rx="6" fill="#ffffff" fill-opacity="0.12"></rect>')
        for b in bullets:
            els.append(_text(PAD_X + 38.0, by + 12.0, f"• {b[:38]}", size=15, fill="#ffffff"))
            by += 28.0
    if primary.get("footer"):
        els.append(_text(PAD_X + 24.0, top_y + total_h - 22.0, str(primary["footer"])[:42], size=14, fill=pal["callout"], weight=700))

    # Right column: top block (full right_w) + bottom 1 or 2 blocks side by side
    top_sec = secondary[0]
    rest_sec = secondary[1:]
    top_h = 148.0 if rest_sec else total_h
    t_tone = resolve_color(top_sec.get("color"), "alert")
    is_dashed = bool(top_sec.get("dashed"))
    dash_attr = ' stroke-dasharray="8 5"' if is_dashed else ""
    fill_bg = "#ffffff" if is_dashed else t_tone
    txt_main = t_tone if is_dashed else "#ffffff"
    txt_sub = pal["sub"] if is_dashed else "#f1f5f9"

    els.append(f'<rect x="{right_x:.1f}" y="{top_y:.1f}" width="{right_w:.1f}" height="{top_h:.1f}" rx="8" fill="{fill_bg}" stroke="{t_tone}" stroke-width="2"{dash_attr}></rect>')
    els.append(_text(right_x + 20.0, top_y + 32.0, str(top_sec.get("label") or "")[:36], size=15, fill=txt_main, weight=700))
    els.append(_text(right_x + 20.0, top_y + 82.0, str(top_sec.get("value") or "")[:16], size=36, fill=txt_main, weight=700))
    if top_sec.get("sub"):
        els.append(_text(right_x + 20.0, top_y + 112.0, str(top_sec["sub"])[:42], size=14, fill=txt_sub))
    if top_sec.get("footer"):
        els.append(_text(right_x + 20.0, top_y + top_h - 14.0, str(top_sec["footer"])[:44], size=13, fill=pal["muted_text"] if is_dashed else "#e2e8f0"))

    if rest_sec:
        bot_y = top_y + top_h + 16.0
        bot_h = total_h - top_h - 16.0
        m = len(rest_sec)
        bw = (right_w - 16.0 * (m - 1)) / m
        for idx, b in enumerate(rest_sec):
            bx = right_x + idx * (bw + 16.0)
            btone = resolve_color(b.get("color"), "ink" if idx == 0 else "accent")
            outlined = bool(b.get("outlined"))
            bfill = "#ffffff" if outlined else btone
            btxt = btone if outlined else "#ffffff"
            bsub = pal["sub"] if outlined else "#e2e8f0"
            els.append(f'<rect x="{bx:.1f}" y="{bot_y:.1f}" width="{bw:.1f}" height="{bot_h:.1f}" rx="8" fill="{bfill}" stroke="{btone}" stroke-width="1.8"></rect>')
            els.append(_text(bx + 16.0, bot_y + 30.0, str(b.get("label") or "")[:20], size=14, fill=pal["muted_text"] if outlined else "#e2e8f0", weight=600))
            els.append(_text(bx + 16.0, bot_y + 76.0, str(b.get("value") or "")[:14], size=32, fill=btxt, weight=700))
            if b.get("sub"):
                els.append(_text(bx + 16.0, bot_y + 106.0, str(b["sub"])[:22], size=14, fill=bsub))
            if b.get("footer"):
                els.append(_text(bx + 16.0, bot_y + bot_h - 14.0, str(b["footer"])[:22], size=13, fill=pal["muted_text"] if outlined else "#cbd5e1"))

    foot_els, H = _render_footer(note, top_y + total_h + 24.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


def _render_split_mirror(spec: dict[str, Any]) -> str:
    """量价镜像对比（上下 100% 镜像条）+ 可选底部多因子归因堆叠条。"""
    pal = _pal()
    W = 1200
    rows = spec.get("rows") or []
    if len(rows) < 2:
        raise ValueError("split_mirror requires at least 2 'rows'")

    title = str(spec.get("title") or spec.get("unit") or "").strip()
    subtitle = str(spec.get("subtitle") or "").strip()
    section1 = str(spec.get("section1_title") or "① 份额结构对照").strip()
    highlight_note = str(spec.get("highlight_note") or "").strip()
    attribution = spec.get("attribution") or {}
    note = spec.get("note")
    alt = str(spec.get("alt") or title or "量价镜像对比信息图")

    els: list[str] = []
    y = 42.0
    if title:
        els.append(_text(PAD_X, y, title[:48], size=26, fill=pal["text"], weight=700))
        y += 30.0
    if subtitle:
        els.append(_text(PAD_X, y, subtitle[:78], size=16, fill=pal["sub"]))
        y += 30.0
    else:
        y += 10.0

    els.append(_text(PAD_X, y + 6.0, section1, size=16, fill=pal["text"], weight=700))
    y += 24.0

    label_w = 148.0
    bar_x = PAD_X + label_w
    bar_w = W - PAD_X - bar_x
    bar_h = 46.0
    for idx, r in enumerate(rows[:3]):
        if not isinstance(r, dict):
            continue
        rlabel = str(r.get("label") or f"维度 {idx + 1}")
        lpct = max(1.0, min(99.0, float(r.get("left_pct", 50))))
        rpct = 100.0 - lpct
        lw = bar_w * (lpct / 100.0)
        rw = bar_w - lw - 3.0
        l_color = resolve_color(r.get("left_color"), "ink")
        r_color = resolve_color(r.get("right_color"), "accent")
        l_txt = str(r.get("left_label") or f"{lpct:.0f}%")
        r_txt = str(r.get("right_label") or f"{rpct:.0f}%")

        els.append(_text(PAD_X, y + 29.0, rlabel[:10], size=16, fill=pal["sub"], weight=700))
        els.append(_rect(bar_x, y, lw, bar_h, l_color))
        els.append(_rect(bar_x + lw + 3.0, y, max(2.0, rw), bar_h, r_color))
        if lw >= 90:
            els.append(_text(bar_x + lw / 2.0, y + 29.0, l_txt[:24], size=16, fill="#ffffff", anchor="middle", weight=700))
        if rw >= 90:
            els.append(_text(bar_x + lw + 3.0 + rw / 2.0, y + 29.0, r_txt[:28], size=16, fill="#ffffff", anchor="middle", weight=700))
        y += bar_h + 18.0

    if highlight_note:
        els.append(_text(bar_x, y + 4.0, highlight_note[:76], size=14, fill=pal["muted_text"]))
        y += 26.0

    # Optional bottom attribution bar
    attr_items = attribution.get("items") if isinstance(attribution, dict) else None
    if isinstance(attr_items, list) and attr_items:
        els.append(_line(PAD_X, y + 4.0, W - PAD_X, y + 4.0, pal["grid"], 1.2))
        y += 32.0
        atitle = str(attribution.get("title") or "② 变动归因拆解")
        asub = str(attribution.get("period") or "")
        els.append(_text(PAD_X, y, atitle[:56], size=16, fill=pal["text"], weight=700))
        if asub:
            els.append(_text(W - PAD_X, y, asub[:28], size=14, fill=pal["muted_text"], anchor="end"))
        y += 18.0

        total_v = sum(max(0.01, float(it.get("value", 0))) for it in attr_items if isinstance(it, dict))
        ax = PAD_X
        aw_total = W - 2 * PAD_X
        ah = 44.0
        tones = ["accent", "ink", "light", "muted", "alert"]
        callout_x = None
        callout_text = str(attribution.get("callout") or "").strip()

        for i, it in enumerate(attr_items):
            if not isinstance(it, dict):
                continue
            v = max(0.01, float(it.get("value", 0)))
            seg_w = max(8.0, aw_total * (v / total_v) - 2.0)
            tone = resolve_color(it.get("color"), tones[i % len(tones)])
            els.append(_rect(ax, y, seg_w, ah, tone))
            seg_lbl = str(it.get("label") or "")
            if seg_w >= 110 and seg_lbl:
                els.append(_text(ax + seg_w / 2.0, y + 28.0, seg_lbl[:16], size=15, fill="#ffffff", anchor="middle", weight=700))
            if it.get("highlight"):
                callout_x = ax + seg_w / 2.0
            ax += seg_w + 2.0
        y += ah + 14.0
        if callout_text:
            if callout_x is not None:
                els.append(_line(callout_x, y - 14.0, callout_x, y + 6.0, pal["alert"], 1.8))
            els.append(_text(W - PAD_X, y + 22.0, callout_text[:72], size=15, fill=pal["alert"], anchor="end", weight=700))
            y += 34.0

    foot_els, H = _render_footer(note, y + 14.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


def _render_funnel_split(spec: dict[str, Any]) -> str:
    """左总量比例拆解（堆叠条 + 2×2 卡片）+ 右三级折损漏斗。"""
    pal = _pal()
    W = 1200
    left_parts = spec.get("left_parts") or []
    right_stages = spec.get("right_stages") or []
    if not left_parts or not right_stages:
        raise ValueError("funnel_split requires non-empty 'left_parts' and 'right_stages'")

    title = str(spec.get("title") or spec.get("unit") or "").strip()
    subtitle = str(spec.get("subtitle") or "").strip()
    left_title = str(spec.get("left_title") or "总量结构拆解").strip()
    right_title = str(spec.get("right_title") or "三级转化漏斗").strip()
    note = spec.get("note")
    alt = str(spec.get("alt") or title or "比例转化漏斗信息图")

    els: list[str] = []
    y = 42.0
    if title:
        els.append(_text(PAD_X, y, title[:48], size=26, fill=pal["text"], weight=700))
        y += 30.0
    if subtitle:
        els.append(_text(PAD_X, y, subtitle[:78], size=16, fill=pal["sub"]))
        y += 30.0
    else:
        y += 10.0

    top_y = y + 8.0
    left_w = 550.0
    div_x = PAD_X + left_w + 26.0
    right_x = div_x + 26.0
    right_w = W - PAD_X - right_x

    # Left: stacked bar + 2x2 metric cards
    els.append(_text(PAD_X, top_y, left_title[:32], size=16, fill=pal["accent"], weight=700))
    bar_y = top_y + 16.0
    bar_h = 50.0
    total_v = sum(max(0.01, float(it.get("value", 0))) for it in left_parts if isinstance(it, dict))
    tones = ["accent", "ink", "light", "muted"]
    bx = PAD_X
    for i, pt in enumerate(left_parts[:4]):
        v = max(0.01, float(pt.get("value", 0)))
        sw = max(14.0, left_w * (v / total_v) - 2.0)
        tone = resolve_color(pt.get("color"), tones[i % len(tones)])
        els.append(_rect(bx, bar_y, sw, bar_h, tone))
        if sw >= 42:
            txt_c = pal["text"] if tone == pal["muted"] else "#ffffff"
            els.append(_text(bx + sw / 2.0, bar_y + 31.0, str(pt.get("short") or pt.get("display") or ""), size=15, fill=txt_c, anchor="middle", weight=700))
        bx += sw + 2.0

    # 2x2 cards
    cy0 = bar_y + bar_h + 22.0
    cw = (left_w - 16.0) / 2.0
    ch = 84.0
    for i, pt in enumerate(left_parts[:4]):
        col = i % 2
        row = i // 2
        cx = PAD_X + col * (cw + 16.0)
        cy = cy0 + row * (ch + 16.0)
        tone = resolve_color(pt.get("color"), tones[i % len(tones)])
        els.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="6" fill="#ffffff" stroke="{pal["grid"]}" stroke-width="1.2"></rect>')
        els.append(_rect(cx, cy, 6.0, ch, tone))
        els.append(_text(cx + 18.0, cy + 28.0, str(pt.get("label") or "")[:16], size=14, fill=pal["muted_text"]))
        els.append(_text(cx + 18.0, cy + 64.0, str(pt.get("display") or "")[:12], size=26, fill=tone if tone != pal["muted"] else pal["sub"], weight=700))
        if pt.get("pct"):
            els.append(_text(cx + cw - 14.0, cy + 64.0, str(pt["pct"])[:12], size=15, fill=pal["sub"], anchor="end"))

    left_bottom = cy0 + 2 * ch + 16.0
    els.append(f'<line x1="{div_x:.1f}" y1="{top_y - 10:.1f}" x2="{div_x:.1f}" y2="{left_bottom:.1f}" stroke="{pal["grid"]}" stroke-dasharray="5 5" stroke-width="1.2"></line>')

    # Right: funnel stages
    els.append(_text(right_x, top_y, right_title[:32], size=16, fill=pal["alert"], weight=700))
    fy = top_y + 18.0
    stage_tones = ["muted", "ink", "alert", "accent"]
    n_st = len(right_stages[:4])
    for i, st in enumerate(right_stages[:4]):
        frac = 1.0 - i * (0.48 / max(1, n_st - 1))
        fw = right_w * frac
        fx = right_x + (right_w - fw) / 2.0
        fh = 62.0
        tone = resolve_color(st.get("color"), stage_tones[i % len(stage_tones)])
        txt_c = pal["text"] if tone == pal["muted"] else "#ffffff"
        sub_c = pal["sub"] if tone == pal["muted"] else "#f1f5f9"
        els.append(f'<rect x="{fx:.1f}" y="{fy:.1f}" width="{fw:.1f}" height="{fh:.1f}" rx="6" fill="{tone}"></rect>')
        els.append(_text(fx + 16.0, fy + 24.0, str(st.get("label") or "")[:18], size=14, fill=sub_c))
        els.append(_text(fx + 16.0, fy + 50.0, str(st.get("display") or "")[:14], size=22, fill=txt_c, weight=700))
        if st.get("pct"):
            els.append(_text(fx + fw - 16.0, fy + 40.0, str(st["pct"])[:12], size=18, fill=txt_c, anchor="end", weight=700))
        if i < n_st - 1 and st.get("drop_note"):
            els.append(_text(right_x + right_w / 2.0, fy + fh + 21.0, str(st["drop_note"])[:28], size=14, fill=pal["alert"] if i == n_st - 2 else pal["sub"], anchor="middle", weight=600))
        fy += fh + (30.0 if i < n_st - 1 else 0.0)

    foot_els, H = _render_footer(note, max(left_bottom, fy) + 24.0, W)
    return _wrap_svg(W, H, alt, els + foot_els)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

INFOGRAPHIC_DEFAULT_FT_WARM = {
    "relay", "bottleneck_relay",
    "prop_blocks", "balance_blocks",
    "split_mirror", "volume_vs_spend",
    "funnel_split", "capacity_funnel",
}

RENDERERS = {
    "hbar": _render_hbar,
    "column": _render_column,
    "bar": _render_column,
    "line": _render_line,
    "dumbbell": _render_dumbbell,
    "stacked_hbar": _render_stacked_hbar,
    "stacked_column": _render_stacked_column,
    "bignum": _render_bignum,
    "waterfall": _render_waterfall,
    "funnel": _render_funnel,
    "scatter": _render_scatter,
    "donut": _render_donut,
    "infographic": _render_infographic,
    "compare_cards": _render_infographic,
    "relay": _render_relay,
    "bottleneck_relay": _render_relay,
    "prop_blocks": _render_prop_blocks,
    "balance_blocks": _render_prop_blocks,
    "split_mirror": _render_split_mirror,
    "volume_vs_spend": _render_split_mirror,
    "funnel_split": _render_funnel_split,
    "capacity_funnel": _render_funnel_split,
}


def render(spec: dict[str, Any]) -> str:
    """Render a chart spec dictionary into a deterministic SVG string."""
    if not isinstance(spec, dict):
        raise ValueError("Chart spec must be a dict")
    ctype = spec.get("type")
    if ctype == "column" and spec.get("rows") and not spec.get("series"):
        rows = spec["rows"]
        spec = {**spec, "x": [r["label"] for r in rows],
                "series": [{"values": [r["value"] for r in rows],
                            "labels": [r.get("text") for r in rows]}]}
    if ctype not in RENDERERS:
        raise ValueError(f"Unsupported chart type: {ctype!r} (supported: {', '.join(RENDERERS)})")
    default_theme = "ft_warm" if ctype in INFOGRAPHIC_DEFAULT_FT_WARM else "house"
    theme_name = str(spec.get("theme") or default_theme).strip().lower()
    prev_pal = getattr(_THEME_TLS, "pal", None)
    _THEME_TLS.pal = THEMES.get(theme_name, PALETTE)
    try:
        return RENDERERS[ctype](spec)
    finally:
        if prev_pal is None:
            if hasattr(_THEME_TLS, "pal"):
                delattr(_THEME_TLS, "pal")
        else:
            _THEME_TLS.pal = prev_pal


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
