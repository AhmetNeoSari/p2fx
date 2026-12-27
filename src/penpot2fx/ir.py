"""Target independent intermediate representation (SPEC 8: `IR`).

Generators read only this; they never see raw Penpot data. All collections are tuples
in a defined order, so equal designs give equal IR and byte-identical output.

Conventions:
- Geometry is relative to the parent node, in design pixels.
- `Node.children` is in *layout order* for flex and grid containers (Penpot's reversed
  `shapes` order already undone, SPEC 2.3) and in *paint order* (back to front)
  otherwise.
- Colors are `#rrggbb` lower case plus a separate alpha in [0, 1].
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

from penpot2fx.javatypes import JavaType
from penpot2fx.naming import Role

# --- style -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Color:
    hex: str
    alpha: float = 1.0


@dataclass(frozen=True, slots=True)
class GradientStop:
    offset: float
    color: Color


@dataclass(frozen=True, slots=True)
class Gradient:
    kind: str  # linear | radial
    start: tuple[float, float]  # fractions of the box
    end: tuple[float, float]
    width: float
    stops: tuple[GradientStop, ...]


@dataclass(frozen=True, slots=True)
class Fill:
    color: Color | None = None
    gradient: Gradient | None = None
    image: str | None = None  # storage object id
    image_keep_aspect: bool = True
    opacity: float = 1.0


@dataclass(frozen=True, slots=True)
class Stroke:
    fill: Fill
    width: float
    alignment: str = "center"  # inner | center | outer
    style: str = "solid"  # solid | dashed | dotted | mixed
    cap: str = "butt"  # butt | round | square (line ends of open paths)
    join: str = "miter"  # miter | round | bevel


@dataclass(frozen=True, slots=True)
class Shadow:
    inner: bool
    offset_x: float
    offset_y: float
    blur: float
    spread: float
    color: Color


@dataclass(frozen=True, slots=True)
class Style:
    fills: tuple[Fill, ...] = ()
    strokes: tuple[Stroke, ...] = ()
    radii: tuple[float, float, float, float] = (0, 0, 0, 0)  # tl, tr, br, bl
    opacity: float = 1.0
    blend_mode: str = "normal"
    shadows: tuple[Shadow, ...] = ()
    blur: float = 0.0
    hidden: bool = False
    clip_content: bool = False


@dataclass(frozen=True, slots=True)
class TextRun:
    text: str
    font_family: str
    font_size: float
    font_weight: int
    italic: bool = False
    color: Color | None = None
    letter_spacing: float = 0.0
    line_height: float | None = None  # multiplier
    underline: bool = False
    strikethrough: bool = False
    text_transform: str = "none"


@dataclass(frozen=True, slots=True)
class Paragraph:
    runs: tuple[TextRun, ...]
    align: str = "left"  # left | center | right | justify


@dataclass(frozen=True, slots=True)
class Text:
    paragraphs: tuple[Paragraph, ...]
    vertical_align: str = "top"
    grow: str | None = None  # fixed | auto-width | auto-height | None

    @property
    def plain(self) -> str:
        return "\n".join("".join(r.text for r in p.runs) for p in self.paragraphs)


# --- layout ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Padding:
    top: float = 0
    right: float = 0
    bottom: float = 0
    left: float = 0


@dataclass(frozen=True, slots=True)
class FlexLayout:
    direction: str  # row | column (reverse already applied to child order)
    wrap: bool
    row_gap: float
    column_gap: float
    padding: Padding
    align_items: str  # start | center | end | stretch
    justify_content: (
        str  # start | center | end | space-between | space-around | space-evenly | stretch
    )
    align_content: str = "stretch"


@dataclass(frozen=True, slots=True)
class GridTrack:
    kind: str  # fixed | flex | auto | percent
    value: float


@dataclass(frozen=True, slots=True)
class GridCell:
    node_ids: tuple[str, ...]
    row: int
    column: int
    row_span: int = 1
    column_span: int = 1
    align_self: str = "auto"  # auto | start | center | end | stretch (vertical)
    justify_self: str = "auto"  # same values (horizontal)


@dataclass(frozen=True, slots=True)
class GridLayout:
    rows: tuple[GridTrack, ...]
    columns: tuple[GridTrack, ...]
    cells: tuple[GridCell, ...]
    row_gap: float
    column_gap: float
    padding: Padding
    align_items: str = "start"  # vertical alignment in a cell
    justify_items: str = "start"  # horizontal alignment in a cell


@dataclass(frozen=True, slots=True)
class ChildSizing:
    horizontal: str = "fix"  # fix | fill | auto
    vertical: str = "fix"
    min_width: float | None = None
    max_width: float | None = None
    min_height: float | None = None
    max_height: float | None = None
    align_self: str | None = None
    absolute: bool = False
    z_index: int = 0  # of a flex or grid child: a higher one is painted later
    margin: Padding = field(default_factory=Padding)


@dataclass(frozen=True, slots=True)
class Constraints:
    horizontal: str | None = None  # left | right | leftright | center | scale
    vertical: str | None = None  # top | bottom | topbottom | center | scale


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float


# --- nodes, fields, actions ------------------------------------------------------------


class NodeKind(StrEnum):
    FRAME = "frame"
    GROUP = "group"
    RECT = "rect"
    CIRCLE = "circle"
    PATH = "path"
    TEXT = "text"
    IMAGE = "image"
    BOOL = "bool"
    SVG_RAW = "svg-raw"


@dataclass(frozen=True, slots=True)
class StateStyle:
    """How a control looks in one state, from its variant sibling (SPEC 5.3)."""

    pseudo: str  # hover | pressed | disabled | focused | selected | on | off | <status value>
    style: Style
    text_color: Color | None = None


@dataclass(frozen=True, slots=True)
class CheckLook:
    """The box and mark a check box or radio button is drawn with, in both states: shapes
    without children, in paint order, placed relative to the control."""

    off: tuple[Node, ...]
    on: tuple[Node, ...]


@dataclass(frozen=True, slots=True)
class Node:
    id: str  # Penpot shape id
    name: str
    kind: NodeKind
    rect: Rect
    style: Style
    role: Role | None = None
    ident: str | None = None  # id as written in the design
    java_name: str | None = None  # fx:id / member name
    flags: tuple[tuple[str, str], ...] = ()
    layout: FlexLayout | GridLayout | None = None
    sizing: ChildSizing = field(default_factory=ChildSizing)
    constraints: Constraints = field(default_factory=Constraints)
    text: Text | None = None
    path: str | None = None  # SVG path data for path / bool
    bool_op: str | None = None  # union | difference | intersection | exclude (bool shapes)
    mask: bool = False  # a masked group: the first child (painted first) is the mask
    fill_rule: str = "nonzero"  # nonzero | evenodd (paths)
    rotation: float = 0.0
    component: str | None = None  # component name of an instance
    variant: tuple[tuple[str, str], ...] = ()
    states: tuple[StateStyle, ...] = ()  # controls only, sorted by pseudo-class
    check: CheckLook | None = None  # check box and radio button only
    include: str | None = None  # an include occurrence: the part's name; no children here
    # children are in flow order, the reverse of Penpot's paint order (flex row/column, grid):
    # overlapping children must be stacked back (fxml: viewOrder)
    paint_reversed: bool = False
    children: tuple[Node, ...] = ()

    def walk(self) -> tuple[Node, ...]:
        out: list[Node] = []
        stack: list[Node] = [self]
        while stack:
            node = stack.pop()
            out.append(node)
            stack.extend(reversed(node.children))
        return tuple(out)


class FieldKind(StrEnum):
    STRING = "string"
    BOOLEAN = "boolean"
    DOUBLE = "double"
    INTEGER = "integer"  # a label with an integer {format=%d}
    DATE = "date"
    URI = "uri"
    SELECTION = "selection"  # radio group
    COLLECTION = "collection"  # combo / list / table
    STATE = "state"  # pushed by the backend (ADR-005)


@dataclass(frozen=True, slots=True)
class Column:
    """A table column, or a value a list's row template shows."""

    field: str  # Java name of the item's field
    title: str  # header text; "" in a list template
    node_id: str  # the header text (table) or the template text (list)
    width: float = 0.0  # designed column width (table)


@dataclass(frozen=True, slots=True)
class Collection:
    """What the design says about a combo, list or table (Stage 9)."""

    columns: tuple[Column, ...] = ()  # empty: items are plain strings
    template_id: str | None = None  # list: the designed row, drawn for every item
    header_id: str | None = None  # table: the header row
    row_ids: tuple[str, ...] = ()  # table: designed data rows (style of the rows)
    samples: tuple[tuple[str, ...], ...] = ()  # design texts per row, in column order
    fixed: bool = False  # combo {options=A|B}: the samples are the items, no backend
    selected: str | None = None  # combo: the designed value, when it is one of the items
    source: str | None = None  # load response field that fills it
    live: bool = False  # the backend also pushes changes (collections.<id>.update: live)
    max_rate: int = 30


@dataclass(frozen=True, slots=True)
class FieldSpec:
    java_name: str
    kind: FieldKind
    role: Role | None
    node_ids: tuple[str, ...]
    default: str = ""
    type: JavaType | None = None
    update: str | None = None  # event | stream (state)
    max_rate: int | None = None
    options: tuple[str, ...] = ()  # radio values
    collection: Collection | None = None  # combo / list / table


class ActionKind(StrEnum):
    NAVIGATION = "navigation"
    BACKEND = "backend"
    LOCAL = "local"
    COMMAND = "command"  # ADR-005: fire and forget, state comes back through the feed


class NavigationKind(StrEnum):
    GO_TO = "goTo"
    BACK = "back"
    OPEN_DIALOG = "openDialog"
    TOGGLE_DIALOG = "toggleDialog"
    CLOSE_DIALOG = "closeDialog"
    OPEN_URL = "openUrl"


OVERLAY_POSITIONS: Final = (
    "center",
    "top-left",
    "top-center",
    "top-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
    "manual",
)


@dataclass(frozen=True, slots=True)
class OverlayPlacement:
    """Where an overlay opens (Penpot's overlay settings of the link, SPEC 5.4)."""

    position: str  # one of OVERLAY_POSITIONS
    anchor: str | None = None  # node the position is relative to; None: the window
    x: float = 0.0  # manual: offset from the anchor's top left corner
    y: float = 0.0
    dimmed: bool = False  # Penpot "background overlay"
    close_outside: bool = False  # Penpot "close when clicking outside"


@dataclass(frozen=True, slots=True)
class Navigation:
    kind: NavigationKind
    target: str | None = None  # screen name
    url: str | None = None
    overlay: OverlayPlacement | None = None  # OPEN_DIALOG / TOGGLE_DIALOG


@dataclass(frozen=True, slots=True)
class DataField:
    name: str
    type: JavaType
    sensitive: bool = False  # passwords: never logged, never in toString()


@dataclass(frozen=True, slots=True)
class ActionSpec:
    java_name: str
    kind: ActionKind
    node_ids: tuple[str, ...]
    request: tuple[DataField, ...] = ()
    response: tuple[DataField, ...] = ()
    navigation: Navigation | None = None
    on_success: str | None = None  # screen name


@dataclass(frozen=True, slots=True)
class Screen:
    name: str  # PascalCase class prefix
    constant: str  # enum constant
    penpot_id: str  # unique only together with page_id
    page: str
    board: str
    dialog: bool
    page_id: str
    root: Node
    fields: tuple[FieldSpec, ...]
    actions: tuple[ActionSpec, ...]
    load: tuple[DataField, ...] = ()
    background: Color | None = None
    part: bool = False  # an include part (SPEC 3.1): shown inside screens, not navigable
    window: str | None = None  # a dialog's own window: "modal" | "modeless"; None: overlay


@dataclass(frozen=True, slots=True)
class TypeSpec:
    name: str
    fields: tuple[DataField, ...]


@dataclass(frozen=True, slots=True)
class ProjectSpec:
    group_id: str
    artifact_id: str
    package: str
    name: str
    javafx_version: str
    javafx_sdk: str | None
    start_screen: str


@dataclass(frozen=True, slots=True)
class FontUse:
    """A font as the design asks for it and how CSS reaches it (SPEC 5.2)."""

    family: str
    weight: int
    italic: bool
    css_family: str  # the family the file declares; the design's family without a file
    css_bold: bool
    css_italic: bool
    file_name: str | None = None  # None: no file, the system font is used


@dataclass(frozen=True, slots=True)
class FontFile:
    file_name: str
    data: bytes


@dataclass(frozen=True, slots=True)
class ImageAsset:
    """An image of the design, bundled with the generated project."""

    object_id: str
    extension: str  # png | jpg | gif | bmp
    data: bytes


@dataclass(frozen=True, slots=True)
class Design:
    project: ProjectSpec
    screens: tuple[Screen, ...]
    types: tuple[TypeSpec, ...]
    colors: tuple[tuple[str, Color], ...]  # library + token colors: css name -> color
    fonts: tuple[FontUse, ...] = ()  # sorted by (family, weight, italic)
    font_files: tuple[FontFile, ...] = ()  # files to bundle and load, sorted by name
    images: tuple[ImageAsset, ...] = ()  # sorted by object id

    def image(self, object_id: str) -> ImageAsset | None:
        return next((i for i in self.images if i.object_id == object_id), None)

    def font(self, family: str, weight: int, italic: bool) -> FontUse | None:
        return next(
            (f for f in self.fonts if (f.family, f.weight, f.italic) == (family, weight, italic)),
            None,
        )

    def screen(self, name: str) -> Screen | None:
        return next((s for s in self.screens if s.name == name), None)
