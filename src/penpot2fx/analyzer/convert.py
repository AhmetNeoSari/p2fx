"""Raw Penpot shape data -> IR style, text, layout and geometry values.

Every value outside the known sets is reported (code `value-unknown`) and replaced by a
safe default: nothing is skipped silently (SPEC G9).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import Any, Final

from penpot2fx import ir
from penpot2fx.model import Page, PenpotFile, Shape

FLEX_DIRECTIONS: Final = frozenset({"row", "row-reverse", "column", "column-reverse"})
ALIGN_ITEMS: Final = frozenset({"start", "end", "center", "stretch"})
CELL_ALIGN: Final = ALIGN_ITEMS | {"auto"}
JUSTIFY: Final = frozenset(
    {"start", "end", "center", "space-between", "space-around", "space-evenly", "stretch"}
)
SIZING: Final = frozenset({"fix", "fill", "auto"})
CONSTRAINTS_H: Final = frozenset({"left", "right", "leftright", "center", "scale"})
CONSTRAINTS_V: Final = frozenset({"top", "bottom", "topbottom", "center", "scale"})
STROKE_ALIGN: Final = frozenset({"inner", "center", "outer"})
STROKE_STYLE: Final = frozenset({"solid", "dotted", "dashed", "mixed", "none", "svg"})
TEXT_ALIGN: Final = frozenset({"left", "center", "right", "justify"})
VERTICAL_ALIGN: Final = frozenset({"top", "center", "bottom"})
GRID_TRACKS: Final = frozenset({"fixed", "flex", "auto", "percent"})
BLEND_MODES: Final = frozenset(
    {
        "normal", "darken", "multiply", "color-burn", "lighten", "screen", "color-dodge",
        "overlay", "soft-light", "hard-light", "difference", "exclusion", "hue", "saturation",
        "color", "luminosity",
    }
)  # fmt: skip
UNSUPPORTED_BLEND: Final = frozenset({"hue", "saturation", "color", "luminosity"})

Report = Callable[[str, str], None]  # (code, message) bound to a shape location
_HEX_RE: Final = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
_PATH_TOKEN_RE: Final = re.compile(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def num(value: Any, default: float = 0.0) -> float:
    if isinstance(value, bool):
        return default
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default


def fmt(value: float) -> str:
    """Deterministic short number: 4 decimals at most, no trailing zeros."""
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def choice(value: Any, allowed: Iterable[str], default: str, field: str, report: Report) -> str:
    if value is None:
        return default
    text = str(value)
    if text not in allowed:
        report("value-unknown", f"'{field}' için tanınmayan değer {text!r}; '{default}' kullanıldı")
        return default
    return text


def color(hex_value: Any, opacity: Any = 1, report: Report | None = None) -> ir.Color | None:
    if not isinstance(hex_value, str):
        return None
    match = _HEX_RE.match(hex_value.strip())
    if not match:
        if report:
            report("value-unknown", f"renk anlaşılamadı: {hex_value!r}")
        return None
    digits = match[1].lower()
    alpha = max(0.0, min(1.0, num(opacity, 1.0)))
    if len(digits) == 3:
        digits = "".join(c * 2 for c in digits)
    if len(digits) == 8:
        alpha *= int(digits[6:], 16) / 255
        digits = digits[:6]
    return ir.Color(f"#{digits}", round(alpha, 4))


def gradient(raw: Any, report: Report) -> ir.Gradient | None:
    if not isinstance(raw, dict):
        return None
    kind = choice(raw.get("type"), ("linear", "radial"), "linear", "gradient.type", report)
    stops = []
    for stop in raw.get("stops", []) or []:
        if not isinstance(stop, dict):
            continue
        c = color(stop.get("color"), stop.get("opacity", 1), report)
        if c is not None:
            stops.append(ir.GradientStop(num(stop.get("offset")), c))
    if not stops:
        return None
    return ir.Gradient(
        kind=kind,
        start=(num(raw.get("startX")), num(raw.get("startY"))),
        end=(num(raw.get("endX"), 1), num(raw.get("endY"), 1)),
        width=num(raw.get("width"), 1),
        stops=tuple(stops),
    )


def fill(raw: Any, prefix: str, penpot_file: PenpotFile, report: Report) -> ir.Fill | None:
    """`prefix` is 'fill' or 'stroke' (Penpot uses fillColor / strokeColor ...)."""
    if not isinstance(raw, dict):
        return None
    opacity = num(raw.get(f"{prefix}Opacity"), 1.0)
    if f"{prefix}ColorGradient" in raw:
        g = gradient(raw[f"{prefix}ColorGradient"], report)
        return ir.Fill(gradient=g, opacity=opacity) if g else None
    if f"{prefix}Image" in raw:
        image = raw[f"{prefix}Image"] if isinstance(raw[f"{prefix}Image"], dict) else {}
        media = penpot_file.media.get(str(image.get("id")))
        object_id = str(media.get("mediaId")) if media and media.get("mediaId") else None
        if object_id is None:
            report(
                "image-missing",
                f"görsel dolgunun medya kaydı bulunamadı ({image.get('name', '?')})",
            )
            return None
        return ir.Fill(
            image=object_id,
            image_keep_aspect=bool(image.get("keepAspectRatio", True)),
            opacity=opacity,
        )
    c = color(raw.get(f"{prefix}Color"), 1, report)
    if c is None:
        return None
    return ir.Fill(color=c, opacity=opacity)


def style(shape: Shape, penpot_file: PenpotFile, report: Report) -> ir.Style:
    # Penpot lists fills top-most first; IR keeps paint order (bottom first).
    fills = [f for raw in shape.get("fills", []) if (f := fill(raw, "fill", penpot_file, report))]
    strokes = []
    for raw in shape.get("strokes", []):
        f = fill(raw, "stroke", penpot_file, report)
        if f is None or not isinstance(raw, dict):
            continue
        strokes.append(
            ir.Stroke(
                fill=f,
                width=num(raw.get("strokeWidth"), 1),
                alignment=choice(
                    raw.get("strokeAlignment"), STROKE_ALIGN, "center", "strokeAlignment", report
                ),
                style=choice(raw.get("strokeStyle"), STROKE_STYLE, "solid", "strokeStyle", report),
            )
        )
    shadows = []
    for raw in shape.get("shadow", []):
        if not isinstance(raw, dict) or raw.get("hidden"):
            continue
        style_name = choice(
            raw.get("style"), ("drop-shadow", "inner-shadow"), "drop-shadow", "shadow.style", report
        )
        raw_color = as_dict(raw.get("color"))
        c = color(raw_color.get("color"), raw_color.get("opacity", 1), report) or ir.Color(
            "#000000", 0.2
        )
        shadows.append(
            ir.Shadow(
                inner=style_name == "inner-shadow",
                offset_x=num(raw.get("offsetX")),
                offset_y=num(raw.get("offsetY")),
                blur=num(raw.get("blur")),
                spread=num(raw.get("spread")),
                color=c,
            )
        )
    blur_raw = shape.get("blur") if isinstance(shape.get("blur"), dict) else {}
    blur = 0.0
    if blur_raw and not blur_raw.get("hidden"):
        if blur_raw.get("type", "layer-blur") == "layer-blur":
            blur = num(blur_raw.get("value"))
        else:
            report("unsupported-background-blur", "arka plan bulanıklığının JavaFX karşılığı yok")
    blend = choice(shape.get("blendMode"), BLEND_MODES, "normal", "blendMode", report)
    radii = tuple(num(shape.get(k)) for k in ("r1", "r2", "r3", "r4"))
    return ir.Style(
        fills=tuple(reversed(fills)),
        strokes=tuple(reversed(strokes)),
        radii=(radii[0], radii[1], radii[2], radii[3]),
        opacity=num(shape.get("opacity"), 1.0),
        blend_mode=blend,
        shadows=tuple(shadows),
        blur=blur,
        hidden=bool(shape.get("hidden")),
        clip_content=shape.type == "frame" and not shape.get("showContent", False),
    )


def _font_weight(value: Any) -> int:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, str):
        if value.isdigit():
            return int(value)
        return {"regular": 400, "normal": 400, "bold": 700}.get(value.lower(), 400)
    return 400


def _merged(*layers: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for layer in layers:
        out.update(
            {
                k: v
                for k, v in layer.items()
                if k not in ("children", "type", "text") and v is not None
            }
        )
    return out


def text(shape: Shape, report: Report) -> ir.Text | None:
    content = shape.get("content")
    if not isinstance(content, dict):
        return None
    paragraphs = []
    for paragraph_set in content.get("children", []) or []:
        if not isinstance(paragraph_set, dict):
            continue
        for paragraph in paragraph_set.get("children", []) or []:
            if not isinstance(paragraph, dict):
                continue
            runs = []
            for leaf in paragraph.get("children", []) or []:
                if not isinstance(leaf, dict) or "text" not in leaf:
                    continue
                attrs = _merged(content, paragraph_set, paragraph, leaf)
                fills = attrs.get("fills") or []
                first = fills[0] if fills and isinstance(fills[0], dict) else {}
                decoration = str(attrs.get("textDecoration", "none"))
                line_height = attrs.get("lineHeight")
                runs.append(
                    ir.TextRun(
                        text=str(leaf["text"]),
                        font_family=str(attrs.get("fontFamily", "sourcesanspro")),
                        font_size=num(attrs.get("fontSize"), 14),
                        font_weight=_font_weight(attrs.get("fontWeight")),
                        italic=str(attrs.get("fontStyle", "normal")) == "italic",
                        color=color(first.get("fillColor"), first.get("fillOpacity", 1), report),
                        letter_spacing=num(attrs.get("letterSpacing")),
                        line_height=None if line_height is None else num(line_height, 1.2),
                        underline=decoration == "underline",
                        strikethrough=decoration == "line-through",
                        text_transform=str(attrs.get("textTransform", "none")),
                    )
                )
            align = choice(paragraph.get("textAlign"), TEXT_ALIGN, "left", "textAlign", report)
            paragraphs.append(ir.Paragraph(tuple(runs), align))
    valign = choice(content.get("verticalAlign"), VERTICAL_ALIGN, "top", "verticalAlign", report)
    grow = shape.get("growType")
    return ir.Text(tuple(paragraphs), valign, None if grow is None else str(grow))


def padding(raw: Any, padding_type: Any) -> ir.Padding:
    p = raw if isinstance(raw, dict) else {}
    p1, p2, p3, p4 = (num(p.get(k)) for k in ("p1", "p2", "p3", "p4"))
    if padding_type == "simple":
        return ir.Padding(p1, p2, p1, p2)
    return ir.Padding(p1, p2, p3, p4)


def ordered_children(shape: Shape, page: Page) -> list[Shape]:
    """Children in IR order: flex row/column reverse Penpot's `shapes` (SPEC 2.3)."""
    children = page.children(shape)
    if shape.layout == "flex" and shape.get("layoutFlexDir", "row") in ("row", "column"):
        return list(reversed(children))
    if shape.layout == "grid":
        return list(reversed(children))
    return children


def layout(shape: Shape, report: Report) -> ir.FlexLayout | ir.GridLayout | None:
    kind = shape.layout
    if kind is None:
        return None
    gap = shape.get("layoutGap") if isinstance(shape.get("layoutGap"), dict) else {}
    pad = padding(shape.get("layoutPadding"), shape.get("layoutPaddingType"))
    if kind == "flex":
        direction = choice(
            shape.get("layoutFlexDir"), FLEX_DIRECTIONS, "row", "layoutFlexDir", report
        )
        return ir.FlexLayout(
            direction=direction.removesuffix("-reverse"),
            wrap=shape.get("layoutWrapType") == "wrap",
            row_gap=num(gap.get("rowGap")),
            column_gap=num(gap.get("columnGap")),
            padding=pad,
            align_items=choice(
                shape.get("layoutAlignItems"), ALIGN_ITEMS, "start", "layoutAlignItems", report
            ),
            justify_content=choice(
                shape.get("layoutJustifyContent"), JUSTIFY, "start", "layoutJustifyContent", report
            ),
            align_content=choice(
                shape.get("layoutAlignContent"), JUSTIFY, "stretch", "layoutAlignContent", report
            ),
        )
    if kind == "grid":

        def tracks(raw: Any, field: str) -> tuple[ir.GridTrack, ...]:
            out = []
            for track in raw or []:
                if isinstance(track, dict):
                    kind_ = choice(track.get("type"), GRID_TRACKS, "flex", field, report)
                    out.append(ir.GridTrack(kind_, num(track.get("value"), 1)))
            return tuple(out)

        cells = []
        raw_cells = (
            shape.get("layoutGridCells") if isinstance(shape.get("layoutGridCells"), dict) else {}
        )
        for cell in raw_cells.values():
            if not isinstance(cell, dict):
                continue
            cells.append(
                ir.GridCell(
                    node_ids=tuple(str(s) for s in cell.get("shapes", []) or []),
                    row=int(num(cell.get("row"), 1)),
                    column=int(num(cell.get("column"), 1)),
                    row_span=int(num(cell.get("rowSpan"), 1)),
                    column_span=int(num(cell.get("columnSpan"), 1)),
                    align_self=choice(
                        cell.get("alignSelf"), CELL_ALIGN, "auto", "alignSelf", report
                    ),
                    justify_self=choice(
                        cell.get("justifySelf"), CELL_ALIGN, "auto", "justifySelf", report
                    ),
                )
            )
        cells.sort(key=lambda c: (c.row, c.column, c.node_ids))
        return ir.GridLayout(
            rows=tracks(shape.get("layoutGridRows"), "layoutGridRows"),
            columns=tracks(shape.get("layoutGridColumns"), "layoutGridColumns"),
            cells=tuple(cells),
            row_gap=num(gap.get("rowGap")),
            column_gap=num(gap.get("columnGap")),
            padding=pad,
            align_items=choice(
                shape.get("layoutAlignItems"), ALIGN_ITEMS, "start", "layoutAlignItems", report
            ),
            justify_items=choice(
                shape.get("layoutJustifyItems"),
                ALIGN_ITEMS,
                "start",
                "layoutJustifyItems",
                report,
            ),
        )
    report("value-unknown", f"tanınmayan yerleşim türü {kind!r}; yerleşimsiz sayıldı")
    return None


def sizing(shape: Shape, report: Report) -> ir.ChildSizing:
    margin = (
        shape.get("layoutItemMargin") if isinstance(shape.get("layoutItemMargin"), dict) else {}
    )
    m = padding(
        margin and {f"p{i}": margin.get(f"m{i}") for i in range(1, 5)},
        shape.get("layoutItemMarginType"),
    )

    def opt(key: str) -> float | None:
        value = shape.get(key)
        return None if value is None else num(value)

    align_self = shape.get("layoutItemAlignSelf")
    return ir.ChildSizing(
        horizontal=choice(
            shape.get("layoutItemHSizing"), SIZING, "fix", "layoutItemHSizing", report
        ),
        vertical=choice(shape.get("layoutItemVSizing"), SIZING, "fix", "layoutItemVSizing", report),
        min_width=opt("layoutItemMinW"),
        max_width=opt("layoutItemMaxW"),
        min_height=opt("layoutItemMinH"),
        max_height=opt("layoutItemMaxH"),
        align_self=None
        if align_self is None
        else choice(align_self, ALIGN_ITEMS, "start", "layoutItemAlignSelf", report),
        absolute=bool(shape.get("layoutItemAbsolute")),
        margin=m,
    )


def constraints(shape: Shape, report: Report) -> ir.Constraints:
    h = shape.get("constraintsH")
    v = shape.get("constraintsV")
    return ir.Constraints(
        horizontal=None if h is None else choice(h, CONSTRAINTS_H, "left", "constraintsH", report),
        vertical=None if v is None else choice(v, CONSTRAINTS_V, "top", "constraintsV", report),
    )


def relative_rect(shape: Shape, parent: Shape | None) -> ir.Rect:
    r = shape.selrect
    if parent is None:
        return ir.Rect(0.0, 0.0, num(r["width"]), num(r["height"]))
    p = parent.selrect
    return ir.Rect(
        num(r["x"]) - num(p["x"]), num(r["y"]) - num(p["y"]), num(r["width"]), num(r["height"])
    )


def path_data(shape: Shape, report: Report) -> str | None:
    """SVG path data in the node's own coordinates (origin at its selrect corner)."""
    content = shape.get("content")
    origin_x, origin_y = num(shape.selrect["x"]), num(shape.selrect["y"])
    parts: list[str] = []

    def point(x: Any, y: Any) -> str:
        return f"{fmt(num(x) - origin_x)},{fmt(num(y) - origin_y)}"

    if isinstance(content, list):
        for segment in content:
            if not isinstance(segment, dict):
                continue
            command = segment.get("command")
            params = as_dict(segment.get("params"))
            if command == "move-to":
                parts.append(f"M{point(params.get('x'), params.get('y'))}")
            elif command == "line-to":
                parts.append(f"L{point(params.get('x'), params.get('y'))}")
            elif command == "curve-to":
                c1 = point(params.get("c1x"), params.get("c1y"))
                c2 = point(params.get("c2x"), params.get("c2y"))
                parts.append(f"C{c1} {c2} {point(params.get('x'), params.get('y'))}")
            elif command == "close-path":
                parts.append("Z")
            else:
                report("value-unknown", f"tanınmayan path komutu {command!r}")
        return "".join(parts) or None
    if isinstance(content, str):
        tokens = _PATH_TOKEN_RE.findall(content)
        command = ""
        numbers: list[float] = []

        def flush() -> None:
            if command in ("M", "L", "C"):
                pairs = [point(numbers[i], numbers[i + 1]) for i in range(0, len(numbers) - 1, 2)]
                parts.append(command + " ".join(pairs))
            elif command == "Z":
                parts.append("Z")
            elif command:
                report("value-unknown", f"desteklenmeyen SVG path komutu {command!r}")

        for token in tokens:
            if token.isalpha():
                flush()
                command, numbers = token, []
            else:
                numbers.append(float(token))
        flush()
        return "".join(parts) or None
    return None
