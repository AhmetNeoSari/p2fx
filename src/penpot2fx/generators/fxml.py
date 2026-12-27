"""IR node tree -> FXML, screen CSS and message entries (SPEC 4.2, 5.1, 5.2).

Stage 3 covers the common subset: flex boxes, absolute positioning, grid basics, solid and
gradient fills, borders, radii, one shadow, text style and the role controls. Everything
approximated or left for later stages is collected in `notes` and reported (SPEC G9).
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Final
from xml.sax.saxutils import quoteattr

from penpot2fx import ir
from penpot2fx.analyzer.convert import fmt
from penpot2fx.generators.files import GENERATED_NOTE
from penpot2fx.generators.javamodel import (
    GenerationError,
    JControl,
    JScreen,
    anchor_class,
    column_field,
    upper_first,
)
from penpot2fx.naming import Role

CONTAINER_ROLES: Final = frozenset({Role.FORM, Role.INCLUDE, Role.SCREEN, Role.DIALOG})
TEXT_PROMPT_ROLES: Final = frozenset(
    {Role.INPUT, Role.PASSWORD, Role.TEXTAREA, Role.COMBO, Role.DATE}
)
FOCUSABLE: Final = frozenset(
    {
        "Button",
        "Hyperlink",
        "ToggleButton",
        "CheckBox",
        "RadioButton",
        "TextField",
        "PasswordField",
        "TextArea",
        "ComboBox",
        "ListView",
        "TableView",
        "DatePicker",
        "Slider",
    }
)
TEXTUAL_CONTROLS: Final = frozenset(
    {"Button", "Hyperlink", "ToggleButton", "CheckBox", "RadioButton", "Label"}
)
PRESSABLE: Final = frozenset({"Button", "Hyperlink", "ToggleButton"})
# Later rules win between equally specific selectors: values first, interaction states on top
STATE_ORDER: Final = ("on", "off", "selected", "hover", "pressed", "focused", "disabled")
# A light look for states the design does not draw (SPEC 5.3); factors of the base opacity
DEFAULT_OPACITY: Final = {"hover": 0.85, "pressed": 0.7, "disabled": 0.4}
SELECTED_EFFECT: Final = "innershadow(gaussian, rgba(0, 0, 0, 0.35), 8, 0, 0, 1)"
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
PLACEHOLDER: Final = "#e2e8f0"  # stands in for an image JavaFX cannot show
_FRACTION: Final = re.compile(r'pref(?:Width|Height)="\d+\.\d')
DISTRIBUTED: Final = frozenset({"space-between", "space-around", "space-evenly"})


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
    cells: dict[str, str] = field(default_factory=dict)  # list -> its row template's FXML


# selected rows of a list or table without a designed selected state (SPEC 5.3)
SELECTED_ROW: Final = "rgba(0, 0, 0, 0.06)"


def cell_fxml_name(js: JScreen, collection: str) -> str:
    """FXML of a list's row template, next to the screen's."""
    return f"{js.name}{upper_first(collection)}Row.fxml"


def cell_id(column: ir.Column) -> str:
    """fx:id of a value in a row template; 'item' for a list of plain strings."""
    return column.field or "item"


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


# The JavaFX CSS properties the generator writes (JavaFX CSS Reference Guide, JavaFX 11-17).
# JavaFX ignores an unknown property silently, so css() refuses anything else; looked-up
# colours (-color-*, -p2fx-*) are variables, not properties.
CSS_PROPERTIES: Final = frozenset(
    {
        "-fx-alignment",
        "-fx-background",
        "-fx-background-color",
        "-fx-background-image",
        "-fx-background-insets",
        "-fx-background-position",
        "-fx-background-radius",
        "-fx-background-repeat",
        "-fx-background-size",
        "-fx-blend-mode",
        "-fx-cell-size",  # Cell: row height of lists and tables
        "-fx-border-color",
        "-fx-border-insets",
        "-fx-border-radius",
        "-fx-border-style",
        "-fx-border-width",
        "-fx-effect",
        "-fx-fill",
        "-fx-font-family",
        "-fx-font-size",
        "-fx-font-style",
        "-fx-font-weight",
        "-fx-max-width",  # Region: lets a column header's label use the column's width
        "-fx-opacity",
        "-fx-label-padding",
        "-fx-padding",
        "-fx-prompt-text-fill",
        "-fx-size",  # TableColumnHeader: header height
        "-fx-strikethrough",
        "-fx-stroke",
        "-fx-stroke-dash-array",
        "-fx-stroke-line-cap",
        "-fx-stroke-line-join",
        "-fx-stroke-type",
        "-fx-stroke-width",
        "-fx-text-alignment",
        "-fx-text-fill",
        "-fx-underline",
    }
)


def css_property_known(name: str) -> bool:
    return name in CSS_PROPERTIES or name.startswith(("-color-", "-p2fx-"))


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
    children_tag: str = "children"  # the property the child elements go into


class _ScreenWriter:
    def __init__(
        self,
        js: JScreen,
        controller: str,
        design: ir.Design,
        parts: dict[str, str] | None = None,
    ) -> None:
        self.js = js
        self.parts = parts or {}  # include part name -> its FXML on the class path
        self.design = design
        self.controller = controller
        self.imports: set[str] = set()
        self.rules: list[tuple[str, list[tuple[str, str]]]] = []
        self.effects: dict[str, str] = {}  # node id -> <effect> property element
        self.text_pads: dict[str, tuple[float, float, float, float]] = {}  # control -> text box
        self.icons: dict[str, list[ir.Node]] = {}  # control -> the nodes of its graphic
        self.messages: dict[str, str] = {}
        self.notes: list[Note] = []
        self.classes: dict[str, str] = {}
        self.controls = {c.node.id: c for c in js.controls}
        # combo / list / table node -> what the design says about its items (ADR-014)
        self.collections = {f.node_ids[0]: f for f in js.screen.fields if f.collection is not None}
        self.cells: dict[str, str] = {}  # list -> row template FXML
        self.cell_ids: dict[str, str] = {}  # node in a row template -> fx:id
        # nodes that overlays are placed against, on any screen (SPEC 5.4)
        self.anchors = {
            a.navigation.overlay.anchor
            for screen in design.screens
            for a in screen.actions
            if a.navigation and a.navigation.overlay and a.navigation.overlay.anchor
        }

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
        root = self.element(self.js.screen.root, None, "root", self.js.screen.name, (True, True))
        if self.js.screen.part:
            # a part brings its own styles; colour variables come from the screen around it
            root.attrs.append(("stylesheets", f"@{self.js.css_name}.css"))
            classes = [v for k, v in root.attrs if k == "styleClass"]
            root.attrs = [(k, v) for k, v in root.attrs if k != "styleClass"]
            root.attrs.append(("styleClass", ",".join([*classes, "p2fx-part"])))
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
        # an attribute may be set twice (hidden and absolute both unmanage a node): last wins
        unique = dict(element.attrs)
        attrs = "".join(f" {k}={quoteattr(v)}" for k, v in unique.items())
        if not element.children and not element.text_children:
            lines.append(f"{pad}<{element.tag}{attrs}/>")
            return
        lines.append(f"{pad}<{element.tag}{attrs}>")
        for raw in element.text_children:
            lines.extend(f"{pad}    {line}" for line in raw.split("\n"))
        if element.children:
            lines.append(f"{pad}    <{element.children_tag}>")
            for child in element.children:
                self._write(child, depth + 2, lines)
            lines.append(f"{pad}    </{element.children_tag}>")
        lines.append(f"{pad}</{element.tag}>")

    def element(
        self,
        node: ir.Node,
        parent: ir.Node | None,
        parent_kind: str,
        path: str,
        resizes: tuple[bool, bool] = (False, False),
    ) -> _Element:
        """`resizes`: whether the node can change size at run time (horizontal, vertical)."""
        control = self.controls.get(node.id)
        if node.include and parent is not None:
            # the part's own FXML; it is drawn and styled there (SPEC 3.1)
            if node.include not in self.parts:
                raise GenerationError(f"{path}: include part {node.include} has no FXML")
            element = _Element("fx:include", [("source", self.parts[node.include])])
        elif control is not None and control.control_class:
            element = self.control_element(node, control, path)
        elif node.kind in (ir.NodeKind.FRAME, ir.NodeKind.GROUP) or (
            control is not None and control.role in CONTAINER_ROLES
        ):
            element = self.container(node, path, resizes)
        elif node.kind is ir.NodeKind.TEXT:
            element = self.text_element(node, path)
        elif node.kind is ir.NodeKind.BOOL and not node.path:
            element = self.bool_element(node, path)
        elif node.kind in (ir.NodeKind.PATH, ir.NodeKind.BOOL):
            element = self.path_element(node, path)
        elif node.kind is ir.NodeKind.CIRCLE:
            element = self.ellipse_element(node)
        else:
            element = _Element(self.use("javafx.scene.layout.Region"))
            element.attrs.append(("styleClass", self.box_style(node, path)))
            if node.kind is ir.NodeKind.SVG_RAW:
                self.note("ham SVG yerine boş kutu kondu", 0, path)
        if control is not None and control.control_class:
            element.attrs.insert(0, ("fx:id", control.java_name))
        elif node.id in self.cell_ids:
            element.attrs.insert(0, ("fx:id", self.cell_ids[node.id]))
        if node.id in self.effects:
            element.text_children.append(self.effects[node.id])
        if node.id in self.anchors:
            # FXML splits a list attribute at commas
            classes = [v for k, v in element.attrs if k == "styleClass"]
            element.attrs = [(k, v) for k, v in element.attrs if k != "styleClass"]
            element.attrs.append(("styleClass", ",".join([*classes, anchor_class(node.id)])))
        if node.style.hidden:
            element.attrs += [("visible", "false"), ("managed", "false")]
        if node.rotation:
            element.attrs.append(("rotate", fmt(node.rotation)))
        if parent is not None:
            element = self.place(element, node, parent, parent_kind, path, resizes)
        elif parent_kind == "graphic":
            # a control's icon: the control places it; a region keeps its designed size
            if element.tag not in ("SVGPath", "Ellipse", "BoolShape"):
                element.attrs += self.size_attrs(node, "fix", "fix")
        elif parent_kind == "cell":
            # a row template: as wide as the list (the cell sets its width), designed height
            element.attrs += [
                ("prefWidth", fmt(node.rect.width)),
                ("prefHeight", fmt(node.rect.height)),
                ("minHeight", "-Infinity"),
            ]
        else:
            element.attrs += [
                ("prefWidth", fmt(node.rect.width)),
                ("prefHeight", fmt(node.rect.height)),
            ]
        return element

    def container(self, node: ir.Node, path: str, resizes: tuple[bool, bool]) -> _Element:
        layout = node.layout
        attrs: list[tuple[str, str]] = []
        extra: list[str] = []
        kind = "pane"
        border = _border_inset(node.style)
        if isinstance(layout, ir.FlexLayout):
            column = layout.direction == "column"
            gap = layout.row_gap if column else layout.column_gap
            if layout.wrap and not _single_line(node):
                tag = self.use("javafx.scene.layout.FlowPane")
                kind = "flow"
                if column:
                    attrs.append(("orientation", "VERTICAL"))
                attrs += [("hgap", fmt(layout.column_gap)), ("vgap", fmt(layout.row_gap))]
                if layout.justify_content in DISTRIBUTED:
                    self.note(f"sarmalı flex'te '{layout.justify_content}' başa yaslandı", 0, path)
            else:
                if layout.wrap:
                    self.note("tek satıra sığan sarmalı flex sarmasız kutuya çevrildi", 0, path)
                tag = self.use("javafx.scene.layout.VBox" if column else "javafx.scene.layout.HBox")
                kind = "vbox" if column else "hbox"
                if gap and not self.distributes(node):
                    attrs.append(("spacing", fmt(gap)))
            main, cross = layout.justify_content, layout.align_items
            if kind == "flow":
                # lines as a block follow align-content; items in a line follow align-items
                line_cross = layout.align_content if layout.align_content != "stretch" else "start"
                if column:
                    attrs.append(("columnHalignment", _POS_H.get(cross, "LEFT")))
                    attrs.append(("alignment", _pos(main, line_cross)))
                else:
                    attrs.append(("rowValignment", _POS_V.get(cross, "TOP")))
                    attrs.append(("alignment", _pos(line_cross, main)))
            else:
                vertical, horizontal = (main, cross) if column else (cross, main)
                attrs.append(("alignment", _pos(vertical, horizontal)))
            extra.append(self.insets("padding", _shrink(layout.padding, border)))
        elif isinstance(layout, ir.GridLayout):
            tag = self.use("javafx.scene.layout.GridPane")
            kind = "grid"
            attrs += [("hgap", fmt(layout.column_gap)), ("vgap", fmt(layout.row_gap))]
            extra.append(self.insets("padding", _shrink(layout.padding, border)))
            tracks = self.grid_constraints(layout, node, path, resizes)
            extra += tracks
            if any(_FRACTION.search(t) for t in tracks):
                # pixel snapping would round every fractional track up and shift later cells
                attrs.append(("snapToPixel", "false"))
        elif (resizes[0] or resizes[1]) and node.children:
            tag = self.use(f"{self.base_package}.ConstraintPane")
            kind = "constraint"
            attrs += [
                ("designWidth", fmt(node.rect.width)),
                ("designHeight", fmt(node.rect.height)),
            ]
        else:
            tag = self.use("javafx.scene.layout.Pane")
        if node.style.clip_content and node.kind is ir.NodeKind.FRAME and _overflows(node):
            attrs.append((f"{self.use(f'{self.base_package}.ViewSupport')}.clipToBounds", "true"))
        element = _Element(tag, attrs)
        element.attrs.append(("styleClass", self.box_style(node, path)))
        element.text_children = [e for e in extra if e]
        cells = self.grid_cells(node.layout) if isinstance(node.layout, ir.GridLayout) else {}
        children: list[_Element] = []
        drawn = node.children
        if node.mask:
            # Penpot masks with the first child's outline; JavaFX clips with a shape
            mask, drawn = node.children[0], node.children[1:]
            clip = self.outline(mask, f"{path} / {mask.name}")
            if clip is not None:
                element.text_children.append(f"<clip>\n{self.render(clip)}\n</clip>")
            if mask.style.opacity < 0.9999 or any(f.gradient for f in mask.style.fills):
                self.note("yumuşak (saydam ya da gradyanlı) maske keskin kırpma oldu", 0, path)
        for child in drawn:
            child_path = f"{path} / {child.name}"
            child_element = self.element(
                child, node, kind, child_path, self.child_resizes(child, kind, resizes)
            )
            if kind == "grid" and isinstance(node.layout, ir.GridLayout):
                cell = cells.get(child.id) or ir.GridCell((child.id,), 1, 1)
                if child.id not in cells and not child.sizing.absolute:
                    self.note("grid hücresi olmayan öğe ilk hücreye kondu", 0, child_path)
                child_element.attrs += [
                    ("GridPane.rowIndex", str(cell.row - 1)),
                    ("GridPane.columnIndex", str(cell.column - 1)),
                ]
                if cell.row_span > 1:
                    child_element.attrs.append(("GridPane.rowSpan", str(cell.row_span)))
                if cell.column_span > 1:
                    child_element.attrs.append(("GridPane.columnSpan", str(cell.column_span)))
                child_element.attrs += self.cell_alignment(node.layout, cell)
            children.append(child_element)
        leveled = node.layout is not None and len({c.sizing.z_index for c in drawn}) > 1
        stacked = leveled or (node.paint_reversed and any(c.sizing.absolute for c in drawn))
        if stacked:
            # front to back: the higher z-index, then Penpot's top layer. The flow is the
            # reverse of the paint order (first child on top), and an absolute child overlaps it
            last = len(drawn) - 1
            front = sorted(
                range(len(drawn)),
                key=lambda i: (
                    -drawn[i].sizing.z_index if leveled else 0,
                    i if node.paint_reversed else last - i,
                ),
            )
            for order, index in enumerate(front):
                children[index].attrs.append(("viewOrder", str(order)))
        if kind in ("pane", "constraint", "grid"):
            children = self.reading_order(
                drawn, children, cells, stacked=stacked, top_first=node.paint_reversed
            )
        distributes = kind in ("hbox", "vbox") and self.distributes(node)
        if distributes:
            children = self.with_spacers(node, children)
        if distributes or (kind in ("hbox", "vbox", "flow") and _fractional(node)):
            # each spacer or fractional item would be rounded up and the error would add up
            element.attrs.insert(-1, ("snapToPixel", "false"))
        element.children = children
        return element

    def reading_order(
        self,
        nodes: tuple[ir.Node, ...],
        elements: list[_Element],
        cells: dict[str, ir.GridCell],
        *,
        stacked: bool = False,
        top_first: bool = False,
    ) -> list[_Element]:
        """Tab goes through children in their order, which in Penpot is the paint order
        (`top_first`: reversed, as in a grid). With controls in two or more children, put
        them in reading order (grid cell, or top then left) and keep the paint order with
        viewOrder (SPEC 5.3); `stacked`: the elements already carry it."""

        def focusable(n: ir.Node) -> bool:
            return any(
                (c := self.controls.get(d.id)) is not None and c.control_class in FOCUSABLE
                for d in n.walk()
            )

        if sum(1 for n in nodes if focusable(n)) < 2:
            return elements

        def key(index: int) -> tuple[float, float, int]:
            n = nodes[index]
            cell = cells.get(n.id)
            if cell is not None:
                return (cell.row, cell.column, index)
            return (round(n.rect.y), round(n.rect.x), index)

        order = sorted(range(len(nodes)), key=key)
        if order == list(range(len(nodes))):
            return elements
        if not stacked:
            for index, element in enumerate(elements):
                # a lower viewOrder is drawn on top: the last painted child gets the lowest
                element.attrs.append(("viewOrder", str(index if top_first else -index)))
        return [elements[i] for i in order]

    @property
    def base_package(self) -> str:
        return self.js.frontend_package.rsplit(".", 1)[0]

    @staticmethod
    def child_resizes(
        child: ir.Node, parent_kind: str, resizes: tuple[bool, bool]
    ) -> tuple[bool, bool]:
        if child.sizing.absolute:
            return (False, False)
        if parent_kind in ("hbox", "vbox", "flow", "grid"):
            return (
                child.sizing.horizontal in ("fill", "auto"),
                child.sizing.vertical in ("fill", "auto"),
            )
        if parent_kind == "constraint":
            return (
                resizes[0] and child.constraints.horizontal in ("leftright", "scale"),
                resizes[1] and child.constraints.vertical in ("topbottom", "scale"),
            )
        return (False, False)

    @staticmethod
    def distributes(node: ir.Node) -> bool:
        """space-between / around / evenly without a child that fills the main axis."""
        layout = node.layout
        if not isinstance(layout, ir.FlexLayout) or (layout.wrap and not _single_line(node)):
            return False
        if layout.justify_content not in DISTRIBUTED:
            return False
        column = layout.direction == "column"
        managed = [c for c in node.children if not c.sizing.absolute and not c.style.hidden]
        fills = any(
            (c.sizing.vertical if column else c.sizing.horizontal) == "fill" for c in managed
        )
        return bool(managed) and not fills

    def with_spacers(self, node: ir.Node, children: list[_Element]) -> list[_Element]:
        """SPEC 5.1: growing Regions share the free space like the flex distribution."""
        layout = node.layout
        assert isinstance(layout, ir.FlexLayout)
        column = layout.direction == "column"
        gap = layout.row_gap if column else layout.column_gap
        axis = "Height" if column else "Width"
        grow = ("VBox.vgrow" if column else "HBox.hgrow", "ALWAYS")
        region = self.use("javafx.scene.layout.Region")

        def spacer(minimum: float, preferred: float) -> _Element:
            return _Element(
                region,
                [
                    (f"min{axis}", fmt(minimum)),
                    (f"pref{axis}", fmt(preferred)),
                    (f"max{axis}", "Infinity"),
                    grow,
                ],
            )

        mode = layout.justify_content
        managed = [
            i for i, c in enumerate(node.children) if not c.sizing.absolute and not c.style.hidden
        ]
        out: list[_Element] = []
        for index, element in enumerate(children):
            if index in managed:
                position = managed.index(index)
                if position == 0 and mode == "space-evenly":
                    out.append(spacer(0, gap))
                elif position == 0 and mode == "space-around":
                    out.append(spacer(0, gap / 2))
                elif position > 0 and mode == "space-around":
                    out += [spacer(gap / 2, gap / 2), spacer(gap / 2, gap / 2)]
                elif position > 0:
                    out.append(spacer(gap, gap))
            out.append(element)
            if index == managed[-1]:
                if mode == "space-evenly":
                    out.append(spacer(0, gap))
                elif mode == "space-around":
                    out.append(spacer(0, gap / 2))
        return out

    def grid_cells(self, layout: ir.GridLayout) -> dict[str, ir.GridCell]:
        return {node_id: cell for cell in layout.cells for node_id in cell.node_ids}

    @staticmethod
    def cell_alignment(layout: ir.GridLayout, cell: ir.GridCell) -> list[tuple[str, str]]:
        """Penpot places an item at the start of its cell unless told otherwise."""
        vertical = layout.align_items if cell.align_self == "auto" else cell.align_self
        horizontal = layout.justify_items if cell.justify_self == "auto" else cell.justify_self
        return [
            ("GridPane.valignment", {"center": "CENTER", "end": "BOTTOM"}.get(vertical, "TOP")),
            ("GridPane.halignment", {"center": "CENTER", "end": "RIGHT"}.get(horizontal, "LEFT")),
        ]

    def grid_constraints(
        self, layout: ir.GridLayout, node: ir.Node, path: str, resizes: tuple[bool, bool]
    ) -> list[str]:
        out = []
        pad = layout.padding
        for tag, tracks, size, inner, gap, fixed in (
            (
                "columnConstraints",
                layout.columns,
                "Width",
                node.rect.width - pad.left - pad.right,
                layout.column_gap,
                not resizes[0],
            ),
            (
                "rowConstraints",
                layout.rows,
                "Height",
                node.rect.height - pad.top - pad.bottom,
                layout.row_gap,
                not resizes[1],
            ),
        ):
            if not tracks:
                continue
            # Penpot: % of the inner size; JavaFX: % of the inner size minus the gaps
            free = inner - gap * (len(tracks) - 1)
            scale = inner / free if free > 0 else 1.0
            if not fixed and sum(t.value for t in tracks if t.kind == "percent") * scale > 100.01:
                self.note("grid yüzdeleri alana sığmıyor; orantılı küçültüldü", 0, path)
            cls = self.use(
                "javafx.scene.layout.ColumnConstraints"
                if size == "Width"
                else "javafx.scene.layout.RowConstraints"
            )
            grow = "hgrow" if size == "Width" else "vgrow"
            flex_total = sum(t.value for t in tracks if t.kind == "flex")
            # only fr tracks: their weights become percentages; JavaFX has no fr unit
            weighted = all(t.kind == "flex" for t in tracks) and flex_total > 0
            if not weighted and len({t.value for t in tracks if t.kind == "flex"}) > 1:
                self.note("grid'de farklı fr ağırlıkları eşit paylaştırıldı", 0, path)
            items = []
            for track in tracks:
                if track.kind == "fixed":
                    v = fmt(track.value)
                    items.append(f'<{cls} min{size}="{v}" pref{size}="{v}" max{size}="{v}"/>')
                elif track.kind == "percent" and fixed:
                    # the grid never resizes on this axis: the track is the designed length
                    v = fmt(track.value / 100 * inner)
                    items.append(f'<{cls} min{size}="{v}" pref{size}="{v}" max{size}="{v}"/>')
                elif track.kind == "percent":
                    items.append(f'<{cls} percent{size}="{fmt(track.value * scale)}"/>')
                elif track.kind == "flex" and weighted:
                    share = fmt(track.value / flex_total * 100)
                    items.append(f'<{cls} percent{size}="{share}" {grow}="ALWAYS"/>')
                elif track.kind == "flex":
                    items.append(f'<{cls} {grow}="ALWAYS"/>')
                else:
                    items.append(f"<{cls}/>")
            out.append(f"<{tag}>\n" + "\n".join(f"    {i}" for i in items) + f"\n</{tag}>")
        return out

    def insets(self, tag: str, padding: ir.Padding) -> str:
        if all(fmt(v) == "0" for v in (padding.top, padding.right, padding.bottom, padding.left)):
            return ""
        insets = self.use("javafx.geometry.Insets")
        return (
            f'<{tag}><{insets} top="{fmt(padding.top)}" right="{fmt(padding.right)}" '
            f'bottom="{fmt(padding.bottom)}" left="{fmt(padding.left)}"/></{tag}>'
        )

    def place(
        self,
        element: _Element,
        node: ir.Node,
        parent: ir.Node,
        parent_kind: str,
        path: str,
        resizes: tuple[bool, bool],
    ) -> _Element:
        """Size and position inside the parent; may return a wrapper around the element."""
        sizing = node.sizing
        rect = node.rect
        # not a Region: no min/pref/max size (an ImageView is sized by fitWidth/fitHeight)
        is_shape = element.tag in ("SVGPath", "Ellipse", "BoolShape", "ImageView")
        if parent_kind == "constraint" and not sizing.absolute:
            h = node.constraints.horizontal or "left"
            v = node.constraints.vertical or "top"
            owner = self.use(f"{self.base_package}.ConstraintPane")
            element.attrs.append(
                (
                    f"{owner}.frame",
                    f"{fmt(rect.x)} {fmt(rect.y)} {fmt(rect.width)} {fmt(rect.height)}",
                )
            )
            if h != "left":
                element.attrs.append((f"{owner}.horizontal", h))
            if v != "top":
                element.attrs.append((f"{owner}.vertical", v))
            stretched = h in ("leftright", "scale") or v in ("topbottom", "scale")
            if is_shape and stretched and node.style.strokes:
                self.note("gerilen vektör şeklin çizgi kalınlığı da ölçekleniyor", 0, path)
            if not is_shape:
                element.attrs += self.size_attrs(
                    node,
                    "stretch" if h in ("leftright", "scale") else "fix",
                    "stretch" if v in ("topbottom", "scale") else "fix",
                )
            return element
        if parent_kind in ("pane", "root", "constraint") or sizing.absolute:
            element.attrs += [("layoutX", fmt(rect.x)), ("layoutY", fmt(rect.y))]
            unmanaged = sizing.absolute and parent_kind not in ("pane", "root", "constraint")
            if unmanaged:
                element.attrs.append(("managed", "false"))
            if not is_shape:
                element.attrs += self.size_attrs(node, "fix", "fix")
                if unmanaged:
                    # no parent sizes an unmanaged node: ViewSupport gives it its size
                    element.attrs.append((f"{self.view_support}.absolute", "true"))
            return element
        if node.rotation:
            # Penpot lays out the rotated outline; a Group's bounds include its child's rotation
            if not is_shape:
                element.attrs += self.size_attrs(node, "fix", "fix")
            element = self.wrap(element, self.use("javafx.scene.Group"), [])
            return self.place_in_box(element, node, parent, parent_kind, path, "fix", "fix")
        if is_shape:
            # a JavaFX shape's layout bounds include its stroke; Penpot's do not
            element = self.wrap(element, self.use("javafx.scene.layout.Pane"), [])
            element.attrs += self.size_attrs(node, "fix", "fix")
            return self.place_in_box(element, node, parent, parent_kind, path, "fix", "fix")
        horizontal, vertical = sizing.horizontal, sizing.vertical
        if node.text is not None and node.text.grow == "auto-width":
            horizontal = vertical = "auto"
        elif node.text is not None and node.text.grow == "auto-height":
            vertical = "auto"
        element.attrs += self.size_attrs(node, horizontal, vertical)
        for attr, value in (
            ("minWidth", sizing.min_width),
            ("maxWidth", sizing.max_width),
            ("minHeight", sizing.min_height),
            ("maxHeight", sizing.max_height),
        ):
            if value is not None:
                element.attrs = [(k, v) for k, v in element.attrs if k != attr]
                element.attrs.append((attr, fmt(value)))
        return self.place_in_box(element, node, parent, parent_kind, path, horizontal, vertical)

    def place_in_box(
        self,
        element: _Element,
        node: ir.Node,
        parent: ir.Node,
        parent_kind: str,
        path: str,
        horizontal: str,
        vertical: str,
    ) -> _Element:
        sizing = node.sizing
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
        layout = parent.layout
        if (
            parent_kind in ("hbox", "vbox")
            and isinstance(layout, ir.FlexLayout)
            and sizing.align_self
            and sizing.align_self != layout.align_items
        ):
            cross = horizontal if parent_kind == "vbox" else vertical
            if sizing.align_self == "stretch":
                axis = "Width" if parent_kind == "vbox" else "Height"
                element.attrs = [(k, v) for k, v in element.attrs if k != f"max{axis}"]
                element.attrs.append((f"max{axis}", "Infinity"))
            elif cross != "fill":
                element = self.align_self(element, parent_kind, sizing.align_self)
        return element

    def align_self(self, element: _Element, parent_kind: str, align: str) -> _Element:
        """JavaFX boxes align all children alike: one child goes into an aligned wrapper."""
        if parent_kind == "vbox":
            tag = self.use("javafx.scene.layout.HBox")
            position = {"start": "TOP_LEFT", "center": "TOP_CENTER", "end": "TOP_RIGHT"}[align]
            attrs = [("alignment", position), ("maxWidth", "Infinity")]
        else:
            tag = self.use("javafx.scene.layout.VBox")
            position = {"start": "TOP_LEFT", "center": "CENTER_LEFT", "end": "BOTTOM_LEFT"}[align]
            attrs = [("alignment", position), ("maxHeight", "Infinity")]
        return self.wrap(element, tag, [*attrs, ("pickOnBounds", "false")])

    @staticmethod
    def wrap(element: _Element, tag: str, attrs: list[tuple[str, str]]) -> _Element:
        """Puts `element` into a new container that takes over its parent constraints."""
        owned = ("HBox.", "VBox.", "GridPane.", "FlowPane.")
        moved = [(k, v) for k, v in element.attrs if k.startswith(owned)]
        element.attrs = [(k, v) for k, v in element.attrs if not k.startswith(owned)]
        margins = [
            t for t in element.text_children if t.startswith(tuple(f"<{o}margin" for o in owned))
        ]
        element.text_children = [t for t in element.text_children if t not in margins]
        if any(k in ("visible", "managed") for k, _ in element.attrs):
            moved += [(k, v) for k, v in element.attrs if k in ("visible", "managed")]
        wrapper = _Element(tag, [*attrs, *moved], [element], margins)
        return wrapper

    def size_attrs(self, node: ir.Node, horizontal: str, vertical: str) -> list[tuple[str, str]]:
        """fix: exactly the designed size; fill: grows and may shrink to 0 like Penpot
        (content overflows rather than pushing the parent); auto: hugs the content;
        stretch: a constraint resizes it, never below what its content needs."""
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
                attrs += [
                    (f"min{axis}", "0"),
                    (f"pref{axis}", fmt(value)),
                    (f"max{axis}", "Infinity"),
                ]
            elif mode == "stretch":
                # set by a constraint: may shrink down to what its own content needs
                attrs += [(f"pref{axis}", fmt(value)), (f"max{axis}", "Infinity")]
            elif mode == "auto":
                attrs += [(f"min{axis}", USE_PREF), (f"max{axis}", USE_PREF)]
        return attrs

    # -- leaves --------------------------------------------------------------------------

    def text_element(self, node: ir.Node, path: str) -> _Element:
        if node.text is not None and _mixed(node.text):
            return self.text_flow(node, node.text, path)
        tag = self.use("javafx.scene.control.Label")
        text = _display_text(node.text) if node.text else ""
        key = f"{self.js.css_name}.text.{short_hash(node.id)}"
        attrs = [("text", self.message(key, text))]
        if node.text is not None and node.text.grow != "auto-width":
            attrs.append(("wrapText", "true"))
        if node.text is not None:
            attrs.append((f"{self.view_support}.lineHeight", fmt(_line_height(node.text))))
        element = _Element(tag, attrs)
        element.attrs.append(("styleClass", self.text_style(node, node, path)))
        return element

    @property
    def view_support(self) -> str:
        return self.use(f"{self.base_package}.ViewSupport")

    def text_flow(self, node: ir.Node, text: ir.Text, path: str) -> _Element:
        """Rich text (SPEC 5.2): one Text per run of its own style."""
        tag = self.use("javafx.scene.text.TextFlow")
        cls = self.style_class(node)
        box = self.box_props(node, path)
        if box:
            self.rules.append((f".{cls}", box))
        align = text.paragraphs[0].align if text.paragraphs else "left"
        attrs = [
            ("textAlignment", {"justify": "JUSTIFY"}.get(align, align.upper())),
            (f"{self.view_support}.lineHeight", fmt(_line_height(text))),
            ("styleClass", cls),
        ]
        if text.vertical_align != "top":
            self.note("zengin metinde dikey hizalama üstte kaldı", 0, path)
        if len({p.align for p in text.paragraphs}) > 1:
            self.note("zengin metinde paragraf başına hizalama ilk paragrafınki oldu", 0, path)
        runs = [
            (run, index == len(paragraph.runs) - 1 and p_index < len(text.paragraphs) - 1)
            for p_index, paragraph in enumerate(text.paragraphs)
            for index, run in enumerate(paragraph.runs)
        ]
        children = []
        text_tag = self.use("javafx.scene.text.Text")
        for index, (run, breaks) in enumerate(runs):
            key = f"{self.js.css_name}.text.{short_hash(node.id)}.{index}"
            value = _transform(run.text, run.text_transform) + ("\n" if breaks else "")
            run_cls = f"{cls}-{index}"
            self.rules.append((f".{run_cls}", self.run_props(run, path)))
            children.append(
                _Element(text_tag, [("text", self.message(key, value)), ("styleClass", run_cls)])
            )
        return _Element(tag, attrs, children)

    def run_props(self, run: ir.TextRun, path: str) -> list[tuple[str, str]]:
        props = [("-fx-font-size", f"{fmt(run.font_size)}px"), *self.font_face(run)]
        if run.color is not None:
            props.append(("-fx-fill", color_css(run.color)))
        if run.underline:
            props.append(("-fx-underline", "true"))
        if run.strikethrough:
            props.append(("-fx-strikethrough", "true"))
        if run.letter_spacing:
            self.note("harf aralığı çizilmedi", 0, path)
        return props

    def path_element(self, node: ir.Node, path: str) -> _Element:
        tag = self.use("javafx.scene.shape.SVGPath")
        element = _Element(tag, [("content", node.path or "")])
        if not node.path:
            self.note("boş path içeriği", 0, path)
        if node.fill_rule == "evenodd":
            element.attrs.append(("fillRule", "EVEN_ODD"))
        cls = self.style_class(node)
        props = self.shape_paint(node, path, closed="Z" in (node.path or "").upper())
        self.common_effects(node, props, path)
        self.rules.append((f".{cls}", props))
        element.attrs.append(("styleClass", cls))
        return element

    def shape_paint(self, node: ir.Node, path: str, closed: bool = True) -> list[tuple[str, str]]:
        """Fill and stroke of a JavaFX shape (SVGPath, Ellipse, a computed boolean)."""
        fills = [css for f in node.style.fills if (css := paint_css(f))]
        if any(f.image for f in node.style.fills):
            self.note("şekil içindeki görsel dolgu çizilmedi", 0, path)
        if len(fills) > 1:
            self.note("şeklin birden çok dolgusundan yalnızca üstteki çizildi", 0, path)
        props = [("-fx-fill", fills[-1] if fills else "transparent")]
        if node.style.strokes:
            if len(node.style.strokes) > 1:
                self.note("birden çok kenarlıktan yalnızca biri çizildi", 0, path)
            stroke = node.style.strokes[-1]
            paint = paint_css(stroke.fill)
            if paint:
                w = stroke.width
                props += [("-fx-stroke", paint), ("-fx-stroke-width", fmt(w))]
                if closed and stroke.alignment != "center":
                    kind = "inside" if stroke.alignment == "inner" else "outside"
                    props.append(("-fx-stroke-type", kind))
                if stroke.cap != "butt":
                    props.append(("-fx-stroke-line-cap", stroke.cap))
                if stroke.join != "miter":
                    props.append(("-fx-stroke-line-join", stroke.join))
                if stroke.style == "dashed":
                    props.append(("-fx-stroke-dash-array", f"{fmt(4 * w)} {fmt(4 * w)}"))
                elif stroke.style == "dotted":
                    props.append(("-fx-stroke-dash-array", f"{fmt(w)} {fmt(2 * w)}"))
        return props

    def render(self, element: _Element) -> str:
        lines: list[str] = []
        self._write(element, 1, lines)
        return "\n".join(lines)

    def outline(self, node: ir.Node, path: str) -> _Element | None:
        """The node's geometry as a JavaFX shape in its parent's coordinates (masks and
        boolean operands); None when it has no outline JavaFX can compute."""
        r = node.rect
        element: _Element | None = None
        if node.kind in (ir.NodeKind.PATH, ir.NodeKind.BOOL) and node.path:
            element = _Element(
                self.use("javafx.scene.shape.SVGPath"),
                [("content", node.path), ("layoutX", fmt(r.x)), ("layoutY", fmt(r.y))],
            )
            if node.fill_rule == "evenodd":
                element.attrs.append(("fillRule", "EVEN_ODD"))
        elif node.kind is ir.NodeKind.CIRCLE:
            element = _Element(
                self.use("javafx.scene.shape.Ellipse"),
                [
                    ("centerX", fmt(r.x + r.width / 2)),
                    ("centerY", fmt(r.y + r.height / 2)),
                    ("radiusX", fmt(r.width / 2)),
                    ("radiusY", fmt(r.height / 2)),
                ],
            )
        elif node.kind in (ir.NodeKind.RECT, ir.NodeKind.FRAME, ir.NodeKind.IMAGE):
            attrs = [
                ("x", fmt(r.x)),
                ("y", fmt(r.y)),
                ("width", fmt(r.width)),
                ("height", fmt(r.height)),
            ]
            radius = max(node.style.radii)
            if radius:
                if len(set(node.style.radii)) > 1:
                    self.note("köşe yarıçapları farklı; en büyüğü kullanıldı", 0, path)
                attrs += [("arcWidth", fmt(2 * radius)), ("arcHeight", fmt(2 * radius))]
            element = _Element(self.use("javafx.scene.shape.Rectangle"), attrs)
        else:
            self.note("bu şeklin dış hattı maske/boolean için hesaplanamadı", 0, path)
            return None
        if node.rotation:
            element.attrs.append(("rotate", fmt(node.rotation)))
        return element

    def bool_element(self, node: ir.Node, path: str) -> _Element:
        """A boolean shape without stored path data: computed at run time (Shape ops)."""
        operands = [
            o
            for child in node.children
            if not child.style.hidden
            and (o := self.outline(child, f"{path} / {child.name}")) is not None
        ]
        # operand geometry is already relative to the bool (IR convention)
        cls = self.style_class(node)
        self.rules.append((f".{cls} .p2fx-bool", self.shape_paint(node, path)))
        effects: list[tuple[str, str]] = []
        self.common_effects(node, effects, path)
        if effects:
            self.rules.append((f".{cls}", effects))
        element = _Element(
            self.use(f"{self.base_package}.BoolShape"),
            [("operation", node.bool_op or "union"), ("styleClass", cls)],
            operands,
        )
        element.children_tag = "operands"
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
        props = self.shape_paint(node, node.name)
        self.common_effects(node, props, node.name)
        self.rules.append((f".{cls}", props))
        element.attrs.append(("styleClass", cls))
        return element

    def control_element(self, node: ir.Node, control: JControl, path: str) -> _Element:
        package = "image" if control.control_class == "ImageView" else "control"
        tag = self.use(f"javafx.scene.{package}.{control.control_class}")
        attrs: list[tuple[str, str]] = []
        rows = control.role in (Role.LIST, Role.TABLE)
        # a list or table draws its rows itself: its texts are not the control's text
        text_node = None if rows else _text_of(node)
        text = _display_text(text_node.text) if text_node and text_node.text else ""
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
        graphic = (
            self.graphic(node, control, text_node, path)
            if control.control_class in TEXTUAL_CONTROLS
            else None
        )
        if graphic is not None:
            parts, display, gap = graphic
            element.attrs += [("contentDisplay", display), ("graphicTextGap", fmt(gap))]
            element.text_children.append("<graphic>\n" + "\n".join(parts) + "\n</graphic>")
        elif not rows and any(
            c is not text_node and c.kind is not ir.NodeKind.TEXT and not c.style.hidden
            for c in node.walk()[1:]
        ):
            self.note("kontrolün içindeki ikon ve süsler çizilmedi", 0, path)
        if control.control_class != "ImageView":
            element.attrs.append(("styleClass", self.control_style(node, control, text_node, path)))
        spec = self.collections.get(node.id)
        if control.role is Role.COMBO:
            # the value is drawn by the combo's button cell, which has a padding of its own
            font = self.font_props(text_node, path) if text_node is not None else []
            self.rules.append(
                (f"#{control.java_name} > .list-cell",
                 [("-fx-padding", "0"), ("-fx-background-color", "transparent"),
                  *[p for p in font if p[0] == "-fx-text-fill"]])
            )  # fmt: skip
        if spec is not None and spec.collection is not None:
            if control.role is Role.TABLE:
                self.table(element, node, control, spec.collection, path)
            elif control.role is Role.LIST:
                self.list_rows(node, control, spec.collection, path)
        return element

    # -- lists and tables (ADR-014) --------------------------------------------------------

    def table(
        self,
        element: _Element,
        node: ir.Node,
        control: JControl,
        collection: ir.Collection,
        path: str,
    ) -> None:
        name = control.java_name
        column_tag = self.use("javafx.scene.control.TableColumn")
        columns = collection.columns or (ir.Column("", "", node.id, node.rect.width),)
        lines = ["<columns>"]
        for column in columns:
            key = f"{self.js.css_name}.{name}.{cell_id(column)}.title"
            attrs = [
                ("fx:id", column_field(name, column)),
                ("text", self.message(key, column.title)),
                ("prefWidth", fmt(column.width or node.rect.width / len(columns))),
            ]
            lines.append(f"    <{column_tag}{''.join(f' {k}={quoteattr(v)}' for k, v in attrs)}/>")
        lines.append("</columns>")
        # the view spreads the columns over the table's width in the designed proportions
        # (CONSTRAINED_RESIZE_POLICY makes them equal on the first layout)
        element.text_children.append("\n".join(lines))
        nodes = {n.id: n for n in node.walk()}
        selector = f"#{name}"
        self.rules.append(
            (f"{selector} .column-header-background, {selector} .column-header, "
             f"{selector} .filler, {selector} .table-row-cell, {selector} .table-cell",
             [("-fx-background-color", "transparent"), ("-fx-border-color", "transparent"),
              ("-fx-background-insets", "0")])
        )  # fmt: skip
        header = nodes.get(collection.header_id or "")
        if header is not None:
            self.rules.append(
                (f"{selector} .column-header-background", _paint(self.box_props(header, path)))
            )
            self.rules.append(
                (
                    f"{selector} .column-header",
                    [("-fx-size", fmt(header.rect.height)), ("-fx-padding", "0")],
                )
            )
            title = nodes.get(columns[0].node_id)
            if title is not None and title.text is not None:
                inset = max(0.0, title.rect.x)
                self.rules.append(
                    (f"{selector} .column-header .label",
                     [*self.font_props(title, path),
                      ("-fx-padding", _cell_pad(title, header, inset, cell=False)),
                      ("-fx-max-width", "100000"),
                      ("-fx-alignment", _css_pos("center", title.text.paragraphs[0].align
                                                 if title.text.paragraphs else "left"))])
                )  # fmt: skip
        data = [nodes[i] for i in collection.row_ids if i in nodes]
        if data:
            first = data[0]
            row = _paint(self.box_props(first, path))
            self.rules.append(
                (f"{selector} .table-row-cell", [*row, ("-fx-cell-size", fmt(first.rect.height))])
            )
            if len(data) > 1:
                second = _paint(self.box_props(data[1], path))
                if second != row:
                    # alternating rows
                    self.rules.append(
                        (
                            f"{selector} .table-row-cell:odd",
                            second or [("-fx-background-color", "transparent")],
                        )
                    )
            cell = next((n for n in first.walk() if n.text is not None), None)
            if cell is not None:
                font = [p for p in self.font_props(cell, path) if p[0] != "-fx-text-alignment"]
                inset = max(0.0, cell.rect.x) if cell is not first else 0.0
                pad = ("-fx-padding", _cell_pad(cell, first, inset, cell=True))
                self.rules.append(
                    (f"{selector} .table-cell", [*font, pad, ("-fx-alignment", "CENTER_LEFT")])
                )
        self.rules.append(
            (
                f"{selector} .table-row-cell:filled:selected",
                [("-fx-background-color", SELECTED_ROW)],
            )
        )
        self.placeholder_rule(selector, data[0] if data else node, path)

    def list_rows(
        self, node: ir.Node, control: JControl, collection: ir.Collection, path: str
    ) -> None:
        name = control.java_name
        selector = f"#{name}"
        gap = node.layout.row_gap if isinstance(node.layout, ir.FlexLayout) else 0.0
        padding = (
            node.layout.padding if isinstance(node.layout, (ir.FlexLayout, ir.GridLayout)) else None
        )
        if padding is not None:
            self.rules.append(
                (
                    selector,
                    [
                        (
                            "-fx-padding",
                            _pad_css(
                                (padding.top, padding.right, padding.bottom, padding.left),
                                _border_inset(node.style),
                            ),
                        )
                    ],
                )
            )
        self.rules.append(
            (f"{selector} .list-cell",
             [("-fx-background-color", "transparent"), ("-fx-padding", f"0 0 {fmt(gap)} 0")])
        )  # fmt: skip
        self.rules.append(
            (f"{selector} .list-cell:filled:selected", [("-fx-background-color", SELECTED_ROW)])
        )
        template = next((n for n in node.children if n.id == collection.template_id), None)
        self.placeholder_rule(selector, template or node, path)
        if template is None:
            return
        self.cells[name] = self.cell_document(template, collection, f"{path}/{template.name}")

    def placeholder_rule(self, selector: str, row: ir.Node, path: str) -> None:
        """The text an empty list or table shows: like its rows' text, dimmed."""
        text = next((n for n in row.walk() if n.text is not None), None)
        font = self.font_props(text, path) if text is not None else []
        self.rules.append(
            (
                f"{selector} .p2fx-placeholder",
                [*[p for p in font if p[0] != "-fx-text-alignment"], ("-fx-opacity", "0.6")],
            )
        )

    def cell_document(self, template: ir.Node, collection: ir.Collection, path: str) -> str:
        """A list's row template: drawn like the screen, styled by the screen's CSS; the
        values the items fill have an fx:id."""
        saved, self.imports = self.imports, set()
        self.cell_ids = {c.node_id: cell_id(c) for c in collection.columns}
        root = self.element(template, None, "cell", path, (True, False))
        self.cell_ids = {}
        root.attrs.insert(0, ("xmlns:fx", "http://javafx.com/fxml/1"))
        root.attrs.insert(0, ("xmlns", "http://javafx.com/javafx/11"))
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', f"<!-- {GENERATED_NOTE} -->", ""]
        lines += [f"<?import {imp}?>" for imp in sorted(self.imports)]
        lines.append("")
        self._write(root, 0, lines)
        self.imports = saved
        return "\n".join(lines) + "\n"

    def graphic(
        self, node: ir.Node, control: JControl, text_node: ir.Node | None, path: str
    ) -> tuple[list[str], str, float] | None:
        """Icons beside the text of a flex button: the Labeled's graphic (SPEC 5.3).
        Returns the rendered parts, the contentDisplay and the gap; None when the
        control is not one row or column of [icons] text [icons]."""
        visible = [c for c in node.children if not c.style.hidden]
        holder = next((c for c in visible if text_node is not None and text_node in c.walk()), None)
        glyph = self.check_glyph(node, control, holder, path)
        if glyph is not None:
            return glyph
        icons = [c for c in visible if c is not holder]
        if not icons:
            return None
        layout = node.layout
        if holder is None:
            display, gap = "GRAPHIC_ONLY", 0.0
        elif isinstance(layout, ir.FlexLayout) and any(c.sizing.absolute for c in visible):
            # icons placed by hand in a flex box: the flow order says nothing, the boxes do
            sides = {_icon_side(icon.rect, holder.rect) for icon in icons}
            if len(sides) > 1:
                return None
            display = sides.pop()
            gap = _icon_gap(display, icons, holder.rect, layout)
        elif isinstance(layout, ir.FlexLayout) and not layout.wrap:
            index = visible.index(holder)
            before, after = visible[:index], visible[index + 1 :]
            if before and after:
                return None
            row = layout.direction == "row"
            display = ("LEFT" if row else "TOP") if before else ("RIGHT" if row else "BOTTOM")
            gap = layout.column_gap if row else layout.row_gap
        else:
            return None
        if len(icons) > 1:
            box = self.use(
                "javafx.scene.layout.HBox"
                if not isinstance(layout, ir.FlexLayout) or layout.direction == "row"
                else "javafx.scene.layout.VBox"
            )
            inner = [self.element(c, None, "graphic", f"{path} / {c.name}") for c in icons]
            wrapper = _Element(box, [("spacing", fmt(gap)), ("alignment", "CENTER")], inner)
            parts = [self.render(wrapper)]
        else:
            parts = [
                self.render(self.element(icons[0], None, "graphic", f"{path} / {icons[0].name}"))
            ]
        # the padding comes from the box around icons and text, not from the text alone
        content = [c.rect for c in visible]
        left = min(r.x for r in content)
        top = min(r.y for r in content)
        right = max(r.x + r.width for r in content)
        bottom = max(r.y + r.height for r in content)
        self.text_pads[node.id] = (
            top,
            node.rect.width - right,
            node.rect.height - bottom,
            left,
        )
        self.icons[node.id] = [n for icon in icons for n in icon.walk()]
        return parts, display, gap

    def check_glyph(
        self, node: ir.Node, control: JControl, holder: ir.Node | None, path: str
    ) -> tuple[list[str], str, float] | None:
        """The designed box and mark in place of JavaFX's own: both looks lie in one pane and
        `:selected` shows one of them."""
        look = node.check
        if look is None or control.control_class not in ("CheckBox", "RadioButton"):
            return None
        rects = [n.rect for n in (*look.off, *look.on)]
        left, top = min(r.x for r in rects), min(r.y for r in rects)
        right = max(r.x + r.width for r in rects)
        bottom = max(r.y + r.height for r in rects)
        display, gap = "GRAPHIC_ONLY", 0.0
        if holder is not None:
            text = holder.rect
            if right <= text.x + 0.5:
                display, gap = "LEFT", max(0.0, text.x - right)
            elif left >= text.x + text.width - 0.5:
                display, gap = "RIGHT", max(0.0, left - text.x - text.width)
            else:
                return None  # drawn around the text: not a box and its mark
        name = control.java_name
        layers = []
        for suffix, nodes in (("off", look.off), ("on", look.on)):
            layer = ir.Node(
                id=f"{node.id}#{suffix}",
                name=suffix,
                kind=ir.NodeKind.GROUP,
                rect=ir.Rect(0.0, 0.0, right - left, bottom - top),
                style=ir.Style(),
                children=tuple(
                    replace(n, rect=replace(n.rect, x=n.rect.x - left, y=n.rect.y - top))
                    for n in nodes
                ),
            )
            layers.append(layer)
            shown = suffix == "off"
            cls = self.style_class(layer)
            self.rules += [
                (f"#{name} .{cls}", [("-fx-opacity", "1" if shown else "0")]),
                (f"#{name}:selected .{cls}", [("-fx-opacity", "0" if shown else "1")]),
            ]
        holder_node = replace(layers[0], id=f"{node.id}#look", name="look", children=tuple(layers))
        # JavaFX's own box and mark take no room and paint nothing
        box, mark = ("box", "mark") if control.control_class == "CheckBox" else ("radio", "dot")
        nothing = [("-fx-background-color", "transparent"), ("-fx-padding", "0")]
        self.rules += [
            (f"#{name}", [("-fx-label-padding", "0")]),
            (f"#{name} > .{box}", nothing),
            (f"#{name} > .{box} > .{mark}", nothing),
        ]
        self.text_pads[node.id] = (
            min(top, holder.rect.y if holder else top),
            0.0,
            node.rect.height
            - max(bottom, holder.rect.y + holder.rect.height if holder else bottom),
            left if holder is None else min(left, holder.rect.x),
        )
        return [self.render(self.element(holder_node, None, "graphic", path))], display, gap

    # -- css -----------------------------------------------------------------------------

    def box_props(self, node: ir.Node, path: str) -> list[tuple[str, str]]:
        props: list[tuple[str, str]] = []
        style = node.style
        backgrounds = []
        images: list[tuple[ir.ImageAsset, ir.Fill]] = []
        for paint in style.fills:
            if paint.image is not None:
                asset = self.design.image(paint.image)
                if asset is None:
                    backgrounds.append(PLACEHOLDER)
                    self.note("görsel açılamadı; yerine gri yer tutucu kondu", 0, path)
                else:
                    images.append((asset, paint))
                continue
            css = paint_css(paint)
            if css:
                backgrounds.append(css)
        radii = " ".join(fmt(r) for r in style.radii)
        if backgrounds:
            props.append(("-fx-background-color", ", ".join(backgrounds)))
            if any(style.radii):
                props.append(("-fx-background-radius", radii))
        if images:
            asset, paint = images[-1]  # the top one
            if len(images) > 1:
                self.note("birden çok görsel dolgudan yalnızca üstteki çizildi", 0, path)
            if paint.opacity < 0.9999:
                self.note("görsel dolgunun saydamlığı çizilmedi", 0, path)
            if any(style.radii):
                self.note("köşe yuvarlaması görsel dolguyu kırpmıyor", 0, path)
            props += [
                ("-fx-background-image", f'url("../images/{asset.object_id}.{asset.extension}")'),
                ("-fx-background-size", "cover" if paint.image_keep_aspect else "100% 100%"),
                ("-fx-background-position", "center"),
                ("-fx-background-repeat", "no-repeat"),
            ]
        if style.strokes:
            if len(style.strokes) > 1:
                self.note("birden çok kenarlıktan yalnızca biri çizildi", 0, path)
            stroke = style.strokes[-1]
            color = paint_css(stroke.fill)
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
        if any(s.spread for s in style.shadows):
            self.note("gölge yayılımı (spread) yaklaşık", 0, path)
        if len(style.shadows) > 1 or style.blur:
            # CSS has no blur and only one shadow: an effect chain in the FXML instead
            self.effects[node.id] = self.effect_chain(style)
        elif style.shadows:
            shadow = style.shadows[0]
            kind = "innershadow" if shadow.inner else "dropshadow"
            props.append(
                (
                    "-fx-effect",
                    f"{kind}(gaussian, {color_css(shadow.color)}, {fmt(min(shadow.blur, 127))}, 0, "
                    f"{fmt(shadow.offset_x)}, {fmt(shadow.offset_y)})",
                )
            )
        if style.blend_mode in BLEND:
            props.append(("-fx-blend-mode", BLEND[style.blend_mode]))

    def effect_chain(self, style: ir.Style) -> str:
        """`<effect>` for several shadows and a layer blur: each shadow draws the node with
        its shadow, a Blend stacks them (first on top), the blur takes the whole result."""

        def shadow_xml(shadow: ir.Shadow, pad: str) -> str:
            tag = self.use(
                "javafx.scene.effect.InnerShadow"
                if shadow.inner
                else "javafx.scene.effect.DropShadow"
            )
            attrs = [
                ("blurType", "GAUSSIAN"),
                ("color", color_css(shadow.color)),
                ("radius", fmt(min(shadow.blur, 127))),
                ("offsetX", fmt(shadow.offset_x)),
                ("offsetY", fmt(shadow.offset_y)),
            ]
            return f"{pad}<{tag}" + "".join(f" {k}={quoteattr(v)}" for k, v in attrs) + "/>"

        def stack(shadows: tuple[ir.Shadow, ...], pad: str) -> str:
            if len(shadows) == 1:
                return shadow_xml(shadows[0], pad)
            blend = self.use("javafx.scene.effect.Blend")
            return "\n".join(
                [
                    f"{pad}<{blend}>",
                    f"{pad}    <topInput>",
                    shadow_xml(shadows[0], pad + "        "),
                    f"{pad}    </topInput>",
                    f"{pad}    <bottomInput>",
                    stack(shadows[1:], pad + "        "),
                    f"{pad}    </bottomInput>",
                    f"{pad}</{blend}>",
                ]
            )

        if not style.blur:
            return "\n".join(["<effect>", stack(style.shadows, "    "), "</effect>"])
        blur = self.use("javafx.scene.effect.GaussianBlur")
        # Penpot blurs with a deviation of half its value; JavaFX's radius is about 3 deviations
        radius = fmt(min(63.0, 1.5 * style.blur))
        if not style.shadows:
            return f'<effect>\n    <{blur} radius="{radius}"/>\n</effect>'
        return "\n".join(
            [
                "<effect>",
                f'    <{blur} radius="{radius}">',
                "        <input>",
                stack(style.shadows, "            "),
                "        </input>",
                f"    </{blur}>",
                "</effect>",
            ]
        )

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
            self.note("karışık stilli metin ilk stille çizildi", 0, path)
        props = [("-fx-font-size", f"{fmt(run.font_size)}px"), *self.font_face(run)]
        if run.color is not None:
            props.append(("-fx-text-fill", color_css(run.color)))
        if run.underline:
            props.append(("-fx-underline", "true"))
        if run.letter_spacing:
            self.note("harf aralığı çizilmedi", 0, path)
        align = text.paragraphs[0].align
        props.append(("-fx-text-alignment", {"justify": "justify"}.get(align, align)))
        return props

    def font_face(self, run: ir.TextRun) -> list[tuple[str, str]]:
        """SPEC 5.2: the family a bundled file declares; JavaFX matches only Regular / Bold
        within one family, so a Medium file is reached by its own family name."""
        use = self.design.font(run.font_family, run.font_weight, run.italic)
        if use is None or use.file_name is None:
            props = [
                ("-fx-font-family", f'"{run.font_family}"'),
                ("-fx-font-weight", str(run.font_weight)),
            ]
            return props + ([("-fx-font-style", "italic")] if run.italic else [])
        props = [
            ("-fx-font-family", f'"{use.css_family}"'),
            ("-fx-font-weight", "bold" if use.css_bold else "normal"),
        ]
        return props + ([("-fx-font-style", "italic")] if use.css_italic else [])

    def text_style(self, node: ir.Node, text_node: ir.Node, path: str) -> str:
        cls = self.style_class(node)
        runs = [r for p in text_node.text.paragraphs for r in p.runs] if text_node.text else []
        if runs and runs[0].strikethrough:
            # Labeled has no strikethrough; its inner Text node has
            self.rules.append((f".{cls} .text", [("-fx-strikethrough", "true")]))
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
        # a list or table draws its rows from the design: nothing behind them is designed too
        designed = (
            bool(node.style.fills or node.style.strokes)
            or control.control_class == "Label"
            or control.role in (Role.LIST, Role.TABLE)
        )
        if designed:
            if not any(k == "-fx-background-color" for k, _ in props):
                props.insert(0, ("-fx-background-color", "transparent"))
            props += [("-fx-background-insets", "0")]
        else:
            # SPEC 5.3: nothing designed -> keep the light Modena look, not an invisible control
            self.note("dolgusu ve kenarlığı olmayan kontrol varsayılan görünümle çizildi", 0, path)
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
                pad = self.text_pads.get(node.id) or (
                    r.y,
                    node.rect.width - r.x - r.width,
                    node.rect.height - r.y - r.height,
                    r.x,
                )
                if control.control_class in ("CheckBox", "RadioButton"):
                    # JavaFX draws the box left of the text: the padding starts where the
                    # design's box does, and the text may use the rest of the width
                    marks = [c.rect.x for c in node.children if text_node not in c.walk()]
                    pad = (pad[0], 0.0, pad[2], max(0.0, min(marks, default=0.0)))
                self.text_pads[node.id] = pad
                # a JavaFX border pushes the content in; a Penpot stroke does not
                props.append(("-fx-padding", _pad_css(pad, _border_inset(node.style))))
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
        self.state_rules(node, control, props, designed, path)
        return cls

    def state_rules(
        self,
        node: ir.Node,
        control: JControl,
        base: list[tuple[str, str]],
        designed: bool,
        path: str,
    ) -> None:
        """CSS for the control's states: its variant siblings, else a light default."""
        name, cls = control.java_name, control.control_class
        base_map = dict(base)
        opacity = node.style.opacity
        drawn: dict[str, list[tuple[str, str]]] = {}
        for state in node.states:
            twin = replace(node, id=f"{node.id}#{state.pseudo}", style=state.style, children=())
            props = self.box_props(twin, path)
            if twin.id in self.effects:
                del self.effects[twin.id]
                self.note("durum varyantının efekt zinciri çizilmedi", 0, path)
            have = dict(props)
            if "-fx-background-color" in base_map and "-fx-background-color" not in have:
                props.append(("-fx-background-color", "transparent"))
            if "-fx-border-color" in base_map and "-fx-border-color" not in have:
                props.append(("-fx-border-color", "transparent"))
            pad = self.text_pads.get(node.id)
            if pad is not None and _border_inset(state.style) != _border_inset(node.style):
                props.append(("-fx-padding", _pad_css(pad, _border_inset(state.style))))
            if state.text_color is not None and cls != "ImageView":
                props.append(("-fx-text-fill", color_css(state.text_color)))
            if state.pseudo == "disabled" or (
                "-fx-opacity" in base_map and "-fx-opacity" not in have
            ):
                # Modena fades disabled controls; the designed look replaces that
                props = [(k, v) for k, v in props if k != "-fx-opacity"]
                props.append(("-fx-opacity", fmt(state.style.opacity)))
            drawn[state.pseudo] = [kv for kv in props if base_map.get(kv[0]) != kv[1]] or [
                ("-fx-opacity", fmt(state.style.opacity))
            ]
        interactive = designed and cls not in ("Label", "ImageView", "ProgressBar")
        if interactive:
            for pseudo, factor in DEFAULT_OPACITY.items():
                if pseudo not in drawn and (pseudo == "disabled" or cls in PRESSABLE):
                    drawn[pseudo] = [("-fx-opacity", fmt(opacity * factor))]
            if control.role is Role.TOGGLE and "selected" not in drawn:
                drawn["selected"] = [("-fx-effect", SELECTED_EFFECT)]
            if control.role is Role.SWITCH and not {"on", "off"} & set(drawn):
                drawn["on"] = [("-fx-effect", SELECTED_EFFECT)]
                self.note(
                    "anahtarın açık/kapalı görünüşü tasarlanmamış; gölgeyle gösterildi", 0, path
                )
        if control.role is Role.STATUS and not set(drawn) - set(STATE_ORDER):
            self.note("durum değerlerinin görünüşü tasarlanmamış (varyant yok)", 0, path)
        order = {p: i for i, p in enumerate(STATE_ORDER)}
        text_color = dict(base).get("-fx-text-fill")
        recolor = {s.pseudo: color_css(s.text_color) for s in node.states if s.text_color}
        for pseudo in sorted(drawn, key=lambda p: (order.get(p, -1), p)):
            if pseudo != "focused":
                self.rules.append((f"#{name}:{pseudo}", drawn[pseudo]))
            # an icon drawn in the text colour changes with it
            new = recolor.get(pseudo)
            if new is None or new == text_color:
                continue
            for icon in self.icons.get(node.id, []):
                if icon.kind not in (ir.NodeKind.PATH, ir.NodeKind.BOOL, ir.NodeKind.CIRCLE):
                    continue
                props = []
                if icon.style.fills and first_color(icon.style.fills[-1]) == text_color:
                    props.append(("-fx-fill", new))
                if icon.style.strokes and first_color(icon.style.strokes[-1].fill) == text_color:
                    props.append(("-fx-stroke", new))
                if props:
                    selector = f".{self.style_class(icon)}"
                    if icon.kind is ir.NodeKind.BOOL and not icon.path:
                        selector += " .p2fx-bool"
                    self.rules.append((f"#{name}:{pseudo} {selector}", props))
        if interactive or "focused" in drawn:
            self.rules.append((f"#{name}:focused", self.focus_ring(base, drawn.get("focused", []))))

    @staticmethod
    def focus_ring(
        base: list[tuple[str, str]], focused: list[tuple[str, str]]
    ) -> list[tuple[str, str]]:
        """The designed focus look plus a ring outside it: keyboard focus always shows."""
        merged = {**dict(base), **dict(focused)}
        colors = [c for c in (merged.get("-fx-border-color"),) if c] + ["-p2fx-focus-color"]
        widths = [w for w in (merged.get("-fx-border-width"),) if w] + ["2"]
        insets = [i for i in (merged.get("-fx-border-insets"),) if i] + ["-3"]
        if len(colors) > len(widths):  # a designed colour without a width: JavaFX uses 1
            widths.insert(0, "1")
        if len(colors) > len(insets):
            insets.insert(0, "0")
        props = [(k, v) for k, v in focused if not k.startswith("-fx-border")]
        props += [
            ("-fx-border-color", ", ".join(colors)),
            ("-fx-border-width", ", ".join(widths)),
            ("-fx-border-insets", ", ".join(insets)),
        ]
        if "-fx-border-radius" in merged:
            radius = merged["-fx-border-radius"]
            props.append(("-fx-border-radius", f"{radius}, {radius}"))
        return props

    def css(self) -> str:
        lines = [
            f"/* {GENERATED_NOTE} */",
            f"/* Screen {self.js.name}: {self.js.screen.page} / {self.js.screen.board} */",
            "",
        ]
        for selector, props in self.rules:
            unknown = sorted({k for k, _ in props if not css_property_known(k)})
            if unknown:  # a generator bug: JavaFX would ignore them without a word
                raise ValueError(f"unknown JavaFX CSS properties in {selector}: {unknown}")
            lines.append(f"{selector} {{")
            lines.extend(f"    {k}: {v};" for k, v in props)
            lines.append("}")
            lines.append("")
        return "\n".join(lines)


def _border_inset(style: ir.Style) -> float:
    """How far a JavaFX border pushes the content in; Penpot strokes never move children."""
    if not style.strokes:
        return 0.0
    stroke = style.strokes[-1]
    if first_color(stroke.fill) is None:
        return 0.0
    return {"inner": stroke.width, "center": stroke.width / 2}.get(stroke.alignment, 0.0)


def _pad_css(pad: tuple[float, float, float, float], inset: float) -> str:
    return " ".join(fmt(max(0.0, v - inset)) for v in pad)


def _shrink(padding: ir.Padding, by: float) -> ir.Padding:
    if not by:
        return padding
    return ir.Padding(
        max(0.0, padding.top - by),
        max(0.0, padding.right - by),
        max(0.0, padding.bottom - by),
        max(0.0, padding.left - by),
    )


def _fractional(node: ir.Node) -> bool:
    return any(
        abs(v - round(v)) > 0.01
        for c in node.children
        if not c.sizing.absolute
        for v in (c.rect.width, c.rect.height)
    )


def _single_line(node: ir.Node) -> bool:
    """A wrapping flex whose items need a FlowPane: they use a fill item or a distribution,
    which FlowPane cannot do, and they fit on one line at the designed size."""
    layout = node.layout
    assert isinstance(layout, ir.FlexLayout)
    column = layout.direction == "column"
    items = [c for c in node.children if not c.sizing.absolute and not c.style.hidden]
    if not items:
        return False
    fills = any((c.sizing.vertical if column else c.sizing.horizontal) == "fill" for c in items)
    if not fills and layout.justify_content not in DISTRIBUTED:
        return False
    pad = layout.padding
    if column:
        room = node.rect.height - pad.top - pad.bottom
        used = sum(c.rect.height for c in items) + layout.row_gap * (len(items) - 1)
    else:
        room = node.rect.width - pad.left - pad.right
        used = sum(c.rect.width for c in items) + layout.column_gap * (len(items) - 1)
    return used <= room + 0.5


def _overflows(node: ir.Node) -> bool:
    """A child reaches outside the board, so clipping changes what is seen."""
    w, h = node.rect.width, node.rect.height
    return any(
        c.rect.x < -0.5
        or c.rect.y < -0.5
        or c.rect.x + c.rect.width > w + 0.5
        or c.rect.y + c.rect.height > h + 0.5
        for c in node.children
        if not c.style.hidden
    )


def _run_style(run: ir.TextRun) -> tuple[object, ...]:
    return (
        run.font_family,
        run.font_size,
        run.font_weight,
        run.italic,
        run.color,
        run.underline,
        run.strikethrough,
    )


def _mixed(text: ir.Text) -> bool:
    return len({_run_style(r) for p in text.paragraphs for r in p.runs}) > 1


def _line_height(text: ir.Text) -> float:
    """Penpot's line height multiplier; 1.2 when the design leaves it unset."""
    heights = [r.line_height for p in text.paragraphs for r in p.runs if r.line_height]
    return heights[0] if heights else 1.2


def _transform(text: str, mode: str) -> str:
    """CSS text-transform as the browser draws it for Penpot (lang en: i -> I)."""
    if mode == "uppercase":
        return text.upper()
    if mode == "lowercase":
        return text.lower()
    if mode == "capitalize":
        return " ".join(w[:1].upper() + w[1:] for w in text.split(" "))
    return text


def _display_text(text: ir.Text) -> str:
    return "\n".join(
        "".join(_transform(r.text, r.text_transform) for r in p.runs) for p in text.paragraphs
    )


def _paint(props: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The background and border of box props: what a row or header shows."""
    return [(k, v) for k, v in props if k.startswith(("-fx-background", "-fx-border"))]


def _text_of(node: ir.Node) -> ir.Node | None:
    """A control's own text: the first text inside it, not one of a control nested in it."""
    if node.text is not None:
        return node
    stack = list(reversed(node.children))
    while stack:
        current = stack.pop()
        if current.role is not None:
            continue
        if current.text is not None:
            return current
        stack.extend(reversed(current.children))
    return None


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


def render_screen(
    js: JScreen, controller: str, design: ir.Design, parts: dict[str, str] | None = None
) -> ScreenOutput:
    """`parts`: include part name -> the part's FXML as a class path resource."""
    writer = _ScreenWriter(js, controller, design, parts)
    fxml = writer.document()
    return ScreenOutput(
        fxml, writer.css(), sorted(writer.messages.items()), writer.notes, writer.cells
    )


def group_notes(notes: list[Note]) -> dict[tuple[str, int], list[str]]:
    grouped: dict[tuple[str, int], list[str]] = defaultdict(list)
    for note in notes:
        if note.path not in grouped[(note.category, note.stage)]:
            grouped[(note.category, note.stage)].append(note.path)
    return dict(sorted(grouped.items(), key=lambda kv: (kv[0][1], kv[0][0])))


def _cell_pad(text: ir.Node, row: ir.Node, left: float, *, cell: bool) -> str:
    """Padding that puts centred text at the designed height in its table row. `cell`: a
    TableCell, whose skin takes the bottom padding off its height a second time."""
    top = bottom = 0.0
    if text in row.children:
        shift = 2 * text.rect.y + text.rect.height - row.rect.height
        if shift > 1:
            top = min(shift, row.rect.height - text.rect.height)
        elif shift < -1:
            bottom = min(-shift, row.rect.height - text.rect.height) / (2 if cell else 1)
    return f"{fmt(max(0.0, top))} 0 {fmt(max(0.0, bottom))} {fmt(left)}"


def _icon_side(icon: ir.Rect, text: ir.Rect) -> str:
    """contentDisplay of an icon from where it is drawn: above, below, or beside the text."""
    if icon.y + icon.height <= text.y + 0.5:
        return "TOP"
    if icon.y >= text.y + text.height - 0.5:
        return "BOTTOM"
    return "LEFT" if icon.x + icon.width / 2 < text.x + text.width / 2 else "RIGHT"


def _icon_gap(display: str, icons: list[ir.Node], text: ir.Rect, layout: ir.FlexLayout) -> float:
    """The space between icons and text; a text box wider than its words gives none, so the
    box's gap (or 8) stands in."""
    if display == "TOP":
        space = text.y - max(i.rect.y + i.rect.height for i in icons)
    elif display == "BOTTOM":
        space = min(i.rect.y for i in icons) - (text.y + text.height)
    elif display == "LEFT":
        space = text.x - max(i.rect.x + i.rect.width for i in icons)
    else:
        space = min(i.rect.x for i in icons) - (text.x + text.width)
    if space > 0:
        return space
    gap = layout.column_gap if display in ("LEFT", "RIGHT") else layout.row_gap
    return gap if gap > 0 else 8.0
