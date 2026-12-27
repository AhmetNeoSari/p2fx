"""Stage 6: paint that needs more than CSS colours (images, booleans, masks, path rules)."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from typing import Any

import pytest

from penpot2fx.analyzer import analyze
from penpot2fx.cli import main
from penpot2fx.config import load_config
from penpot2fx.errors import ExitCode
from penpot2fx.generators.fxml import css_property_known, short_hash
from penpot2fx.reader import read_package
from penpot_factory import LAB_YAML, WHITE, DesignBuilder, PageSpec

FRONTEND = "frontend/src/main/generated-resources/com/example/lab/frontend"


def png(width: int = 2, height: int = 2) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _screen() -> tuple[DesignBuilder, PageSpec, str]:
    b = DesignBuilder()
    page = b.page(b.file("Lab"), "Screens")
    root = b.add(page, "frame", "screen:Lab", w=300, h=200, fills=WHITE)
    return b, page, root


def _generate(tmp_path: Path, b: DesignBuilder) -> tuple[ET.Element, str, Path]:
    design = b.write_v1(tmp_path / "lab.penpot")
    out = tmp_path / "lab"
    out.mkdir()
    (out / "p2fx.yaml").write_text(LAB_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    view = out / FRONTEND / "lab"
    root = ET.fromstring((view / "LabView.fxml").read_text(encoding="utf-8"))
    for element in root.iter():
        element.tag = element.tag.rsplit("}", 1)[-1]
    return root, (view / "lab.css").read_text(encoding="utf-8"), out


def _find(root: ET.Element, shape_id: str) -> ET.Element:
    cls = f"s-{short_hash(shape_id)}"
    for element in root.iter():
        if cls in (element.get("styleClass") or "").split():
            return element
    raise AssertionError(f"{cls} not in the view")


def _image_fill(b: DesignBuilder, page: PageSpec, data: bytes, mtype: str) -> dict[str, Any]:
    ext = {"image/png": ".png", "image/webp": ".webp"}[mtype]
    oid = b.add_object(data, mtype, ext)
    media_id = b.new_id()
    file = next(f for f in b.files if page in f.pages)
    file.media[media_id] = {
        "id": media_id,
        "name": "pic",
        "width": 2,
        "height": 2,
        "mtype": mtype,
        "mediaId": oid,
    }
    return {
        "fillImage": {
            "id": media_id,
            "width": 2,
            "height": 2,
            "mtype": mtype,
            "keepAspectRatio": True,
        },
        "fillOpacity": 1,
    }


def test_image_fill_is_bundled_and_drawn(tmp_path: Path) -> None:
    b, page, root = _screen()
    pic = b.add(
        page,
        "rect",
        "pic",
        root,
        x=10,
        y=10,
        w=50,
        h=40,
        fills=[_image_fill(b, page, png(), "image/png")],
    )
    view, css, out = _generate(tmp_path, b)
    oid = next(iter(b.objects))
    assert (out / FRONTEND / "images" / f"{oid}.png").read_bytes() == png()
    cls = f".s-{short_hash(pic)}"
    rule = css[css.index(cls + " {") :].split("}")[0]
    assert f'-fx-background-image: url("../images/{oid}.png")' in rule
    assert "-fx-background-size: cover" in rule
    assert _find(view, pic).tag == "Region"


def test_image_javafx_cannot_open_is_a_placeholder(tmp_path: Path) -> None:
    b, page, root = _screen()
    b.add(
        page,
        "rect",
        "pic",
        root,
        x=10,
        y=10,
        w=50,
        h=40,
        fills=[_image_fill(b, page, b"RIFF....WEBP", "image/webp")],
    )
    design = b.write_v1(tmp_path / "lab.penpot")
    (tmp_path / "p2fx.yaml").write_text(LAB_YAML, encoding="utf-8")
    result = analyze(read_package(design), load_config(tmp_path / "p2fx.yaml"))
    assert result.design.images == ()
    assert "image-format" in {d.code for d in result.diagnostics.items}
    _view, css, out = _generate(tmp_path, b)
    assert "#e2e8f0" in css
    assert not (out / FRONTEND / "images").exists()


def test_boolean_without_stored_path_is_computed(tmp_path: Path) -> None:
    b, page, root = _screen()
    shape = b.add(
        page,
        "bool",
        "cut",
        root,
        x=10,
        y=10,
        w=40,
        h=40,
        boolType="difference",
        fills=[{"fillColor": "#ff0000", "fillOpacity": 1}],
    )
    b.add(page, "rect", "base", shape, x=10, y=10, w=40, h=40)
    b.add(page, "circle", "hole", shape, x=20, y=20, w=20, h=20)
    view, css, _ = _generate(tmp_path, b)
    element = _find(view, shape)
    assert element.tag == "BoolShape"
    assert element.get("operation") == "difference"
    operands = element.find("operands")
    assert operands is not None
    assert [o.tag for o in operands] == ["Rectangle", "Ellipse"]
    assert operands[1].get("centerX") == "20"  # relative to the boolean
    assert f".s-{short_hash(shape)} .p2fx-bool {{" in css


def test_mask_clips_with_its_first_child(tmp_path: Path) -> None:
    b, page, root = _screen()
    group = b.add(page, "group", "masked", root, x=20, y=20, w=60, h=60, maskedGroup=True)
    b.add(
        page,
        "circle",
        "mask",
        group,
        x=20,
        y=20,
        w=60,
        h=60,
        fills=[{"fillColor": "#000000", "fillOpacity": 1}],
    )
    face = b.add(
        page,
        "rect",
        "face",
        group,
        x=0,
        y=0,
        w=100,
        h=100,
        fills=[{"fillColor": "#00ff00", "fillOpacity": 1}],
    )
    view, _css, _ = _generate(tmp_path, b)
    element = _find(view, group)
    clip = element.find("clip")
    assert clip is not None
    assert clip[0].tag == "Ellipse"
    children = element.find("children")
    assert children is not None
    assert len(children) == 1  # the mask shape itself is not drawn
    _find(view, face)


def _path(b: DesignBuilder, page: PageSpec, parent: str, **extra: Any) -> str:
    content = [
        {"command": "move-to", "params": {"x": 10, "y": 50}},
        {"command": "line-to", "params": {"x": 90, "y": 50}},
    ]
    return b.add(page, "path", "line", parent, x=10, y=50, w=80, h=0, content=content, **extra)


def test_path_stroke_caps_arrows_and_fill_rule(tmp_path: Path) -> None:
    b, page, root = _screen()
    stroke = {
        "strokeColor": "#000000",
        "strokeOpacity": 1,
        "strokeWidth": 2,
        "strokeAlignment": "center",
        "strokeStyle": "solid",
        "strokeCapStart": "round",
        "strokeCapEnd": "line-arrow",
    }
    line = _path(b, page, root, strokes=[stroke], svgAttrs={"fillRule": "evenodd"})
    view, css, _ = _generate(tmp_path, b)
    element = _find(view, line)
    assert element.get("fillRule") == "EVEN_ODD"
    # the arrow: back 2.5 and aside 1.5 stroke widths from the end point (80,0)
    assert element.get("content") == "M0,0L80,0M75,3 L80,0 L75,-3"
    rule = css[css.index(f".s-{short_hash(line)} {{") :].split("}")[0]
    assert "-fx-stroke-line-cap: round" in rule


def test_rotated_path_is_not_turned_twice(tmp_path: Path) -> None:
    """Penpot stores a path's points already rotated; the box is their bounding box."""
    b, page, root = _screen()
    content = [
        {"command": "move-to", "params": {"x": 50, "y": 10}},
        {"command": "line-to", "params": {"x": 50, "y": 90}},
    ]
    points = [{"x": 50, "y": 10}, {"x": 50, "y": 90}, {"x": 50, "y": 90}, {"x": 50, "y": 10}]
    line = b.add(
        page,
        "path",
        "turned",
        root,
        x=10,
        y=50,
        w=80,
        h=0,
        content=content,
        rotation=90,
        points=points,
    )
    view, _css, _ = _generate(tmp_path, b)
    element = _find(view, line)
    assert element.get("rotate") is None
    assert element.get("content") == "M0,0L0,80"


def test_group_paint_is_not_drawn(tmp_path: Path) -> None:
    b, page, root = _screen()
    group = b.add(
        page,
        "group",
        "g",
        root,
        x=10,
        y=10,
        w=40,
        h=40,
        fills=[{"fillColor": "#000000", "fillOpacity": 1}],
    )
    b.add(
        page,
        "rect",
        "r",
        group,
        x=10,
        y=10,
        w=40,
        h=40,
        fills=[{"fillColor": "#ff0000", "fillOpacity": 1}],
    )
    design = b.write_v1(tmp_path / "lab.penpot")
    (tmp_path / "p2fx.yaml").write_text(LAB_YAML, encoding="utf-8")
    result = analyze(read_package(design), load_config(tmp_path / "p2fx.yaml"))
    screen = result.design.screens[0]
    node = next(n for n in screen.root.walk() if n.id == group)
    assert node.style.fills == ()


@pytest.mark.parametrize(
    ("name", "known"),
    [
        ("-fx-fill", True),
        ("-color-primary", True),
        ("-fx-stroke-linecap", False),
        ("-fx-text-color", False),
    ],
)
def test_css_whitelist(name: str, known: bool) -> None:
    assert css_property_known(name) is known


def _shadow(offset: float, opacity: float) -> dict[str, Any]:
    return {
        "style": "drop-shadow", "offsetX": offset, "offsetY": offset, "blur": 4, "spread": 0,
        "hidden": False, "color": {"color": "#000000", "opacity": opacity},
    }  # fmt: skip


def test_shadows_and_blur_become_an_effect_chain(tmp_path: Path) -> None:
    b, page, root = _screen()
    one = b.add(page, "rect", "one", root, x=10, y=10, w=40, h=40, shadow=[_shadow(2, 0.5)])
    many = b.add(
        page, "rect", "many", root, x=60, y=10, w=40, h=40,
        shadow=[_shadow(2, 0.5), _shadow(4, 0.25)], blur={"type": "layer-blur", "value": 4},
    )  # fmt: skip
    view, css, _ = _generate(tmp_path, b)
    assert "-fx-effect: dropshadow(" in css[css.index(f".s-{short_hash(one)} {{") :]
    assert css.count("-fx-effect") == 1  # CSS would replace the FXML chain
    effect = _find(view, many).find("effect")
    assert effect is not None
    blur = effect[0]
    assert blur.tag == "GaussianBlur"
    assert blur.get("radius") == "6"
    blend = blur.find("input/Blend")
    assert blend is not None
    shadows = [e for e in blend.iter() if e.tag == "DropShadow"]
    assert [s.get("offsetX") for s in shadows] == ["2", "4"]  # first shadow on top


def test_image_shape_draws_its_picture(tmp_path: Path) -> None:
    b, page, root = _screen()
    fill = _image_fill(b, page, png(), "image/png")
    pic = b.add(page, "image", "pic", root, x=10, y=10, w=50, h=40, metadata=fill["fillImage"])
    _view, css, out = _generate(tmp_path, b)
    oid = next(iter(b.objects))
    assert (out / FRONTEND / "images" / f"{oid}.png").is_file()
    rule = css[css.index(f".s-{short_hash(pic)} {{") :].split("}")[0]
    assert "-fx-background-image" in rule


def test_gradient_border_keeps_its_gradient(tmp_path: Path) -> None:
    b, page, root = _screen()
    gradient = {
        "type": "linear", "startX": 0, "startY": 0, "endX": 1, "endY": 0, "width": 1,
        "stops": [{"color": "#ff0000", "opacity": 1, "offset": 0},
                  {"color": "#0000ff", "opacity": 1, "offset": 1}],
    }  # fmt: skip
    stroke = {"strokeColorGradient": gradient, "strokeOpacity": 1, "strokeWidth": 2,
              "strokeAlignment": "inner", "strokeStyle": "solid"}  # fmt: skip
    box = b.add(page, "rect", "box", root, x=10, y=10, w=40, h=40, strokes=[stroke])
    _view, css, _ = _generate(tmp_path, b)
    rule = css[css.index(f".s-{short_hash(box)} {{") :].split("}")[0]
    assert "-fx-border-color: linear-gradient(" in rule
