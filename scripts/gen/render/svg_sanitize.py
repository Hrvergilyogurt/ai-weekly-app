#!/usr/bin/env python3
"""SVG validator and sanitizer for LLM-produced editorial illustrations & charts.

Checks and enforces:
  1. Well-formed XML (no DOCTYPE / entity expansion / XXE).
  2. Root element is <svg> with valid viewBox (and optional expected dimensions).
  3. Strips dangerous elements (<script>, <foreignObject>, <iframe/object/embed>,
     <image>, <audio>, <video>, <animate*>, <set>, <handler>, <link>, <meta>).
  4. Strips event-handler attributes (on*) and unsafe href/xlink:href/src/style
     values (javascript:, data:, http://, https://, // external refs).
     Allows safe internal fragment references (href="#id" and url(#id)).
  5. Enforces byte size and element count limits.

Public API:
  sanitize_svg(svg_text, *, max_bytes=204800, max_elements=5000,
               expected_viewbox=None, allow_text=True, strict=False) -> (clean_svg, warnings)

CLI:
  python3 scripts/gen/render/svg_sanitize.py <in.svg> [out.svg] [--strict] [--max-bytes 204800] [--require-viewbox 1200x800] [--no-text]
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

ALLOWED_TAGS = {
    "svg", "g", "defs", "title", "desc", "symbol", "use",
    "path", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "text", "tspan",
    "pattern", "clipPath", "mask", "linearGradient", "radialGradient", "stop", "marker",
}

FORBIDDEN_TAGS = {
    "script", "foreignObject", "iframe", "object", "embed", "applet",
    "image", "feImage", "audio", "video", "link", "meta", "style",
    "animate", "animateMotion", "animateTransform", "set", "handler",
}

URL_ATTRS = {"href", f"{{{XLINK_NS}}}href", "src", "action", "formaction"}

# Extract <svg ...>...</svg> if wrapped in markdown fences or prose
_SVG_EXTRACT_RE = re.compile(r"<svg\b[^>]*>.*</svg>", re.DOTALL | re.IGNORECASE)
_DOCTYPE_RE = re.compile(r"<!DOCTYPE\b|<!ENTITY\b", re.IGNORECASE)
_EXTERNAL_URL_RE = re.compile(r"url\(\s*(['\"]?)\s*(?!#)([^)'\"]+)\1\s*\)", re.IGNORECASE)
_UNSAFE_PROTO_RE = re.compile(r"^\s*(?:javascript|vbscript|data|file|http|https|ftp):", re.IGNORECASE)


class SVGValidationError(ValueError):
    """Raised when an SVG fails structural, security, or policy validation."""


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _parse_viewbox(vb: str) -> tuple[float, float, float, float]:
    parts = re.split(r"[\s,]+", vb.strip())
    if len(parts) != 4:
        raise SVGValidationError(f"Invalid viewBox format: {vb!r}")
    try:
        vals = tuple(float(p) for p in parts)
    except ValueError as e:
        raise SVGValidationError(f"Non-numeric viewBox: {vb!r}") from e
    if vals[2] <= 0 or vals[3] <= 0:
        raise SVGValidationError(f"viewBox width/height must be positive: {vb!r}")
    return vals  # type: ignore[return-value]


def sanitize_svg(
    svg_text: str,
    *,
    max_bytes: int = 204_800,
    max_elements: int = 5000,
    expected_viewbox: tuple[int, int] | None = None,
    allow_text: bool = True,
    strict: bool = False,
) -> tuple[str, list[str]]:
    """Validate and sanitize an SVG string.

    In default mode (strict=False), disallowed elements/attributes are stripped
    and recorded in `warnings`. In strict mode (strict=True), any disallowed
    element or unsafe reference raises `SVGValidationError`.

    Returns (sanitized_svg_str, warnings).
    """
    if not isinstance(svg_text, str) or not svg_text.strip():
        raise SVGValidationError("Empty SVG input")

    raw = svg_text.strip()
    if len(raw.encode("utf-8")) > max_bytes:
        raise SVGValidationError(f"SVG exceeds max_bytes ({len(raw.encode('utf-8'))} > {max_bytes})")

    if _DOCTYPE_RE.search(raw):
        raise SVGValidationError("DOCTYPE / ENTITY declarations are forbidden in SVG")

    # Extract <svg>...</svg> if wrapped in markdown code fence
    if not raw.lstrip().startswith("<svg") and not raw.lstrip().startswith("<?xml"):
        m = _SVG_EXTRACT_RE.search(raw)
        if m:
            raw = m.group(0)

    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise SVGValidationError(f"Malformed SVG XML: {e}") from e

    if _local_name(root.tag) != "svg":
        raise SVGValidationError(f"Root element must be <svg>, got <{_local_name(root.tag)}>")

    vb_str = root.attrib.get("viewBox")
    if not vb_str:
        w_attr = root.attrib.get("width", "").rstrip("px")
        h_attr = root.attrib.get("height", "").rstrip("px")
        if w_attr and h_attr:
            try:
                wf, hf = float(w_attr), float(h_attr)
                if wf > 0 and hf > 0:
                    vb_str = f"0 0 {int(wf) if wf.is_integer() else wf} {int(hf) if hf.is_integer() else hf}"
                    root.set("viewBox", vb_str)
            except ValueError:
                pass
    if not vb_str:
        raise SVGValidationError("SVG is missing a valid viewBox attribute")

    vx, vy, vw, vh = _parse_viewbox(vb_str)
    if expected_viewbox is not None:
        ew, eh = expected_viewbox
        if abs(vw - ew) > 1e-3 or abs(vh - eh) > 1e-3:
            raise SVGValidationError(
                f"viewBox dimensions {vw:g}x{vh:g} do not match expected {ew}x{eh}"
            )

    warnings: list[str] = []
    elem_count = 0

    def _clean_elem(el: ET.Element) -> None:
        nonlocal elem_count
        elem_count += 1
        if elem_count > max_elements:
            raise SVGValidationError(f"SVG exceeds max_elements ({max_elements})")

        # Clean attributes
        for attr in list(el.attrib.keys()):
            val = el.attrib[attr]
            lname = _local_name(attr).lower()

            # Block event handlers (onclick, onload, etc.)
            if lname.startswith("on"):
                if strict:
                    raise SVGValidationError(f"Forbidden event handler attribute: {attr}")
                del el.attrib[attr]
                warnings.append(f"Stripped event attribute {attr}")
                continue

            # Block external URLs in href/xlink:href/src
            if attr in URL_ATTRS or lname in ("href", "src"):
                v_strip = val.strip()
                if not v_strip.startswith("#"):
                    if strict:
                        raise SVGValidationError(f"Forbidden external reference in {attr}={val!r}")
                    del el.attrib[attr]
                    warnings.append(f"Stripped external ref {attr}={val!r}")
                    continue

            # Block javascript:/data:/http(s): or external url(...) in any attribute (e.g., fill, clip-path, style)
            if _UNSAFE_PROTO_RE.match(val) or _EXTERNAL_URL_RE.search(val):
                if strict:
                    raise SVGValidationError(f"Forbidden unsafe URL in {attr}={val!r}")
                del el.attrib[attr]
                warnings.append(f"Stripped unsafe URL in {attr}")
                continue

            # Block expression() or @import in inline style
            if lname == "style" and re.search(r"expression\s*\(|@import|javascript:", val, re.IGNORECASE):
                if strict:
                    raise SVGValidationError(f"Forbidden construct in style attribute: {val!r}")
                del el.attrib[attr]
                warnings.append("Stripped unsafe style attribute")

        # Clean children
        for child in list(el):
            clname = _local_name(child.tag)
            if clname in FORBIDDEN_TAGS or clname not in ALLOWED_TAGS:
                if strict:
                    raise SVGValidationError(f"Forbidden SVG element: <{clname}>")
                el.remove(child)
                warnings.append(f"Removed disallowed element <{clname}>")
                continue
            if not allow_text and clname in ("text", "tspan"):
                if strict:
                    raise SVGValidationError(f"Text element <{clname}> not allowed (allow_text=False)")
                el.remove(child)
                warnings.append(f"Removed text element <{clname}>")
                continue
            _clean_elem(child)

    _clean_elem(root)

    # Ensure xmlns and width/height are present
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", XLINK_NS)
    if "width" not in root.attrib:
        root.set("width", str(int(vw) if vw.is_integer() else vw))
    if "height" not in root.attrib:
        root.set("height", str(int(vh) if vh.is_integer() else vh))

    out = ET.tostring(root, encoding="unicode", method="xml")
    if len(out.encode("utf-8")) > max_bytes:
        raise SVGValidationError(f"Sanitized SVG exceeds max_bytes ({max_bytes})")

    return out, warnings


def _parse_dim_arg(s: str) -> tuple[int, int]:
    m = re.match(r"^(\d+)[xX×](\d+)$", s.strip())
    if not m:
        raise argparse.ArgumentTypeError(f"Expected WxH (e.g. 1200x800), got {s!r}")
    return int(m.group(1)), int(m.group(2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and sanitize LLM-generated SVG files")
    parser.add_argument("input", help="Input SVG file path (or '-' for stdin)")
    parser.add_argument("output", nargs="?", help="Optional output SVG file path")
    parser.add_argument("--strict", action="store_true", help="Fail instead of stripping disallowed constructs")
    parser.add_argument("--max-bytes", type=int, default=204_800, help="Max allowed SVG byte size (default 200KB)")
    parser.add_argument("--max-elements", type=int, default=5000, help="Max allowed SVG XML elements")
    parser.add_argument("--require-viewbox", type=_parse_dim_arg, default=None, help="Require viewBox WxH (e.g. 1200x800)")
    parser.add_argument("--no-text", action="store_true", help="Disallow <text>/<tspan> elements (e.g. cover art)")
    args = parser.parse_args(argv)

    raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text("utf-8")
    try:
        clean, warnings = sanitize_svg(
            raw,
            max_bytes=args.max_bytes,
            max_elements=args.max_elements,
            expected_viewbox=args.require_viewbox,
            allow_text=not args.no_text,
            strict=args.strict,
        )
    except SVGValidationError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1

    for w in warnings:
        print(f"WARN: {w}", file=sys.stderr)

    if args.output:
        out_p = Path(args.output)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(clean, "utf-8")
        print(f"OK: {out_p} ({len(clean.encode('utf-8'))} bytes, {len(warnings)} warnings)")
    else:
        print(f"OK: valid SVG ({len(clean.encode('utf-8'))} bytes, {len(warnings)} warnings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
