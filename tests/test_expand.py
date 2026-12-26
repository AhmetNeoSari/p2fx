"""Restoring fields dropped by compact layouts (SPEC 2.2), checked against hand values."""

from __future__ import annotations

from typing import Any

from penpot2fx.constants import ROOT_ID
from penpot2fx.reader.expand import IDENTITY_MATRIX, expand_shape

FRAME = "11111111-1111-1111-1111-111111111111"
GROUP = "22222222-2222-2222-2222-222222222222"


def _expand(raw: dict[str, Any]) -> dict[str, Any]:
    return expand_shape(raw, "k", "page-1")


def test_rect_geometry_and_defaults() -> None:
    s = _expand(
        {
            "type": "rect",
            "name": "r",
            "x": 10,
            "y": 20,
            "width": 30,
            "height": 40,
            "parentId": FRAME,
            "frameId": FRAME,
        }
    )
    assert s["id"] == "k"
    assert s["pageId"] == "page-1"
    assert s["transform"] == IDENTITY_MATRIX
    assert s["transformInverse"] == IDENTITY_MATRIX
    assert s["selrect"] == {
        "x": 10,
        "y": 20,
        "width": 30,
        "height": 40,
        "x1": 10,
        "y1": 20,
        "x2": 40,
        "y2": 60,
    }
    assert s["points"] == [
        {"x": 10, "y": 20},
        {"x": 40, "y": 20},
        {"x": 40, "y": 60},
        {"x": 10, "y": 60},
    ]
    assert (s["rotation"], s["opacity"], s["blendMode"]) == (0, 1, "normal")
    assert s["r1"] == s["r4"] == 0
    assert s["layoutItemMargin"] == {"m1": 0, "m2": 0, "m3": 0, "m4": 0}
    assert s["fills"] == s["strokes"] == s["shadow"] == s["interactions"] == []
    assert s["appliedTokens"] == {}
    assert (s["constraintsH"], s["constraintsV"]) == ("left", "top")
    assert "shapes" not in s
    assert "showContent" not in s  # frame-only
    assert "growType" not in s  # never invented


def test_type_scoped_defaults() -> None:
    frame = _expand(
        {
            "type": "frame",
            "x": 0,
            "y": 0,
            "width": 1,
            "height": 1,
            "parentId": ROOT_ID,
            "frameId": ROOT_ID,
        }
    )
    assert frame["shapes"] == []
    assert frame["showContent"] is False
    assert frame["hideInViewer"] is False
    assert "constraintsH" not in frame  # under the root
    group = _expand(
        {
            "type": "group",
            "x": 0,
            "y": 0,
            "width": 1,
            "height": 1,
            "parentId": FRAME,
            "frameId": FRAME,
        }
    )
    assert group["maskedGroup"] is False
    assert "r1" not in group
    text = _expand(
        {
            "type": "text",
            "x": 0,
            "y": 0,
            "width": 1,
            "height": 1,
            "parentId": GROUP,
            "frameId": FRAME,
            "shapes": [],
        }
    )
    assert (text["constraintsH"], text["constraintsV"]) == ("scale", "scale")
    assert "shapes" not in text


def test_present_values_are_never_overwritten() -> None:
    s = _expand(
        {
            "type": "rect",
            "x": 0,
            "y": 0,
            "width": 5,
            "height": 5,
            "opacity": 0.5,
            "constraintsH": "right",
            "parentId": FRAME,
            "frameId": FRAME,
            "growType": "fixed",
        }
    )
    assert s["opacity"] == 0.5
    assert s["constraintsH"] == "right"
    assert s["growType"] == "fixed"


def test_nulls_are_dropped_then_defaulted() -> None:
    s = _expand(
        {
            "type": "path",
            "x": None,
            "y": None,
            "width": None,
            "height": None,
            "hidden": None,
            "selrect": {
                "x": 1,
                "y": 2,
                "width": 3,
                "height": 4,
                "x1": 1,
                "y1": 2,
                "x2": 4,
                "y2": 6,
            },
            "parentId": FRAME,
            "frameId": FRAME,
            "content": [],
        }
    )
    assert "x" not in s
    assert "width" not in s
    assert s["hidden"] is False
    assert s["points"][0] == {"x": 1, "y": 2}


def test_tiny_sizes_are_clamped_like_penpot() -> None:
    s = _expand(
        {
            "type": "rect",
            "x": 0,
            "y": 0,
            "width": 0,
            "height": 0.001,
            "parentId": FRAME,
            "frameId": FRAME,
        }
    )
    assert s["selrect"]["width"] == 0.01
    assert s["selrect"]["height"] == 0.01
    assert s["width"] == 0


def test_path_without_selrect_uses_content_bounds() -> None:
    s = _expand({"type": "path", "parentId": FRAME, "frameId": FRAME, "content": "M10,20L30,60Z"})
    assert s["selrect"]["x"] == 10
    assert s["selrect"]["y2"] == 60
    s = _expand(
        {
            "type": "bool",
            "parentId": FRAME,
            "frameId": FRAME,
            "content": [
                {"command": "move-to", "params": {"x": 5, "y": 6}},
                {
                    "command": "curve-to",
                    "params": {"c1x": 0, "c1y": 0, "c2x": 9, "c2y": 9, "x": 7, "y": 8},
                },
            ],
        }
    )
    assert (s["selrect"]["x"], s["selrect"]["x2"]) == (0, 9)


def test_rotated_points_follow_transform() -> None:
    s = _expand(
        {
            "type": "rect",
            "x": 0,
            "y": 0,
            "width": 2,
            "height": 2,
            "parentId": FRAME,
            "frameId": FRAME,
            "rotation": 90,
            "transform": {"a": 0.0, "b": 1.0, "c": -1.0, "d": 0.0, "e": 0.0, "f": 0.0},
        }
    )
    first = s["points"][0]
    assert abs(first["x"] - 2) < 1e-9
    assert abs(first["y"] - 0) < 1e-9


def test_input_is_not_mutated() -> None:
    raw = {
        "type": "rect",
        "x": 0,
        "y": 0,
        "width": 1,
        "height": 1,
        "parentId": FRAME,
        "frameId": FRAME,
        "fills": [{"fillColor": "#000"}],
    }
    out = _expand(raw)
    out["fills"].append({})
    assert raw["fills"] == [{"fillColor": "#000"}]
    assert "selrect" not in raw
