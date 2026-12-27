"""Stage 5: how Penpot layout becomes JavaFX containers in the generated FXML (no Maven)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from penpot2fx.cli import main
from penpot2fx.errors import ExitCode
from penpot2fx.generators.fxml import short_hash
from penpot_factory import LAB_YAML, WHITE, DesignBuilder, build_layout_lab

VIEW = "frontend/src/main/generated-resources/com/example/lab/frontend/lab/LabView.fxml"


def _generate(tmp_path: Path, builder: DesignBuilder) -> ET.Element:
    design = builder.write_v1(tmp_path / "lab.penpot")
    out = tmp_path / "lab"
    out.mkdir()
    (out / "p2fx.yaml").write_text(LAB_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    root = ET.fromstring((out / VIEW).read_text(encoding="utf-8"))
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]  # drop the default namespace
    return root


@pytest.fixture
def lab(tmp_path: Path) -> tuple[ET.Element, dict[str, str]]:
    builder, ids = build_layout_lab()
    return _generate(tmp_path, builder), ids


def _find(root: ET.Element, shape_id: str) -> ET.Element:
    cls = f"s-{short_hash(shape_id)}"
    for element in root.iter():
        if element.get("styleClass") == cls:
            return element
    raise AssertionError(f"{cls} yok")


def _parent(root: ET.Element, child: ET.Element) -> ET.Element:
    for element in root.iter():
        if child in list(element):
            return element
    raise AssertionError("ebeveyn yok")


def _items(element: ET.Element) -> list[ET.Element]:
    children = element.find("children")
    return list(children) if children is not None else []


def _spacers(element: ET.Element) -> list[ET.Element]:
    return [c for c in _items(element) if c.tag == "Region" and c.get("styleClass") is None]


def test_resizable_board_without_layout_keeps_constraints(
    lab: tuple[ET.Element, dict[str, str]],
) -> None:
    root, ids = lab
    assert root.tag == "ConstraintPane"
    assert (root.get("designWidth"), root.get("designHeight")) == ("600", "400")
    corner = _find(root, ids["corner"])
    assert corner.get("ConstraintPane.frame") == "550 350 40 40"
    assert corner.get("ConstraintPane.horizontal") == "right"
    stripe = _find(root, ids["stripe"])
    assert stripe.get("ConstraintPane.horizontal") == "scale"
    assert stripe.get("maxWidth") == "Infinity"
    assert stripe.get("minWidth") is None  # shrinks to what its content needs


def test_space_between_and_evenly_become_growing_spacers(
    lab: tuple[ET.Element, dict[str, str]],
) -> None:
    root, ids = lab
    bar = _find(root, ids["bar"])
    assert bar.tag == "HBox"
    assert len(_spacers(bar)) == 2  # between three items
    assert all(s.get("HBox.hgrow") == "ALWAYS" for s in _spacers(bar))
    assert bar.get("spacing") is None
    even = _find(root, ids["even"])
    assert len(_spacers(even)) == 4  # before, between and after
    assert even.get("snapToPixel") == "false"


def test_align_self_wraps_the_item(lab: tuple[ET.Element, dict[str, str]]) -> None:
    root, ids = lab
    wrapper = _parent(root, _children_of(root, ids["selfend"]))
    assert wrapper.tag == "HBox"
    assert wrapper.get("alignment") == "TOP_RIGHT"
    fill = _find(root, ids["fillbar"])
    assert fill.get("maxWidth") == "Infinity"


def _children_of(root: ET.Element, shape_id: str) -> ET.Element:
    """The <children> element holding a shape's element."""
    return _parent(root, _find(root, shape_id))


def test_grid_fr_tracks_and_cell_alignment(lab: tuple[ET.Element, dict[str, str]]) -> None:
    root, ids = lab
    grid = _find(root, ids["grid"])
    columns = [c.get("percentWidth") for c in grid.iter("ColumnConstraints")]
    assert columns == ["33.3333", "66.6667"]
    rows = list(grid.iter("RowConstraints"))
    assert rows[0].get("prefHeight") == "100"
    assert rows[1].get("vgrow") == "ALWAYS"
    small = _find(root, ids["cell22"])
    assert (small.get("GridPane.halignment"), small.get("GridPane.valignment")) == ("LEFT", "TOP")
    assert (small.get("GridPane.rowIndex"), small.get("GridPane.columnIndex")) == ("1", "1")


def test_no_empty_padding(lab: tuple[ET.Element, dict[str, str]]) -> None:
    root, _ = lab
    for insets in root.iter("Insets"):
        assert any(insets.get(k) != "0" for k in ("top", "right", "bottom", "left"))


def test_clipping_only_when_content_overflows(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Lab")
    page = b.page(f, "Screens")
    root = b.add(page, "frame", "screen:Lab", w=300, h=200, fills=WHITE)
    clipped = b.add(page, "frame", "clipped", root, x=10, y=10, w=100, h=100)
    b.add(page, "rect", "outside", clipped, x=60, y=60, w=100, h=100)
    shown = b.add(page, "frame", "shown", root, x=150, y=10, w=100, h=100, showContent=True)
    b.add(page, "rect", "outside2", shown, x=200, y=60, w=100, h=100)
    inside = b.add(page, "frame", "inside", root, x=10, y=120, w=50, h=50)
    b.add(page, "rect", "small", inside, x=20, y=130, w=10, h=10)
    view = _generate(tmp_path, b)
    assert _find(view, clipped).get("ViewSupport.clipToBounds") == "true"
    assert _find(view, shown).get("ViewSupport.clipToBounds") is None
    assert _find(view, inside).get("ViewSupport.clipToBounds") is None


def test_rotated_item_in_a_box_is_laid_out_by_its_outline(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Lab")
    page = b.page(f, "Screens")
    root = b.add(
        page,
        "frame",
        "screen:Lab",
        w=300,
        h=200,
        fills=WHITE,
        layout="flex",
        layoutFlexDir="row",
        layoutGap={"rowGap": 0, "columnGap": 0},
        layoutPadding={"p1": 0, "p2": 0, "p3": 0, "p4": 0},
    )
    turned = b.add(page, "rect", "turned", root, x=0, y=0, w=100, h=20, rotation=90)
    view = _generate(tmp_path, b)
    element = _find(view, turned)
    assert element.get("rotate") == "90"
    assert _parent(view, _parent(view, element)).tag == "Group"


def test_hidden_absolute_item_has_each_attribute_once(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Lab")
    page = b.page(f, "Screens")
    root = b.add(
        page,
        "frame",
        "screen:Lab",
        w=300,
        h=200,
        fills=WHITE,
        layout="flex",
        layoutFlexDir="row",
        layoutGap={"rowGap": 0, "columnGap": 0},
        layoutPadding={"p1": 0, "p2": 0, "p3": 0, "p4": 0},
    )
    b.add(page, "rect", "ghost", root, x=5, y=5, w=10, h=10, hidden=True, layoutItemAbsolute=True)
    _generate(tmp_path, b)  # ElementTree refuses a repeated attribute
