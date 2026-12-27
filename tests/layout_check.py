"""Compares JavaFX layout (LayoutDump output) with the positions in the design (Stage 5).

Each Penpot shape becomes one JavaFX node carrying the style class `s-<hash of shape id>`, so
a dump line can be matched to its IR node and to the rectangle the designer drew.
"""

from __future__ import annotations

from dataclasses import dataclass

from penpot2fx import ir
from penpot2fx.generators.fxml import short_hash
from penpot2fx.model import Package
from penpot2fx.reader import read_objects


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class Placed:
    node: ir.Node
    path: str
    box: Box  # absolute position in the screen, as designed
    parent: str | None = None  # style class of the parent node


def design_boxes(screen: ir.Screen) -> dict[str, Placed]:
    """Style class -> designed absolute box of every node of a screen."""
    out: dict[str, Placed] = {}

    def visit(node: ir.Node, ox: float, oy: float, path: str, parent: str | None) -> None:
        x, y = ox + node.rect.x, oy + node.rect.y
        key = f"s-{short_hash(node.id)}"
        out[key] = Placed(node, path, Box(x, y, node.rect.width, node.rect.height), parent)
        for child in node.children:
            visit(child, x, y, f"{path} / {child.name}", key)

    visit(screen.root, -screen.root.rect.x, -screen.root.rect.y, screen.name, None)
    return out


def parse_dump(text: str) -> dict[tuple[float, float], dict[str, Box]]:
    """Window size -> style class (or fx:id) -> laid out box."""
    sizes: dict[tuple[float, float], dict[str, Box]] = {}
    current: dict[str, Box] = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "size":
            current = {}
            sizes[float(parts[1]), float(parts[2])] = current
        elif parts[0] == "node" and len(parts) >= 6:
            current.setdefault(parts[1], Box(*(float(v) for v in parts[2:6])))
    return sizes


@dataclass(frozen=True)
class Mismatch:
    key: str
    path: str
    kind: str
    expected: Box
    actual: Box

    def render(self) -> str:
        e, a = self.expected, self.actual
        return (
            f"{self.path} ({self.kind}): beklenen {e.x:.0f},{e.y:.0f} {e.w:.0f}x{e.h:.0f}, "
            f"olan {a.x:.0f},{a.y:.0f} {a.w:.0f}x{a.h:.0f}"
        )


def compare(
    expected: dict[str, Placed], actual: dict[str, Box], tolerance: float = 1.0
) -> tuple[int, list[Mismatch], list[str]]:
    """Returns (checked count, mismatches, keys missing from the dump)."""
    checked = 0
    mismatches: list[Mismatch] = []
    missing: list[str] = []
    for key, placed in expected.items():
        if placed.node.style.hidden or not comparable(expected, placed):
            continue
        box = actual.get(key)
        if box is None:
            missing.append(placed.path)
            continue
        checked += 1
        e = placed.box
        allowed = tolerance + _stroke_spill(placed.node)
        if any(
            abs(a - b) > allowed
            for a, b in ((box.x, e.x), (box.y, e.y), (box.w, e.w), (box.h, e.h))
        ):
            mismatches.append(Mismatch(key, placed.path, placed.node.kind.value, e, box))
    return checked, mismatches, missing


SHAPES = (ir.NodeKind.PATH, ir.NodeKind.BOOL, ir.NodeKind.CIRCLE)


def _stroke_spill(node: ir.Node) -> float:
    """A JavaFX shape's bounds include the outer part of its stroke; Penpot's box does not."""
    if node.kind not in SHAPES or not node.style.strokes:
        return 0.0
    return 2 * max(s.width for s in node.style.strokes)  # both sides, plus joins and caps


def root_causes(expected: dict[str, Placed], mismatches: list[Mismatch]) -> list[Mismatch]:
    """Mismatches whose parent is laid out as designed: the first wrong node on each branch."""
    wrong = {m.key for m in mismatches}
    return [m for m in mismatches if expected[m.key].parent not in wrong]


def comparable(expected: dict[str, Placed], placed: Placed) -> bool:
    """Rotated nodes (and what is inside them) have no axis-aligned designed box to compare;
    a path without content has no size."""
    node = placed.node
    if node.kind is ir.NodeKind.PATH and not node.path:
        return False
    if node.kind is ir.NodeKind.BOOL and not node.path and not node.children:
        return False
    current: Placed | None = placed
    while current is not None:
        if current.node.rotation:
            return False
        current = expected.get(current.parent) if current.parent else None
    return True


def board_thumbnail(package: Package, screen: ir.Screen) -> bytes | None:
    """The picture Penpot keeps of a board (a full-size PNG made by the editor)."""
    for penpot_file in package.files:
        for record in penpot_file.thumbnails.values():
            if (
                isinstance(record, dict)
                and record.get("frameId") == screen.root.id
                and record.get("pageId") == screen.page_id
            ):
                media = str(record.get("mediaId"))
                return read_objects(package, [media]).get(media)
    return None
