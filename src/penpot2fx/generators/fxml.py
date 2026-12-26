"""IR node tree -> FXML, screen CSS and message entries (SPEC 4.2, 5.1, 5.2).

Stage 3 covers the common subset: flex boxes, absolute positioning, grid basics, solid and
gradient fills, borders, radii, one shadow, text style and the role controls. Everything
approximated or left for later stages is collected in `notes` and reported (SPEC G9).
"""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Final
from xml.sax.saxutils import quoteattr

from penpot2fx import ir
from penpot2fx.analyzer.convert import fmt
from penpot2fx.generators.files import GENERATED_NOTE
from penpot2fx.generators.javamodel import JControl, JScreen
from penpot2fx.naming import Role

CONTAINER_ROLES: Final = frozenset({Role.FORM, Role.INCLUDE, Role.SCREEN, Role.DIALOG})
TEXT_PROMPT_ROLES: Final = frozenset(
    {Role.INPUT, Role.PASSWORD, Role.TEXTAREA, Role.COMBO, Role.DATE}
)
TEXTUAL_CONTROLS: Final = frozenset(
    {"Button", "Hyperlink", "ToggleButton", "CheckBox", "RadioButton", "Label"}
)
BLEND: Final = {
    "darken": "darken",
    "multiply": "multiply",
    "color-burn": "color-burn",
    "lighten": "lighten",
    "screen": "screen",
    "color-dodge": "color-dodge",
    "overlay": "overlay",
    "soft-light": "soft-light",
    "hard-light": "hard-light",
    "difference": "difference",
    "exclusion": "exclusion",
}
_POS_V: Final = {"start": "TOP", "center": "CENTER", "end": "BOTTOM", "stretch": "TOP"}
_POS_H: Final = {"start": "LEFT", "center": "CENTER", "end": "RIGHT", "stretch": "LEFT"}
USE_PREF: Final = "-Infinity"


@dataclass(frozen=True, slots=True)
class Note:
    category: str  # short Turkish description of what was approximated
    stage: int  # the stage that will handle it
    path: str  # screen / ... / node


@dataclass
class ScreenOutput:
    fxml: str
    css: str
    messages: list[tuple[str, str]]
    notes: list[Note]


def color_css(color: ir.Color, opacity: float = 1.0) -> str:
    alpha = max(0.0, min(1.0, color.alpha * opacity))
    if alpha >= 0.9999:
        return color.hex
    r, g, b = (int(color.hex[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {fmt(alpha)})"


def short_hash(node_id: str, length: int = 8) -> str:
    return hashlib.sha1(node_id.encode("utf-8")).hexdigest()[:length]


def _pct(value: float) -> str:
    return f"{fmt(value * 100)}%"


def paint_css(paint: ir.Fill) -> str | None:
    if paint.color is not None:
        return color_css(paint.color, paint.opacity)
    if paint.gradient is not None:
        g = paint.gradient
        stops = ", ".join(f"{color_css(s.color, paint.opacity)} {_pct(s.offset)}" for s in g.stops)
        if g.kind == "radial":
            radius = math.dist(g.start, g.end)
            return (
                f"radial-gradient(center {_pct(g.start[0])} {_pct(g.start[1])}, "
                f"radius {_pct(radius)}, {stops})"
            )
        return (
            f"linear-gradient(from {_pct(g.start[0])} {_pct(g.start[1])} "
            f"to {_pct(g.end[0])} {_pct(g.end[1])}, {stops})"
        )
    return None


def first_color(paint: ir.Fill) -> str | None:
    if paint.color is not None:
        return color_css(paint.color, paint.opacity)
    if paint.gradient is not None and paint.gradient.stops:
        return color_css(paint.gradient.stops[0].color, paint.opacity)
    return None


def properties_escape(text: str, *, key: bool = False) -> str:
    out = []
    for index, char in enumerate(text):
        if char == "\\":
            out.append("\\\\")
        elif char == "\n":
            out.append("\\n")
        elif char == "\r":
            out.append("\\r")
        elif char == "\t":
            out.append("\\t")
        elif char in "=:#!" and (key or index == 0):
            out.append("\\" + char)
        elif char == " " and (key or index == 0):
            out.append("\\ ")
        else:
            out.append(char)
    return "".join(out)


@dataclass
class _Element:
    tag: str
    attrs: list[tuple[str, str]] = field(default_factory=list)
    children: list[_Element] = field(default_factory=list)
    text_children: list[str] = field(default_factory=list)  # raw XML (property elements)


class _ScreenWriter:
    def __init__(self, js: JScreen, controller: str) -> None:
        self.js = js
        self.controller = controller
        self.imports: set[str] = set()
        self.rules: list[tuple[str, list[tuple[str, str]]]] = []
        self.messages: dict[str, str] = {}
        self.notes: list[Note] = []
        self.classes: dict[str, str] = {}
        self.controls = {c.node.id: c for c in js.controls}

    # -- helpers -------------------------------------------------------------------------

    def note(self, category: str, stage: int, path: str) -> None:
        self.notes.append(Note(category, stage, path))

    def style_class(self, node: ir.Node) -> str:
        length = 8
        while True:
            name = f"s-{short_hash(node.id, length)}"
            if self.classes.setdefault(name, node.id) == node.id:
                return name
            length += 2

    def message(self, key: str, value: str) -> str:
        self.messages[key] = value
        return f"%{key}"

    def use(self, qualified: str) -> str:
        self.imports.add(qualified)
        return qualified.rsplit(".", 1)[1]

    # -- tree ----------------------------------------------------------------------------

    def document(self) -> str:
        root = self.element(self.js.screen.root, None, "root", self.js.screen.name)
        root.attrs.insert(0, ("fx:controller", self.controller))
        root.attrs.insert(0, ("xmlns:fx", "http://javafx.com/fxml/1"))
        root.attrs.insert(0, ("xmlns", "http://javafx.com/javafx/11"))
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', f"<!-- {GENERATED_NOTE} -->", ""]
        lines += [f"<?import {imp}?>" for imp in sorted(self.imports)]
        lines.append("")
        self._write(root, 0, lines)
        return "\n".join(lines) + "\n"

    def _write(self, element: _Element, depth: int, lines: list[str]) -> None:
        pad = "    " * depth
        attrs = "".join(f" {k}={quoteattr(v)}" for k, v in element.attrs)
        if not element.children and not element.text_children:
            lines.append(f"{pad}<{element.tag}{attrs}/>")
            return
        lines.append(f"{pad}<{element.tag}{attrs}>")
        for raw in element.text_children:
            lines.extend(f"{pad}    {line}" for line in raw.split("\n"))
        if element.children:
            lines.append(f"{pad}    <children>")
            for child in element.children:
                self._write(child, depth + 2, lines)
            lines.append(f"{pad}    </children>")
        lines.append(f"{pad}</{element.tag}>")

    def element(
        self, node: ir.Node, parent: ir.Node | None, parent_kind: str, path: str
    ) -> _Element:
        control = self.controls.get(node.id)
        if control is not None and control.control_class:
            element = self.control_element(node, control, path)
        elif node.kind in (ir.NodeKind.FRAME, ir.NodeKind.GROUP) or (
            control is not None and control.role in CONTAINER_ROLES
        ):
            element = self.container(node, path)
            if control is not None and control.role is Role.INCLUDE:
                self.note("include rolü düz kapsayıcı olarak çizildi", 8, path)
        elif node.kind is ir.NodeKind.TEXT:
            element = self.text_element(node, path)
        elif node.kind in (ir.NodeKind.PATH, ir.NodeKind.BOOL):
            element = self.path_element(node, path)
        elif node.kind is ir.NodeKind.CIRCLE:
            element = self.ellipse_element(node)
        else:
            element = _Element(self.use("javafx.scene.layout.Region"))
            if node.kind in (ir.NodeKind.IMAGE, ir.NodeKind.SVG_RAW):
                self.note("görsel ve ham SVG yerine boş kutu kondu", 6, path)
        if control is not None and control.control_class:
            element.attrs.insert(0, ("fx:id", control.java_name))
        if parent is not None:
            self.place(element, node, parent, parent_kind, path)
        else:
            element.attrs += [
                ("prefWidth", fmt(node.rect.width)),
                ("prefHeight", fmt(node.rect.height)),
            ]
        if node.style.hidden:
            element.attrs += [("visible", "false"), ("managed", "false")]
        if node.rotation:
            element.attrs.append(("rotate", fmt(node.rotation)))
        return element

    def container(self, node: ir.Node, path: str) -> _Element:
        layout = node.layout
        attrs: list[tuple[str, str]] = []
        extra: list[str] = []
        kind = "pane"
        if isinstance(layout, ir.FlexLayout):
            column = layout.direction == "column"
            gap = layout.row_gap if column else layout.column_gap
            if layout.wrap:
                tag = self.use("javafx.scene.layout.FlowPane")
                kind = "flow"
                if column:
                    attrs.append(("orientation", "VERTICAL"))
                attrs += [("hgap", fmt(layout.column_gap)), ("vgap", fmt(layout.row_gap))]
            else:
                tag = self.use("javafx.scene.layout.VBox" if column else "javafx.scene.layout.HBox")
                kind = "vbox" if column else "hbox"
                if gap:
                    attrs.append(("spacing", fmt(gap)))
            main, cross = layout.justify_content, layout.align_items
            vertical, horizontal = (main, cross) if column else (cross, main)
            if main in ("space-between", "space-around", "space-evenly"):
                self.note(f"flex '{main}' dağılımı başa yaslandı", 5, path)
            attrs.append(("alignment", _pos(vertical, horizontal)))
            extra.append(self.insets("padding", layout.padding))
        elif isinstance(layout, ir.GridLayout):
            tag = self.use("javafx.scene.layout.GridPane")
            kind = "grid"
            attrs += [("hgap", fmt(layout.column_gap)), ("vgap", fmt(layout.row_gap))]
            extra.append(self.insets("padding", layout.padding))
            extra += self.grid_constraints(layout)
        else:
            tag = self.use("javafx.scene.layout.Pane")
            if (
                node.style.clip_content
                and node.sizing.horizontal == "fix"
                and node.sizing.vertical == "fix"
            ):
                rect = self.use("javafx.scene.shape.Rectangle")
                extra.append(
                    f'<clip><{rect} width="{fmt(node.rect.width)}" '
                    f'height="{fmt(node.rect.height)}"/></clip>'
                )
        element = _Element(tag, attrs)
        element.attrs.append(("styleClass", self.box_style(node, path)))
        element.text_children = [e for e in extra if e]
        cells = self.grid_cells(node.layout) if isinstance(node.layout, ir.GridLayout) else {}
        for child in node.children:
            child_path = f"{path} / {child.name}"
            child_element = self.element(child, node, kind, child_path)
            if kind == "grid":
                row, col, row_span, col_span = cells.get(child.id, (0, 0, 1, 1))
                if child.id not in cells:
                    self.note("grid hücresi olmayan öğe ilk hücreye kondu", 5, child_path)
                child_element.attrs += [
                    ("GridPane.rowIndex", str(row)),
                    ("GridPane.columnIndex", str(col)),
                ]
                if row_span > 1:
                    child_element.attrs.append(("GridPane.rowSpan", str(row_span)))
                if col_span > 1:
                    child_element.attrs.append(("GridPane.columnSpan", str(col_span)))
            element.children.append(child_element)
        return element

    def grid_cells(self, layout: ir.GridLayout) -> dict[str, tuple[int, int, int, int]]:
        cells: dict[str, tuple[int, int, int, int]] = {}
        for cell in layout.cells:
            for node_id in cell.node_ids:
                cells[node_id] = (cell.row - 1, cell.column - 1, cell.row_span, cell.column_span)
        return cells

    def grid_constraints(self, layout: ir.GridLayout) -> list[str]:
        out = []
        for tag, tracks, size in (
            ("columnConstraints", layout.columns, "Width"),
            ("rowConstraints", layout.rows, "Height"),
        ):
            if not tracks:
                continue
            cls = self.use(
                "javafx.scene.layout.ColumnConstraints"
                if size == "Width"
                else "javafx.scene.layout.RowConstraints"
            )
            grow = "hgrow" if size == "Width" else "vgrow"
            items = []
            for track in tracks:
                if track.kind == "fixed":
                    v = fmt(track.value)
                    items.append(f'<{cls} min{size}="{v}" pref{size}="{v}" max{size}="{v}"/>')
                elif track.kind == "percent":
                    items.append(f'<{cls} percent{size}="{fmt(track.value)}"/>')
                elif track.kind == "flex":
                    items.append(f'<{cls} {grow}="ALWAYS"/>')
                else:
                    items.append(f"<{cls}/>")
            out.append(f"<{tag}>\n" + "\n".join(f"    {i}" for i in items) + f"\n</{tag}>")
        return out

    def insets(self, tag: str, padding: ir.Padding) -> str:
        if padding == ir.Padding():
            return ""
        insets = self.use("javafx.geometry.Insets")
        return (
            f'<{tag}><{insets} top="{fmt(padding.top)}" right="{fmt(padding.right)}" '
            f'bottom="{fmt(padding.bottom)}" left="{fmt(padding.left)}"/></{tag}>'
        )

    def place(
        self, element: _Element, node: ir.Node, parent: ir.Node, parent_kind: str, path: str
    ) -> None:
        sizing = node.sizing
        rect = node.rect
        is_shape = element.tag in ("SVGPath", "Ellipse")
        if parent_kind in ("pane", "root") or sizing.absolute:
            element.attrs += [("layoutX", fmt(rect.x)), ("layoutY", fmt(rect.y))]
            if sizing.absolute and parent_kind not in ("pane", "root"):
                element.attrs.append(("managed", "false"))
            if not is_shape:
                element.attrs += self.size_attrs(node, "fix", "fix")
            return
        if is_shape:
            return
        horizontal, vertical = sizing.horizontal, sizing.vertical
        if node.text is not None and node.text.grow == "auto-width":
            horizontal = vertical = "auto"
        elif node.text is not None and node.text.grow == "auto-height":
            vertical = "auto"
        element.attrs += self.size_attrs(node, horizontal, vertical)
        if parent_kind == "hbox" and horizontal == "fill":
            element.attrs.append(("HBox.hgrow", "ALWAYS"))
        if parent_kind == "vbox" and vertical == "fill":
            element.attrs.append(("VBox.vgrow", "ALWAYS"))
        if parent_kind == "grid":
            if horizontal == "fill":
                element.attrs.append(("GridPane.hgrow", "ALWAYS"))
            if vertical == "fill":
                element.attrs.append(("GridPane.vgrow", "ALWAYS"))
        if sizing.margin != ir.Padding() and parent_kind in ("hbox", "vbox", "flow", "grid"):
            owner = {"hbox": "HBox", "vbox": "VBox", "flow": "FlowPane", "grid": "GridPane"}[
                parent_kind
            ]
            element.text_children.insert(0, self.insets(f"{owner}.margin", sizing.margin))
        if sizing.align_self and parent_kind in ("hbox", "vbox"):
            self.note("align-self öğe hizası", 5, path)
        for attr, value in (
            ("minWidth", sizing.min_width),
            ("maxWidth", sizing.max_width),
            ("minHeight", sizing.min_height),
            ("maxHeight", sizing.max_height),
        ):
            if value is not None:
                element.attrs = [(k, v) for k, v in element.attrs if k != attr]
                element.attrs.append((attr, fmt(value)))

    def size_attrs(self, node: ir.Node, horizontal: str, vertical: str) -> list[tuple[str, str]]:
        attrs: list[tuple[str, str]] = []
        for axis, mode, value in (
            ("Width", horizontal, node.rect.width),
            ("Height", vertical, node.rect.height),
        ):
            if mode == "fix":
                attrs += [
                    (f"min{axis}", USE_PREF),
                    (f"pref{axis}", fmt(value)),
                    (f"max{axis}", USE_PREF),
                ]
            elif mode == "fill":
                attrs += [(f"pref{axis}", fmt(value)), (f"max{axis}", "Infinity")]
        return attrs

    # -- leaves --------------------------------------------------------------------------

    def text_element(self, node: ir.Node, path: str) -> _Element:
        tag = self.use("javafx.scene.control.Label")
        text = node.text.plain if node.text else ""
        key = f"{self.js.css_name}.text.{short_hash(node.id)}"
        attrs = [("text", self.message(key, text))]
        if node.text is not None and node.text.grow != "auto-width":
            attrs.append(("wrapText", "true"))
        element = _Element(tag, attrs)
        element.attrs.append(("styleClass", self.text_style(node, node, path)))
        return element

    def path_element(self, node: ir.Node, path: str) -> _Element:
        tag = self.use("javafx.scene.shape.SVGPath")
        element = _Element(tag, [("content", node.path or "")])
        if not node.path:
            self.note("boş path içeriği", 6, path)
        cls = self.style_class(node)
        props: list[tuple[str, str]] = []
        fill = next((c for f in reversed(node.style.fills) if (c := first_color(f))), None)
        props.append(("-fx-fill", fill or "transparent"))
        if node.style.strokes:
            stroke = node.style.strokes[-1]
            color = first_color(stroke.fill)
            if color:
                props += [("-fx-stroke", color), ("-fx-stroke-width", fmt(stroke.width))]
        self.common_effects(node, props, path)
        self.rules.append((f".{cls}", props))
        element.attrs.append(("styleClass", cls))
        return element

    def ellipse_element(self, node: ir.Node) -> _Element:
        tag = self.use("javafx.scene.shape.Ellipse")
        rx, ry = node.rect.width / 2, node.rect.height / 2
        element = _Element(
            tag,
            [
                ("centerX", fmt(rx)),
                ("centerY", fmt(ry)),
                ("radiusX", fmt(rx)),
                ("radiusY", fmt(ry)),
            ],
        )
        cls = self.style_class(node)
        props: list[tuple[str, str]] = []
        fill = next((c for f in reversed(node.style.fills) if (c := first_color(f))), None)
        props.append(("-fx-fill", fill or "transparent"))
        if node.style.strokes:
            color = first_color(node.style.strokes[-1].fill)
            if color:
                props += [
                    ("-fx-stroke", color),
                    ("-fx-stroke-width", fmt(node.style.strokes[-1].width)),
                ]
        self.common_effects(node, props, node.name)
        self.rules.append((f".{cls}", props))
        element.attrs.append(("styleClass", cls))
        return element

    def control_element(self, node: ir.Node, control: JControl, path: str) -> _Element:
        tag = self.use(f"javafx.scene.control.{control.control_class}")
        if control.control_class == "ImageView":
            tag = self.use("javafx.scene.image.ImageView")
        attrs: list[tuple[str, str]] = []
        text_node = _text_of(node)
        text = text_node.text.plain if text_node and text_node.text else ""
        name = control.java_name
        if control.control_class in TEXTUAL_CONTROLS and text_node is not None:
            attrs.append(("text", self.message(f"{self.js.css_name}.{name}.text", text)))
            if (
                control.control_class == "Label"
                and text_node.text
                and text_node.text.grow != "auto-width"
            ):
                attrs.append(("wrapText", "true"))
        elif control.role in TEXT_PROMPT_ROLES and text_node is not None and text.strip():
            attrs.append(("promptText", self.message(f"{self.js.css_name}.{name}.prompt", text)))
        if control.control_class == "Button" or control.control_class in (
            "Hyperlink",
            "ToggleButton",
        ):
            action = next((a for a in self.js.actions if a.node_java_name == name), None)
            if action is not None:
                attrs.append(("onAction", f"#{action.handler}"))
        if control.control_class == "ImageView":
            attrs += [
                ("fitWidth", fmt(node.rect.width)),
                ("fitHeight", fmt(node.rect.height)),
                ("preserveRatio", "true"),
            ]
        if control.control_class == "Slider":
            attrs += [("min", "0"), ("max", "100")]
        element = _Element(tag, attrs)
        skipped = [
            c for c in node.walk()[1:] if c is not text_node and c.kind is not ir.NodeKind.TEXT
        ]
        if skipped:
            self.note("kontrolün içindeki ikon ve süsler çizilmedi", 7, path)
        if control.control_class != "ImageView":
            element.attrs.append(("styleClass", self.control_style(node, control, text_node, path)))
        return element

    # -- css -----------------------------------------------------------------------------

    def box_props(self, node: ir.Node, path: str) -> list[tuple[str, str]]:
        props: list[tuple[str, str]] = []
        style = node.style
        backgrounds = []
        for paint in style.fills:
            if paint.image is not None:
                self.note("görsel dolgu çizilmedi", 6, path)
                continue
            css = paint_css(paint)
            if css:
                backgrounds.append(css)
        radii = " ".join(fmt(r) for r in style.radii)
        if backgrounds:
            props.append(("-fx-background-color", ", ".join(backgrounds)))
            if any(style.radii):
                props.append(("-fx-background-radius", radii))
        if style.strokes:
            if len(style.strokes) > 1:
                self.note("birden çok kenarlıktan yalnızca biri çizildi", 6, path)
            stroke = style.strokes[-1]
            color = first_color(stroke.fill)
            if stroke.fill.gradient is not None:
                self.note("gradyan kenarlık düz renge çevrildi", 6, path)
            if color:
                inset = {"inner": 0.0, "center": -stroke.width / 2, "outer": -stroke.width}[
                    stroke.alignment
                ]
                props += [
                    ("-fx-border-color", color),
                    ("-fx-border-width", fmt(stroke.width)),
                    ("-fx-border-insets", fmt(inset)),
                ]
                if stroke.style in ("dashed", "dotted"):
                    props.append(("-fx-border-style", stroke.style))
                if any(style.radii):
                    props.append(("-fx-border-radius", radii))
        self.common_effects(node, props, path)
        return props

    def common_effects(self, node: ir.Node, props: list[tuple[str, str]], path: str) -> None:
        style = node.style
        if style.opacity < 0.9999:
            props.append(("-fx-opacity", fmt(style.opacity)))
        if style.shadows:
            shadow = style.shadows[0]
            kind = "innershadow" if shadow.inner else "dropshadow"
            props.append(
                (
                    "-fx-effect",
                    f"{kind}(gaussian, {color_css(shadow.color)}, {fmt(min(shadow.blur, 127))}, 0, "
                    f"{fmt(shadow.offset_x)}, {fmt(shadow.offset_y)})",
                )
            )
            if shadow.spread:
                self.note("gölge yayılımı (spread) yaklaşık", 6, path)
        if style.blur:
            self.note("katman bulanıklığı çizilmedi", 6, path)
        if style.blend_mode in BLEND:
            props.append(("-fx-blend-mode", BLEND[style.blend_mode]))

    def box_style(self, node: ir.Node, path: str) -> str:
        cls = self.style_class(node)
        props = self.box_props(node, path)
        if props:
            self.rules.append((f".{cls}", props))
        return cls

    def font_props(self, text_node: ir.Node, path: str) -> list[tuple[str, str]]:
        text = text_node.text
        if text is None or not text.paragraphs or not text.paragraphs[0].runs:
            return []
        runs = [r for p in text.paragraphs for r in p.runs]
        run = runs[0]
        styles = {(r.font_family, r.font_size, r.font_weight, r.italic, r.color) for r in runs}
        if len(styles) > 1:
            self.note("karışık stilli metin ilk stille çizildi", 6, path)
        props = [
            ("-fx-font-family", f'"{run.font_family}"'),
            ("-fx-font-size", f"{fmt(run.font_size)}px"),
            ("-fx-font-weight", str(run.font_weight)),
        ]
        if run.italic:
            props.append(("-fx-font-style", "italic"))
        if run.color is not None:
            props.append(("-fx-text-fill", color_css(run.color)))
        if run.underline:
            props.append(("-fx-underline", "true"))
        if run.strikethrough:
            self.note("üstü çizili metin", 6, path)
        if run.text_transform not in ("none", ""):
            self.note("büyük/küçük harf dönüşümü (text-transform)", 6, path)
        if run.line_height is not None and abs(run.line_height - 1.2) > 0.05:
            self.note("satır yüksekliği", 6, path)
        align = text.paragraphs[0].align
        props.append(("-fx-text-alignment", {"justify": "justify"}.get(align, align)))
        return props

    def text_style(self, node: ir.Node, text_node: ir.Node, path: str) -> str:
        cls = self.style_class(node)
        props = self.box_props(node, path) + self.font_props(text_node, path)
        if text_node.text is not None:
            vertical = text_node.text.vertical_align
            horizontal = text_node.text.paragraphs[0].align if text_node.text.paragraphs else "left"
            props.append(("-fx-alignment", _css_pos(vertical, horizontal)))
        if props:
            self.rules.append((f".{cls}", props))
        return cls

    def control_style(
        self, node: ir.Node, control: JControl, text_node: ir.Node | None, path: str
    ) -> str:
        cls = self.style_class(node)
        props = self.box_props(node, path)
        designed = bool(node.style.fills or node.style.strokes) or control.control_class == "Label"
        if designed:
            if not any(k == "-fx-background-color" for k, _ in props):
                props.insert(0, ("-fx-background-color", "transparent"))
            props += [("-fx-background-insets", "0")]
        else:
            # SPEC 5.3: nothing designed -> keep the light Modena look, not an invisible control
            self.note("dolgusu ve kenarlığı olmayan kontrol varsayılan görünümle çizildi", 7, path)
        if control.role in (Role.STATUS, Role.SWITCH):
            self.note("durum (varyant) renkleri henüz CSS'e çevrilmedi", 7, path)
        if text_node is not None:
            font = self.font_props(text_node, path)
            if control.role in TEXT_PROMPT_ROLES:
                font += [
                    (k.replace("-fx-text-fill", "-fx-prompt-text-fill"), v)
                    for k, v in font
                    if k == "-fx-text-fill"
                ]
            props += [p for p in font if p[0] != "-fx-text-alignment"]
            if text_node is not node:
                r = text_node.rect
                pad = (r.y, node.rect.width - r.x - r.width, node.rect.height - r.y - r.height, r.x)
                props.append(("-fx-padding", " ".join(fmt(max(0.0, v)) for v in pad)))
            if text_node.text is not None and text_node.text.paragraphs:
                props.append(
                    (
                        "-fx-alignment",
                        _css_pos(text_node.text.vertical_align, text_node.text.paragraphs[0].align),
                    )
                )
        elif control.control_class not in ("Label",):
            props.append(("-fx-padding", "0"))
        self.rules.append((f"#{control.java_name}", props))
        # SPEC 5.3: keyboard focus stays visible after the Modena reset
        border = dict(props)
        if designed and control.control_class not in ("Label", "ImageView", "ProgressBar"):
            colors = [c for c in (border.get("-fx-border-color"),) if c] + ["-p2fx-focus-color"]
            widths = [w for w in (border.get("-fx-border-width"),) if w] + ["2"]
            insets = [i for i in (border.get("-fx-border-insets"),) if i] + ["-3"]
            focus = [
                ("-fx-border-color", ", ".join(colors)),
                ("-fx-border-width", ", ".join(widths)),
                ("-fx-border-insets", ", ".join(insets)),
            ]
            if "-fx-border-radius" in border:
                focus.append(
                    (
                        "-fx-border-radius",
                        f"{border['-fx-border-radius']}, {border['-fx-border-radius']}",
                    )
                )
            self.rules.append((f"#{control.java_name}:focused", focus))
        return cls

    def css(self) -> str:
        lines = [
            f"/* {GENERATED_NOTE} */",
            f"/* Screen {self.js.name}: {self.js.screen.page} / {self.js.screen.board} */",
            "",
        ]
        for selector, props in self.rules:
            lines.append(f"{selector} {{")
            lines.extend(f"    {k}: {v};" for k, v in props)
            lines.append("}")
            lines.append("")
        return "\n".join(lines)


def _text_of(node: ir.Node) -> ir.Node | None:
    if node.text is not None:
        return node
    return next((n for n in node.walk()[1:] if n.text is not None and n.role is None), None)


def _pos(vertical: str, horizontal: str) -> str:
    v, h = _POS_V.get(vertical, "TOP"), _POS_H.get(horizontal, "LEFT")
    if v == "CENTER" and h == "CENTER":
        return "CENTER"
    return f"{v}_{h}"


def _css_pos(vertical: str, horizontal: str) -> str:
    v = {"top": "TOP", "center": "CENTER", "bottom": "BOTTOM"}.get(vertical, "TOP")
    h = {"left": "LEFT", "center": "CENTER", "right": "RIGHT", "justify": "LEFT"}.get(
        horizontal, "LEFT"
    )
    pos = "CENTER" if (v, h) == ("CENTER", "CENTER") else f"{v}_{h}"
    return pos.lower().replace("_", "-")


def render_screen(js: JScreen, controller: str) -> ScreenOutput:
    writer = _ScreenWriter(js, controller)
    fxml = writer.document()
    return ScreenOutput(fxml, writer.css(), sorted(writer.messages.items()), writer.notes)


def group_notes(notes: list[Note]) -> dict[tuple[str, int], list[str]]:
    grouped: dict[tuple[str, int], list[str]] = defaultdict(list)
    for note in notes:
        if note.path not in grouped[(note.category, note.stage)]:
            grouped[(note.category, note.stage)].append(note.path)
    return dict(sorted(grouped.items(), key=lambda kv: (kv[0][1], kv[0][0])))
