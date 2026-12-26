"""Restore the fields that compact layouts (manifest version 2 and 3) leave out (SPEC 2.2).

Mirrors `app.common.files.shape-compact/expand-shape` and `expand-page` in Penpot
(develop, Dec 2026). Applied to every layout, so the rest of the tool never sees the
difference: a version 1 shape that already carries a field keeps it, a missing one gets
the same value a compact reader would restore.

The result is the *canonical form* of a shape:
- `None` values are dropped (absent and null mean the same thing),
- defaults and empty collections are present,
- `growType` is never invented: its absence differs from `fixed`.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Final

from penpot2fx.constants import ROOT_ID

IDENTITY_MATRIX: Final[dict[str, float]] = {
    "a": 1.0,
    "b": 0.0,
    "c": 0.0,
    "d": 1.0,
    "e": 0.0,
    "f": 0.0,
}

# `default-attrs` in shape-compact, with JSON (camelCase) keys.
DEFAULT_ATTRS: Final[dict[str, Any]] = {
    "rotation": 0,
    "shapes": [],
    "proportionLock": False,
    "hideFillOnExport": False,
    "hideInViewer": False,
    "showContent": False,
    "blocked": False,
    "collapsed": False,
    "locked": False,
    "hidden": False,
    "maskedGroup": False,
    "fixedScroll": False,
    "opacity": 1,
    "blendMode": "normal",
    "layoutItemAbsolute": False,
    "layoutItemZIndex": 0,
    "layoutItemMargin": {"m1": 0, "m2": 0, "m3": 0, "m4": 0},
    "r1": 0,
    "r2": 0,
    "r3": 0,
    "r4": 0,
}

RADII_KEYS: Final = frozenset({"r1", "r2", "r3", "r4"})
RADII_TYPES: Final = frozenset({"rect", "image", "frame"})
CONTAINER_TYPES: Final = frozenset({"frame", "group", "bool"})
PATH_TYPES: Final = frozenset({"path", "bool"})

# `type-scoped-defaults`: keys only some types carry.
TYPE_SCOPED: Final[dict[str, frozenset[str]]] = {
    "hideFillOnExport": frozenset({"frame"}),
    "showContent": frozenset({"frame"}),
    "hideInViewer": frozenset({"frame"}),
    "maskedGroup": frozenset({"group"}),
    "shapes": CONTAINER_TYPES,
}

# Empty collections the compact writer drops (`empty-collections`). The reader restores
# the list ones on every type (SPEC 2.2); `shapes` only on containers.
EMPTY_LIST_KEYS: Final = (
    "fills",
    "strokes",
    "shadow",
    "exports",
    "interactions",
    "grids",
    "touched",
)
EMPTY_MAP_KEYS: Final = ("appliedTokens",)
DROPPED_WHEN_EMPTY: Final = ("componentPropertyReferences",)

_NOT_APPLICABLE: Final = object()
_NUMBER_RE: Final = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def default_of(shape_type: str, key: str) -> Any:
    """Default value of `key` for `shape_type`, or `_NOT_APPLICABLE`."""
    if key not in DEFAULT_ATTRS:
        return _NOT_APPLICABLE
    if key in RADII_KEYS and shape_type not in RADII_TYPES:
        return _NOT_APPLICABLE
    scoped = TYPE_SCOPED.get(key)
    if scoped is not None and shape_type not in scoped:
        return _NOT_APPLICABLE
    return DEFAULT_ATTRS[key]


def default_constraints(shape: dict[str, Any]) -> tuple[str | None, str | None]:
    """`default-constraints-h/v`: none under the root, left/top under a frame, else scale."""
    parent = shape.get("parentId")
    if parent == ROOT_ID or parent is None:
        return None, None
    if parent == shape.get("frameId"):
        return "left", "top"
    return "scale", "scale"


def make_rect(x: float, y: float, width: float, height: float) -> dict[str, float]:
    """`grc/make-rect`: width and height are at least 0.01."""
    w = max(width, 0.01)
    h = max(height, 0.01)
    return {"x": x, "y": y, "width": w, "height": h, "x1": x, "y1": y, "x2": x + w, "y2": y + h}


def rect_points(rect: dict[str, float]) -> list[dict[str, float]]:
    """`grc/rect->points`: top-left, top-right, bottom-right, bottom-left."""
    x, y = rect["x"], rect["y"]
    w = max(rect["width"], 0.01)
    h = max(rect["height"], 0.01)
    return [
        {"x": x, "y": y},
        {"x": x + w, "y": y},
        {"x": x + w, "y": y + h},
        {"x": x, "y": y + h},
    ]


def is_identity(matrix: Any) -> bool:
    if matrix is None:
        return True
    if not isinstance(matrix, dict):
        return False
    return all(matrix.get(k, v) == v for k, v in IDENTITY_MATRIX.items())


def transform_points(
    points: list[dict[str, float]], center: tuple[float, float], matrix: dict[str, float]
) -> list[dict[str, float]]:
    """`gsh/transform-points` around `center`."""
    cx, cy = center
    a, b, c, d = matrix["a"], matrix["b"], matrix["c"], matrix["d"]
    e, f = matrix["e"], matrix["f"]
    out = []
    for p in points:
        x, y = p["x"] - cx, p["y"] - cy
        out.append({"x": a * x + c * y + e + cx, "y": b * x + d * y + f + cy})
    return out


def content_bounds(content: Any) -> dict[str, float] | None:
    """Rough bounding box of path content (command list or SVG path string)."""
    xs: list[float] = []
    ys: list[float] = []
    if isinstance(content, list):
        for segment in content:
            params = segment.get("params") if isinstance(segment, dict) else None
            if not isinstance(params, dict):
                continue
            for kx, ky in (("x", "y"), ("c1x", "c1y"), ("c2x", "c2y")):
                if isinstance(params.get(kx), int | float) and isinstance(
                    params.get(ky), int | float
                ):
                    xs.append(float(params[kx]))
                    ys.append(float(params[ky]))
    elif isinstance(content, str):
        numbers = [float(n) for n in _NUMBER_RE.findall(content)]
        xs = numbers[0::2]
        ys = numbers[1::2]
    if not xs or not ys:
        return None
    return make_rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def _num(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def expand_shape(raw: dict[str, Any], key: str, page_id: str) -> dict[str, Any]:
    """Return the canonical form of one page object. `key` is its id in the page map."""
    shape = {k: copy.deepcopy(v) for k, v in raw.items() if v is not None}
    shape.setdefault("id", key)
    shape.setdefault("pageId", page_id)
    shape_type = shape.get("type", "")

    ch, cv = default_constraints(shape)
    if ch is not None:
        shape.setdefault("constraintsH", ch)
    if cv is not None:
        shape.setdefault("constraintsV", cv)

    shape.setdefault("transform", dict(IDENTITY_MATRIX))
    shape.setdefault("transformInverse", dict(IDENTITY_MATRIX))

    for attr in DEFAULT_ATTRS:
        default = default_of(shape_type, attr)
        if default is not _NOT_APPLICABLE and attr not in shape:
            shape[attr] = copy.deepcopy(default)

    if "selrect" not in shape:
        if shape_type in PATH_TYPES:
            rect = content_bounds(shape.get("content")) or make_rect(0, 0, 0.01, 0.01)
        elif all(_num(shape.get(k)) for k in ("x", "y", "width", "height")):
            rect = make_rect(shape["x"], shape["y"], shape["width"], shape["height"])
        else:
            rect = make_rect(0, 0, 0.01, 0.01)
        shape["selrect"] = rect
    if "points" not in shape:
        rect = shape["selrect"]
        points = rect_points(rect)
        if shape_type not in PATH_TYPES and not is_identity(shape["transform"]):
            center = (rect["x"] + rect["width"] / 2, rect["y"] + rect["height"] / 2)
            points = transform_points(points, center, {**IDENTITY_MATRIX, **shape["transform"]})
        shape["points"] = points

    for list_key in EMPTY_LIST_KEYS:
        shape.setdefault(list_key, [])
    for map_key in EMPTY_MAP_KEYS:
        shape.setdefault(map_key, {})
    if shape_type not in CONTAINER_TYPES and shape.get("shapes") == []:
        del shape["shapes"]
    for drop_key in DROPPED_WHEN_EMPTY:
        if drop_key in shape and not shape[drop_key]:
            del shape[drop_key]
    return shape
