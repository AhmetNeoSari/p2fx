"""Test helper: write .penpot packages in layout 1, 2 and 3 (SPEC 10.1).

`DesignBuilder` writes a small design in the verbose layout (version 1), the way real
exports look (all fields, nulls included). `convert_v1` turns any version 1 package into
version 2 or 3 by mirroring Penpot's exporter (develop, Dec 2026):

- `app.common.files.shape-compact/compact-object` (prune defaults, round to 4 decimals,
  drop id and default constraints),
- `app.common.files.page-chunks` (JSONL `[id, shape]` chunks bounded by a byte budget),
- `app.binfile.v3` (packed families with a `{"chunks": n}` header, zstd frames in
  STORED entries for version 3, `objects.json` for storage objects).

This port is written independently from `penpot2fx.reader.expand` on purpose: the
reader must restore what this writer drops.
"""

from __future__ import annotations

import copy
import json
import math
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

import zstandard

ROOT = "00000000-0000-0000-0000-000000000000"
IDENTITY = {"a": 1.0, "b": 0.0, "c": 0.0, "d": 1.0, "e": 0.0, "f": 0.0}
COMPACT_FEATURE = "binfile/compact-v1"
DEFAULT_CHUNK_SIZE = 5 * 1024 * 1024
COMPRESSED_CHUNK_SIZE = 18 * 1024 * 1024

# --- shape-compact port ---------------------------------------------------------------

_DEFAULT_ATTRS: dict[str, Any] = {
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
_RADII = {"r1", "r2", "r3", "r4"}
_RADII_TYPES = {"rect", "image", "frame"}
_SCOPED = {
    "hideFillOnExport": {"frame"},
    "showContent": {"frame"},
    "hideInViewer": {"frame"},
    "maskedGroup": {"group"},
    "shapes": {"frame", "group", "bool"},
}
_EMPTY_COLLECTIONS = [
    "fills",
    "strokes",
    "shadow",
    "exports",
    "interactions",
    "grids",
    "shapes",
    "touched",
    "appliedTokens",
    "componentPropertyReferences",
]
_NF = object()


def _default_of(shape_type: str, key: str) -> Any:
    if key not in _DEFAULT_ATTRS:
        return _NF
    if key in _RADII and shape_type not in _RADII_TYPES:
        return _NF
    if key in _SCOPED and shape_type not in _SCOPED[key]:
        return _NF
    return _DEFAULT_ATTRS[key]


def _identity(matrix: Any) -> bool:
    if matrix is None:
        return True
    return all(matrix.get(k, v) == v for k, v in IDENTITY.items())


def _equal(a: Any, b: Any) -> bool:
    """Clojure `=`: 1 and 1.0 differ, maps and vectors compare element-wise."""
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return type(a) is type(b) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


def compact_shape(shape: dict[str, Any]) -> dict[str, Any]:
    s = {k: v for k, v in shape.items() if v is not None}
    id_xf = _identity(s.get("transform"))
    id_inv = _identity(s.get("transformInverse"))
    shape_type = s.get("type")
    path = shape_type in ("path", "bool")
    rot = s.get("rotation")
    safe = id_xf and (rot is None or rot == 0)
    s.pop("pageId", None)
    if id_xf:
        s.pop("transform", None)
    if id_xf and id_inv:
        s.pop("transformInverse", None)
    if safe and not path:
        s.pop("selrect", None)
        s.pop("points", None)
    if id_xf and path:
        s.pop("points", None)
    for key in list(s):
        default = _default_of(str(shape_type), key)
        if default is not _NF and _equal(s[key], default):
            del s[key]
    for key in _EMPTY_COLLECTIONS:
        value = s.get(key)
        if isinstance(value, list | dict) and not value:
            del s[key]
    return s


def round_values(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: round_values(v) for k, v in data.items()}
    if isinstance(data, list):
        return [round_values(v) for v in data]
    if isinstance(data, float) and math.isfinite(data):
        if data.is_integer():
            return data
        return round(data, 4)
    return data


def _default_constraints(shape: dict[str, Any]) -> tuple[str | None, str | None]:
    if shape.get("parentId") == ROOT:
        return None, None
    if shape.get("parentId") == shape.get("frameId"):
        return "left", "top"
    return "scale", "scale"


def compact_object(key: str, shape: dict[str, Any]) -> dict[str, Any]:
    s: dict[str, Any] = round_values(compact_shape(shape))
    ch, cv = _default_constraints(s)
    if s.get("id") == key:
        del s["id"]
    if ch == s.get("constraintsH"):
        s.pop("constraintsH", None)
    if cv == s.get("constraintsV"):
        s.pop("constraintsV", None)
    return s


def _line(key: str, value: Any) -> str:
    return json.dumps([key, value], ensure_ascii=False, separators=(",", ":"))


def chunk_lines(pairs: list[tuple[str, Any]], budget: int) -> list[list[str]]:
    chunks: list[list[str]] = []
    current: list[str] = []
    size = 0
    for key, value in pairs:
        line = _line(key, value)
        n = len(line.encode("utf-8")) + 1
        if current and size + n > budget:
            chunks.append(current)
            current, size = [], 0
        current.append(line)
        size += n
    if current:
        chunks.append(current)
    return chunks


# --- low level zip writing ------------------------------------------------------------


class ZipWriter:
    def __init__(self, path: Path) -> None:
        self.zip = zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED)

    def json(self, name: str, data: Any) -> None:
        self.zip.writestr(name, json.dumps(data, indent=2, ensure_ascii=False))

    def raw(self, name: str, data: bytes) -> None:
        self.zip.writestr(name, data)

    def chunk(self, name: str, lines: list[str], codec: str | None) -> None:
        payload = ("\n".join(lines) + "\n").encode("utf-8")
        if codec == "zstd":
            info = zipfile.ZipInfo(name + ".zstd")
            info.compress_type = zipfile.ZIP_STORED
            self.zip.writestr(info, zstandard.ZstdCompressor(level=3).compress(payload))
        else:
            self.zip.writestr(name, payload)

    def close(self) -> None:
        self.zip.close()


# --- version 1 -> 2 / 3 ---------------------------------------------------------------

_UUID = r"[0-9a-fA-F-]{36}"
_PAGE = re.compile(rf"files/({_UUID})/pages/({_UUID})\.json")
_SHAPE = re.compile(rf"files/({_UUID})/pages/({_UUID})/({_UUID})\.json")
_FAMILY = re.compile(rf"files/({_UUID})/(media|colors|components|typographies)/({_UUID})\.json")
_THUMB = re.compile(rf"files/({_UUID})/thumbnails/([^/]+)/({_UUID})/({_UUID})\.json")
_OBJECT_META = re.compile(rf"objects/({_UUID})\.json")


def convert_v1(
    src: Path,
    dst: Path,
    version: int,
    *,
    budget: int | None = None,
    inline_pages: bool = False,
    unchunked_families: bool = False,
) -> None:
    """Rewrite a version 1 package as version 2 (JSONL) or 3 (zstd)."""
    assert version in (2, 3)
    codec = "zstd" if version == 3 else None
    budget = budget or (COMPRESSED_CHUNK_SIZE if codec else DEFAULT_CHUNK_SIZE)
    source = zipfile.ZipFile(src)
    pages: dict[tuple[str, str], dict[str, Any]] = {}
    shapes: dict[tuple[str, str], list[tuple[str, Any]]] = defaultdict(list)
    families: dict[tuple[str, str], list[tuple[str, Any]]] = defaultdict(list)
    objects: list[tuple[str, Any]] = []
    passthrough: list[str] = []
    manifest = json.loads(source.read("manifest.json"))
    for name in source.namelist():
        if name.endswith("/") or name == "manifest.json":
            continue
        if m := _PAGE.fullmatch(name):
            pages[(m[1], m[2])] = json.loads(source.read(name))
        elif m := _SHAPE.fullmatch(name):
            shapes[(m[1], m[2])].append((m[3], json.loads(source.read(name))))
        elif m := _FAMILY.fullmatch(name):
            families[(m[1], m[2])].append((m[3], json.loads(source.read(name))))
        elif m := _THUMB.fullmatch(name):
            key = f"{m[2]}/{m[3]}/{m[4]}"
            families[(m[1], "thumbnails")].append((key, json.loads(source.read(name))))
        elif m := _OBJECT_META.fullmatch(name):
            objects.append((m[1], json.loads(source.read(name))))
        else:
            passthrough.append(name)

    out = ZipWriter(dst)
    for (file_id, page_id), source_page in pages.items():
        page = dict(source_page)
        options = page.pop("options", None) or {}
        if "flows" not in page and options.get("flows"):
            page["flows"] = options["flows"]  # the exporter writes migrated pages
        if "background" not in page and options.get("background"):
            page["background"] = options["background"]
        pairs = [(sid, compact_object(sid, s)) for sid, s in shapes[(file_id, page_id)]]
        path = f"files/{file_id}/pages/{page_id}.json"
        if inline_pages:
            page["objects"] = dict(pairs)
        else:
            chunks = chunk_lines(pairs, budget)
            for i, lines in enumerate(chunks):
                out.chunk(f"files/{file_id}/pages/{page_id}/chunks/{i}.json", lines, codec)
            page["chunks"] = len(chunks)
        out.json(path, page)
    for (file_id, family), pairs in families.items():
        _write_family(out, f"files/{file_id}/{family}", pairs, budget, codec, unchunked_families)
    if objects:
        _write_family(out, "objects", objects, budget, codec, unchunked_families)
    for name in passthrough:
        out.raw(name, source.read(name))
    manifest["version"] = version
    for entry in manifest.get("files", []):
        entry["features"] = [*entry.get("features", []), COMPACT_FEATURE]
    out.json("manifest.json", manifest)
    out.close()
    source.close()


def _write_family(
    out: ZipWriter,
    base: str,
    pairs: list[tuple[str, Any]],
    budget: int,
    codec: str | None,
    unchunked: bool,
) -> None:
    if unchunked:
        out.json(f"{base}.json", dict(pairs))
        return
    chunks = chunk_lines(pairs, budget)
    for i, lines in enumerate(chunks):
        out.chunk(f"{base}/chunks/{i}.json", lines, codec)
    out.json(f"{base}.json", {"chunks": len(chunks)})


# --- a small version 1 design ---------------------------------------------------------


def _rect(x: float, y: float, w: float, h: float) -> dict[str, float]:
    # Penpot's make-rect: width and height are at least 0.01 (the shape keeps its own size).
    w, h = max(w, 0.01), max(h, 0.01)
    return {"x": x, "y": y, "width": w, "height": h, "x1": x, "y1": y, "x2": x + w, "y2": y + h}


def _points(x: float, y: float, w: float, h: float) -> list[dict[str, float]]:
    w, h = max(w, 0.01), max(h, 0.01)
    return [{"x": x, "y": y}, {"x": x + w, "y": y}, {"x": x + w, "y": y + h}, {"x": x, "y": y + h}]


def text_content(
    text: str,
    *,
    family: str = "Inter",
    size: str = "14",
    weight: str = "400",
    color: str = "#000000",
) -> dict[str, Any]:
    leaf = {
        "text": text,
        "fontFamily": family,
        "fontId": f"gfont-{family.lower()}",
        "fontSize": size,
        "fontWeight": weight,
        "fontStyle": "normal",
        "lineHeight": "1.2",
        "letterSpacing": "0",
        "fills": [{"fillColor": color, "fillOpacity": 1}],
    }
    paragraph = {
        "type": "paragraph",
        "children": [leaf],
        **{k: v for k, v in leaf.items() if k != "text"},
    }
    return {"type": "root", "children": [{"type": "paragraph-set", "children": [paragraph]}]}


@dataclass
class PageSpec:
    id: str
    name: str
    shapes: dict[str, dict[str, Any]] = field(default_factory=dict)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class FileSpec:
    id: str
    name: str
    pages: list[PageSpec] = field(default_factory=list)
    components: dict[str, Any] = field(default_factory=dict)
    colors: dict[str, Any] = field(default_factory=dict)
    typographies: dict[str, Any] = field(default_factory=dict)
    media: dict[str, Any] = field(default_factory=dict)
    thumbnails: dict[str, Any] = field(default_factory=dict)
    tokens: dict[str, Any] | None = None
    features: list[str] = field(
        default_factory=lambda: ["components/v2", "layout/grid", "fdata/shape-data-type"]
    )


class DesignBuilder:
    """Build a version 1 package shape by shape. Ids are deterministic."""

    def __init__(self) -> None:
        self.files: list[FileSpec] = []
        self.objects: dict[str, tuple[dict[str, Any], bytes, str]] = {}
        self.relations: list[list[str]] = []
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        return f"00000000-0000-4000-8000-{self._counter:012d}"

    def file(self, name: str) -> FileSpec:
        spec = FileSpec(id=self.new_id(), name=name)
        self.files.append(spec)
        return spec

    def page(self, file: FileSpec, name: str, **extra: Any) -> PageSpec:
        page = PageSpec(id=self.new_id(), name=name, extra=extra)
        root = {
            "id": ROOT,
            "name": "Root Frame",
            "type": "frame",
            "x": 0,
            "y": 0,
            "width": 0.01,
            "height": 0.01,
            "rotation": 0,
            "selrect": _rect(0, 0, 0.01, 0.01),
            "points": _points(0, 0, 0.01, 0.01),
            "transform": dict(IDENTITY),
            "transformInverse": dict(IDENTITY),
            "parentId": ROOT,
            "frameId": ROOT,
            "flipX": None,
            "flipY": None,
            "hideFillOnExport": False,
            "r1": 0,
            "r2": 0,
            "r3": 0,
            "r4": 0,
            "proportionLock": False,
            "proportion": 1.0,
            "pageId": page.id,
            "strokes": [],
            "fills": [{"fillColor": "#FFFFFF", "fillOpacity": 1}],
            "shapes": [],
        }
        page.shapes[ROOT] = root
        file.pages.append(page)
        return page

    def add(
        self,
        page: PageSpec,
        shape_type: str,
        name: str,
        parent: str = ROOT,
        *,
        x: float = 0,
        y: float = 0,
        w: float = 10,
        h: float = 10,
        **extra: Any,
    ) -> str:
        sid = extra.pop("id", None) or self.new_id()
        parent_shape = page.shapes[parent]
        frame_id = parent if parent_shape["type"] == "frame" else parent_shape["frameId"]
        if parent == ROOT:
            frame_id = ROOT
        path = shape_type in ("path", "bool")
        shape: dict[str, Any] = {
            "id": sid,
            "name": name,
            "type": shape_type,
            "x": None if path else x,
            "y": None if path else y,
            "width": None if path else w,
            "height": None if path else h,
            "rotation": 0,
            "selrect": _rect(x, y, w, h),
            "points": _points(x, y, w, h),
            "transform": dict(IDENTITY),
            "transformInverse": dict(IDENTITY),
            "parentId": parent,
            "frameId": frame_id,
            "flipX": None,
            "flipY": None,
            "pageId": page.id,
            "proportionLock": False,
            "proportion": 1.0,
            "fills": [],
            "strokes": [],
        }
        if parent != ROOT:
            shape["constraintsH"] = "left" if parent == frame_id else "scale"
            shape["constraintsV"] = "top" if parent == frame_id else "scale"
        if shape_type in ("frame", "group", "bool"):
            shape["shapes"] = []
        if shape_type in ("rect", "frame", "image"):
            shape.update({"r1": 0, "r2": 0, "r3": 0, "r4": 0})
        if shape_type == "frame":
            shape.update({"hideFillOnExport": False, "showContent": False, "hideInViewer": False})
        shape.update(extra)
        page.shapes[sid] = shape
        # Penpot keeps flex row/column children in reverse visual order (SPEC 2.3), so a
        # child added later (visually after) goes to the front of `shapes`.
        if parent_shape.get("layout") == "flex" and parent_shape.get("layoutFlexDir", "row") in (
            "row",
            "column",
        ):
            parent_shape["shapes"].insert(0, sid)
        else:
            parent_shape["shapes"].append(sid)
        return sid

    def remove(self, page: PageSpec, sid: str) -> None:
        """Deletes a shape and its children; ids are not reused (new_id keeps counting)."""
        shape = page.shapes.pop(sid)
        for child in list(shape.get("shapes") or []):
            self.remove(page, child)
        parent = page.shapes.get(shape["parentId"])
        if parent is not None and sid in parent.get("shapes", []):
            parent["shapes"].remove(sid)

    def add_object(self, data: bytes, content_type: str, ext: str) -> str:
        oid = self.new_id()
        meta = {
            "id": oid,
            "size": len(data),
            "contentType": content_type,
            "bucket": "file-media-object",
        }
        self.objects[oid] = (meta, data, ext)
        return oid

    def write_v1(self, path: Path) -> Path:
        out = ZipWriter(path)
        manifest = {
            "type": "penpot/export-files",
            "version": 1,
            "generatedBy": "penpot2fx/tests",
            "files": [{"id": f.id, "name": f.name, "features": f.features} for f in self.files],
            "relations": self.relations,
        }
        out.json("manifest.json", manifest)
        for f in self.files:
            out.json(f"files/{f.id}.json", {"id": f.id, "name": f.name, "features": f.features})
            for index, page in enumerate(f.pages):
                out.json(
                    f"files/{f.id}/pages/{page.id}.json",
                    {"options": {}, "id": page.id, "name": page.name, "index": index, **page.extra},
                )
                for sid, shape in page.shapes.items():
                    out.json(f"files/{f.id}/pages/{page.id}/{sid}.json", shape)
            for family in ("components", "colors", "typographies", "media"):
                for key, value in getattr(f, family).items():
                    out.json(f"files/{f.id}/{family}/{key}.json", value)
            for key, value in f.thumbnails.items():
                out.json(f"files/{f.id}/thumbnails/{key}.json", value)
            if f.tokens is not None:
                out.json(f"files/{f.id}/tokens.json", f.tokens)
        for oid, (meta, data, ext) in self.objects.items():
            out.json(f"objects/{oid}.json", meta)
            out.raw(f"objects/{oid}{ext}", data)
        out.close()
        return path


def build_kitchen_sink(builder: DesignBuilder | None = None) -> DesignBuilder:
    """A design touching every shape type, layout, library family and tokens."""
    b = builder or DesignBuilder()
    f = b.file("Kitchen sink")
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    oid = b.add_object(png, "image/png", ".png")
    media_id = b.new_id()
    f.media[media_id] = {
        "id": media_id,
        "name": "logo",
        "width": 4,
        "height": 4,
        "mtype": "image/png",
        "mediaId": oid,
    }

    page = b.page(
        f, "Login page", flows=[{"id": b.new_id(), "name": "Main", "startingFrame": ROOT}]
    )
    screen = b.add(
        page,
        "frame",
        "screen:Login",
        x=100,
        y=50,
        w=360.5,
        h=640.25,
        layout="flex",
        layoutFlexDir="column",
        layoutGap={"rowGap": 12, "columnGap": 0},
        layoutPadding={"p1": 24, "p2": 24, "p3": 24, "p4": 24},
        layoutPaddingType="simple",
        layoutAlignItems="center",
        layoutJustifyContent="start",
        layoutWrapType="nowrap",
        layoutItemHSizing="fix",
        layoutItemVSizing="fix",
        fills=[{"fillColor": "#F5F5F5", "fillOpacity": 1}],
    )
    b.add(
        page,
        "text",
        "Hoş geldiniz",
        screen,
        x=124,
        y=74,
        w=200.123456789,
        h=24,
        content=text_content("Hoş geldiniz", weight="700"),
        growType="auto-width",
    )
    form = b.add(
        page,
        "frame",
        "form:credentials",
        screen,
        x=124,
        y=110,
        w=312,
        h=200,
        layout="flex",
        layoutFlexDir="column",
        layoutGap={"rowGap": 12, "columnGap": 0},
    )
    b.add(
        page,
        "frame",
        "input:username",
        form,
        x=124,
        y=110,
        w=312,
        h=40,
        r1=4,
        r2=4,
        r3=4,
        r4=4,
        strokes=[{"strokeColor": "#CCCCCC", "strokeWidth": 1, "strokeAlignment": "inner"}],
    )
    b.add(page, "frame", "password:password", form, x=124, y=162, w=312, h=40, hidden=False)
    button = b.add(
        page,
        "frame",
        "button:login",
        form,
        x=124,
        y=214,
        w=312,
        h=40,
        interactions=[{"eventType": "click", "actionType": "navigate", "destination": None}],
        shadow=[
            {
                "id": b.new_id(),
                "style": "drop-shadow",
                "offsetX": 0,
                "offsetY": 2,
                "blur": 4,
                "spread": 0,
                "hidden": False,
                "color": {"color": "#000000", "opacity": 0.2},
            }
        ],
    )
    b.add(
        page,
        "text",
        "Giriş yap",
        button,
        x=150,
        y=224,
        w=80,
        h=20,
        content=text_content("Giriş yap"),
    )
    group = b.add(page, "group", "Decoration", screen, x=124, y=330, w=50, h=50)
    b.add(page, "rect", "Rectangle 1", group, x=124, y=330, w=50, h=0.001, opacity=0.5)
    b.add(page, "circle", "Ellipse 1", group, x=124, y=330, w=50, h=50, blendMode="multiply")
    b.add(
        page,
        "path",
        "Arrow",
        screen,
        x=200,
        y=330,
        w=40.33333,
        h=20,
        content=[
            {"command": "move-to", "params": {"x": 200, "y": 330}},
            {"command": "line-to", "params": {"x": 240.33333, "y": 350}},
            {
                "command": "curve-to",
                "params": {"c1x": 210, "c1y": 335, "c2x": 220, "c2y": 345, "x": 200, "y": 350},
            },
            {"command": "close-path", "params": {}},
        ],
    )
    b.add(
        page,
        "path",
        "Flipped",
        screen,
        x=250,
        y=330,
        w=20,
        h=20,
        content="M250,330L270,350Z",
        transform={"a": -1.0, "b": 0.0, "c": 0.0, "d": 1.0, "e": 0.0, "f": 0.0},
        transformInverse={"a": -1.0, "b": 0.0, "c": 0.0, "d": 1.0, "e": 0.0, "f": 0.0},
        points=[
            {"x": 270, "y": 330},
            {"x": 250, "y": 330},
            {"x": 250, "y": 350},
            {"x": 270, "y": 350},
        ],
    )
    b.add(
        page,
        "bool",
        "Union",
        screen,
        x=280,
        y=330,
        w=20,
        h=20,
        boolType="union",
        content=[{"command": "move-to", "params": {"x": 280, "y": 330}}],
    )
    b.add(
        page,
        "rect",
        "Photo",
        screen,
        x=124,
        y=400,
        w=64,
        h=64,
        fills=[
            {
                "fillImage": {
                    "id": media_id,
                    "width": 4,
                    "height": 4,
                    "mtype": "image/png",
                    "keepAspectRatio": True,
                },
                "fillOpacity": 1,
            }
        ],
    )
    b.add(
        page,
        "rect",
        "Rotated",
        screen,
        x=200,
        y=400,
        w=30,
        h=10,
        rotation=45.0,
        transform={"a": 0.7071, "b": 0.7071, "c": -0.7071, "d": 0.7071, "e": 0.0, "f": 0.0},
        transformInverse={"a": 0.7071, "b": -0.7071, "c": 0.7071, "d": 0.7071, "e": 0.0, "f": 0.0},
        points=[
            {"x": 211.4645, "y": 394.4645},
            {"x": 232.6777, "y": 415.6777},
            {"x": 225.6066, "y": 422.7487},
            {"x": 204.3934, "y": 401.5355},
        ],
    )
    b.add(
        page,
        "svg-raw",
        "Raw svg",
        screen,
        x=124,
        y=480,
        w=10,
        h=10,
        content={"tag": "svg", "attrs": {}},
    )
    b.add(
        page,
        "frame",
        "Grid board",
        screen,
        x=124,
        y=500,
        w=200,
        h=100,
        layout="grid",
        layoutGridRows=[{"type": "flex", "value": 1}],
        layoutGridColumns=[{"type": "fixed", "value": 100}],
        layoutGridCells={},
        appliedTokens={"fill": "color.primary"},
    )

    page2 = b.page(f, "Dashboard", background="#E2E8F0")
    board = b.add(page2, "frame", "screen:Dashboard", x=0, y=0, w=1800, h=1340)
    b.add(
        page2,
        "text",
        "Başlık / alt başlık: İçerik",
        board,
        x=10,
        y=10,
        w=300,
        h=30,
        content=text_content("İŞÇİ ğüşöç", family="Poppins", weight="500"),
    )

    b.page(f, "Empty page")

    color_id = b.new_id()
    f.colors[color_id] = {
        "id": color_id,
        "name": "primary",
        "color": "#0066CC",
        "opacity": 1,
        "path": "brand",
    }
    typo_id = b.new_id()
    f.typographies[typo_id] = {
        "id": typo_id,
        "name": "Body",
        "fontFamily": "Inter",
        "fontSize": "14",
        "fontWeight": "400",
        "lineHeight": "1.4",
        "fontId": "gfont-inter",
        "fontStyle": "normal",
        "letterSpacing": "0",
        "textTransform": "none",
    }
    comp_id = b.new_id()
    f.components[comp_id] = {
        "id": comp_id,
        "name": "Button",
        "path": "ui",
        "mainInstanceId": button,
        "mainInstancePage": page.id,
        "variantId": None,
    }
    f.thumbnails[f"frame/{page.id}/{screen}"] = {
        "fileId": f.id,
        "pageId": page.id,
        "frameId": screen,
        "tag": "frame",
        "mediaId": oid,
    }
    f.tokens = {
        "Base": {
            "color": {"blue": {"$value": "#0066CC", "$type": "color", "$description": ""}},
            "space": {"base": {"$value": "8", "$type": "spacing", "$description": ""}},
        },
        "Light": {
            "color": {"primary": {"$value": "{color.blue}", "$type": "color", "$description": ""}},
            "space": {"md": {"$value": "{space.base} * 2", "$type": "spacing", "$description": ""}},
        },
        "$themes": [
            {
                "id": b.new_id(),
                "name": "Light",
                "group": "Mode",
                "selectedTokenSets": {"Light": "enabled"},
            }
        ],
        "$metadata": {
            "tokenSetOrder": ["Base", "Light"],
            "activeThemes": ["Mode/Light"],
            "activeSets": ["Base", "Light"],
        },
    }
    return b


def _comparable(shape: dict[str, Any]) -> dict[str, Any]:
    """Compact layouts rebuild `points` of identity-transform shapes from `selrect` in
    the standard corner order (Penpot itself does), so a version 1 file whose points
    start at another corner only matches as a set of corners."""
    if _identity(shape.get("transform")) and isinstance(shape.get("points"), list):
        shape = dict(shape)
        shape["points"] = sorted(
            shape["points"], key=lambda p: (round(p["x"], 3), round(p["y"], 3))
        )
    return shape


def snapshot(package: Any) -> dict[str, Any]:
    """Layout-independent view of a read package, for equality checks."""
    return {
        "files": [
            {
                "id": f.id,
                "name": f.name,
                "features": f.features,
                "data": f.data,
                "pages": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "index": p.index,
                        "flows": p.flows,
                        "background": p.background,
                        "extra": p.extra,
                        "shapes": {sid: _comparable(s.data) for sid, s in sorted(p.shapes.items())},
                    }
                    for p in f.pages
                ],
                "components": f.components,
                "colors": f.colors,
                "typographies": f.typographies,
                "media": f.media,
                "thumbnails": f.thumbnails,
                "tokens": None if f.tokens is None else copy.deepcopy(f.tokens.sets),
                "tokens_status": f.tokens_status,
            }
            for f in package.files
        ],
        "relations": package.relations,
        "objects": {
            k: (o.content_type, o.size, o.entry, o.meta) for k, o in sorted(package.objects.items())
        },
    }


def assert_close(a: Any, b: Any, path: str = "$", tol: float = 2e-4) -> None:
    """Deep equality with a tolerance for floats (compact layouts round to 4 decimals)."""
    if isinstance(a, dict) and isinstance(b, dict):
        if a.keys() != b.keys():
            only_a = sorted(set(a) - set(b))
            only_b = sorted(set(b) - set(a))
            raise AssertionError(f"{path}: keys differ, only left {only_a}, only right {only_b}")
        for k in a:
            assert_close(a[k], b[k], f"{path}.{k}", tol)
    elif isinstance(a, list | tuple) and isinstance(b, list | tuple):
        if len(a) != len(b):
            raise AssertionError(f"{path}: length {len(a)} != {len(b)}")
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            assert_close(x, y, f"{path}[{i}]", tol)
    elif isinstance(a, bool) or isinstance(b, bool):
        if a is not b:
            raise AssertionError(f"{path}: {a!r} != {b!r}")
    elif isinstance(a, int | float) and isinstance(b, int | float):
        if abs(a - b) > tol * max(1.0, abs(a), abs(b)):
            raise AssertionError(f"{path}: {a!r} != {b!r}")
    elif a != b:
        raise AssertionError(f"{path}: {a!r} != {b!r}")


WHITE = [{"fillColor": "#FFFFFF", "fillOpacity": 1}]
BLUE = [{"fillColor": "#0066CC", "fillOpacity": 1}]


def _flex(direction: str, gap: float, pad: float = 0, **extra: Any) -> dict[str, Any]:
    return {
        "layout": "flex",
        "layoutFlexDir": direction,
        "layoutGap": {"rowGap": gap, "columnGap": gap},
        "layoutPadding": {"p1": pad, "p2": pad, "p3": pad, "p4": pad},
        "layoutPaddingType": "simple",
        "layoutWrapType": "nowrap",
        **extra,
    }


def build_login(
    builder: DesignBuilder | None = None,
    *,
    forgot: bool = False,
    login_id: str = "login",
    screen_id: str = "Login",
    dashboard: bool = True,
) -> DesignBuilder:
    """SPEC Ek B: the Stage 3 input.

    `forgot` adds button:forgotPassword (Ek B step 5); `login_id` / `screen_id` rename layers
    and `dashboard=False` deletes the Dashboard screen (SPEC 6). Shape ids stay the same.
    """
    b = builder or DesignBuilder()
    f = b.file("Login example")
    page = b.page(f, "Screens")
    login = b.add(
        page,
        "frame",
        f"screen:{screen_id}",
        x=0,
        y=0,
        w=400,
        h=480,
        fills=WHITE,
        **_flex("column", 12, 24, layoutAlignItems="center", layoutJustifyContent="center"),
    )
    b.add(
        page,
        "text",
        "Hoş geldiniz",
        login,
        x=24,
        y=24,
        w=352,
        h=30,
        content=text_content("Hoş geldiniz", size="24", weight="700"),
        growType="auto-height",
    )
    form = b.add(
        page,
        "frame",
        "form:credentials",
        login,
        x=24,
        y=66,
        w=352,
        h=220,
        layoutItemHSizing="fill",
        **_flex("column", 12),
    )
    user = b.add(
        page,
        "frame",
        "input:username",
        form,
        x=24,
        y=66,
        w=352,
        h=40,
        layoutItemHSizing="fill",
        fills=WHITE,
        strokes=[{"strokeColor": "#CCCCCC", "strokeWidth": 1, "strokeAlignment": "inner"}],
    )
    b.add(
        page,
        "text",
        "Kullanıcı adı",
        user,
        x=36,
        y=76,
        w=200,
        h=20,
        content=text_content("Kullanıcı adı"),
    )
    pwd = b.add(page, "frame", "password:password", form, x=24, y=118, w=352, h=40, fills=WHITE)
    b.add(page, "text", "Parola", pwd, x=36, y=128, w=200, h=20, content=text_content("Parola"))
    button = b.add(
        page,
        "frame",
        f"button:{login_id}",
        form,
        x=24,
        y=170,
        w=352,
        h=40,
        fills=BLUE,
        r1=6,
        r2=6,
        r3=6,
        r4=6,
    )
    b.add(
        page,
        "text",
        "Giriş yap",
        button,
        x=150,
        y=180,
        w=80,
        h=20,
        content=text_content("Giriş yap"),
    )
    b.add(
        page,
        "text",
        "label:errorMessage",
        form,
        x=24,
        y=222,
        w=352,
        h=20,
        content=text_content(" "),
    )
    board = b.add(page, "frame", "screen:Dashboard", x=500, y=0, w=800, h=600, fills=WHITE)
    if not dashboard:
        b.remove(page, board)
    # added last so that existing shapes keep their ids, as in Penpot
    if forgot:
        link = b.add(page, "frame", "button:forgotPassword", form, x=24, y=246, w=200, h=24)
        b.add(
            page,
            "text",
            "Parolamı unuttum",
            link,
            x=24,
            y=246,
            w=200,
            h=20,
            content=text_content("Parolamı unuttum"),
        )
    return b


LOGIN_YAML = """\
project:
  package: com.example.login
screens:
  Login:
    actions:
      login:
        kind: backend
        request: [username, password]
        response: { displayName: String }
        onSuccess: Dashboard
"""


def build_control_panel(builder: DesignBuilder | None = None) -> DesignBuilder:
    """ADR-005: status indicator, switch, high-rate value, input and a command button."""
    b = builder or DesignBuilder()
    f = b.file("Control panel")
    components_page = b.page(f, "Components")
    variant_id = b.new_id()
    variants = {}
    for state in ("On", "Off", "Fault", "Disabled"):  # Disabled is not a value (Ek A rule 8)
        main = b.add(components_page, "frame", f"Pump, {state}", x=0, y=0, w=80, h=32)
        comp_id = b.new_id()
        f.components[comp_id] = {
            "id": comp_id,
            "name": "Pump",
            "path": "Status",
            "mainInstanceId": main,
            "mainInstancePage": components_page.id,
            "variantId": variant_id,
            "variantProperties": [{"name": "State", "value": state}],
        }
        variants[state] = comp_id
    page = b.page(f, "Screens")
    panel = b.add(
        page,
        "frame",
        "screen:ControlPanel",
        x=0,
        y=0,
        w=640,
        h=400,
        fills=WHITE,
        **_flex("column", 16, 24),
    )
    status = b.add(
        page,
        "frame",
        "status:pump {clickable}",
        panel,
        x=24,
        y=24,
        w=80,
        h=32,
        componentId=variants["On"],
        componentFile=f.id,
        fills=[{"fillColor": "#22AA44", "fillOpacity": 1}],
    )
    b.add(page, "text", "Pompa", status, x=30, y=30, w=60, h=20, content=text_content("Pompa"))
    b.add(page, "frame", "switch:valve", panel, x=24, y=72, w=60, h=30)
    b.add(
        page,
        "text",
        "label:pressure {format=%.1f bar}",
        panel,
        x=24,
        y=118,
        w=200,
        h=20,
        content=text_content("0.0 bar"),
    )
    b.add(page, "frame", "input:setpoint", panel, x=24, y=154, w=200, h=36)
    apply = b.add(page, "frame", "button:apply", panel, x=24, y=206, w=120, h=36, fills=BLUE)
    b.add(page, "text", "Uygula", apply, x=40, y=214, w=60, h=20, content=text_content("Uygula"))
    b.add(
        page,
        "text",
        "label:errorMessage",
        panel,
        x=24,
        y=258,
        w=300,
        h=20,
        content=text_content(" "),
    )
    return b


CONTROL_PANEL_YAML = """\
screens:
  ControlPanel:
    state:
      pressure: { type: double, update: stream, maxRate: 30 }
    actions:
      apply:
        kind: command
        request: [setpoint]
"""


LAB_SIZE = (600.0, 400.0)


def build_layout_lab(builder: DesignBuilder | None = None) -> tuple[DesignBuilder, dict[str, str]]:
    """Stage 5: one screen with every layout rule and no text (fonts do not change sizes).

    Returns the builder and the shape ids by name; tests/test_layout.py computes where each
    shape must be for a window size.
    """
    b = builder or DesignBuilder()
    f = b.file("Layout lab")
    page = b.page(f, "Screens")
    ids: dict[str, str] = {}
    fill = [{"fillColor": "#CBD5E1", "fillOpacity": 1}]
    dark = [{"fillColor": "#334155", "fillOpacity": 1}]
    w, h = LAB_SIZE
    root = ids["root"] = b.add(page, "frame", "screen:Lab", x=0, y=0, w=w, h=h, fills=WHITE)
    # flex row, space-between, centered across; stretches with the window
    bar = ids["bar"] = b.add(
        page,
        "frame",
        "bar",
        root,
        x=0,
        y=0,
        w=w,
        h=60,
        fills=fill,
        constraintsH="leftright",
        constraintsV="top",
        **_flex("row", 0, 10, layoutJustifyContent="space-between", layoutAlignItems="center"),
    )
    for i, name in enumerate(("bar1", "bar2", "bar3")):
        ids[name] = b.add(page, "rect", name, bar, x=10 + i * 270, y=10, w=40, h=40, fills=dark)
    # an absolute item of the flex row: out of the flow, keeps its box, over bar2 (top layer)
    badge = ids["badge"] = b.add(
        page, "rect", "badge", bar, x=290, y=5, w=30, h=50, fills=WHITE, layoutItemAbsolute=True
    )
    layers = page.shapes[bar]["shapes"]  # the last of `shapes` is the top layer (SPEC 2.3)
    layers.remove(badge)
    layers.append(badge)
    # flex column: a filling item and one aligned on its own (align-self)
    side = ids["side"] = b.add(
        page,
        "frame",
        "side",
        root,
        x=0,
        y=60,
        w=100,
        h=340,
        fills=fill,
        constraintsH="left",
        constraintsV="topbottom",
        **_flex("column", 10, 10, layoutAlignItems="start"),
    )
    ids["fillbar"] = b.add(
        page,
        "rect",
        "fillbar",
        side,
        x=10,
        y=70,
        w=80,
        h=30,
        fills=dark,
        layoutItemHSizing="fill",
    )
    ids["selfend"] = b.add(
        page,
        "rect",
        "selfend",
        side,
        x=50,
        y=110,
        w=40,
        h=40,
        fills=dark,
        layoutItemAlignSelf="end",
    )
    # space-evenly with three fixed items
    ids["even"] = even = b.add(
        page,
        "frame",
        "even",
        side,
        x=10,
        y=160,
        w=80,
        h=20,
        fills=WHITE,
        **_flex("row", 0, 0, layoutJustifyContent="space-evenly"),
    )
    for i, name in enumerate(("even1", "even2", "even3")):
        # space-evenly: (80 - 3 * 10) / 4 = 12.5 before, between and after the items
        ids[name] = b.add(
            page, "rect", name, even, x=22.5 + i * 22.5, y=160, w=10, h=10, fills=dark
        )
    # grid: 1fr 2fr columns, one fixed and one flexible row; stretches both ways
    grid = ids["grid"] = b.add(
        page,
        "frame",
        "grid",
        root,
        x=100,
        y=60,
        w=500,
        h=340,
        constraintsH="leftright",
        constraintsV="topbottom",
        layout="grid",
        layoutGridColumns=[{"type": "flex", "value": 1}, {"type": "flex", "value": 2}],
        layoutGridRows=[{"type": "fixed", "value": 100}, {"type": "flex", "value": 1}],
        layoutGap={"rowGap": 0, "columnGap": 0},
        layoutPadding={"p1": 0, "p2": 0, "p3": 0, "p4": 0},
        layoutGridCells={},
    )
    cells: dict[str, dict[str, Any]] = {}
    w3 = 500 / 3
    for name, (row, col, x, y, cw, ch) in {
        "cell11": (1, 1, 100, 60, w3, 100),
        "cell12": (1, 2, 100 + w3, 60, 2 * w3, 100),
        "cell21": (2, 1, 100, 160, w3, 240),
    }.items():
        sid = ids[name] = b.add(
            page,
            "rect",
            name,
            grid,
            x=x,
            y=y,
            w=cw,
            h=ch,
            fills=dark if col == 1 else fill,
            layoutItemHSizing="fill",
            layoutItemVSizing="fill",
        )
        cell_id = b.new_id()
        cells[cell_id] = {
            "id": cell_id,
            "row": row,
            "column": col,
            "rowSpan": 1,
            "columnSpan": 1,
            "position": "manual",
            "alignSelf": "auto",
            "justifySelf": "auto",
            "shapes": [sid],
        }
    # a fixed item in a big cell: Penpot puts it at the start of the cell
    sid = ids["cell22"] = b.add(
        page, "rect", "cell22", grid, x=100 + w3, y=160, w=50, h=50, fills=dark
    )
    cell_id = b.new_id()
    cells[cell_id] = {
        "id": cell_id,
        "row": 2,
        "column": 2,
        "rowSpan": 1,
        "columnSpan": 1,
        "position": "manual",
        "alignSelf": "auto",
        "justifySelf": "auto",
        "shapes": [sid],
    }
    page.shapes[grid]["layoutGridCells"] = cells
    # constraints on the board itself
    ids["corner"] = b.add(
        page,
        "rect",
        "corner",
        root,
        x=550,
        y=350,
        w=40,
        h=40,
        fills=dark,
        constraintsH="right",
        constraintsV="bottom",
    )
    ids["dot"] = b.add(
        page,
        "rect",
        "dot",
        root,
        x=290,
        y=370,
        w=20,
        h=20,
        fills=dark,
        constraintsH="center",
        constraintsV="bottom",
    )
    ids["stripe"] = b.add(
        page,
        "rect",
        "stripe",
        root,
        x=150,
        y=385,
        w=300,
        h=10,
        fills=dark,
        constraintsH="scale",
        constraintsV="bottom",
    )
    # Stage 6: two shadows and a layer blur make an FXML effect chain JavaFX must load
    shadows = [
        {"style": "drop-shadow", "offsetX": o, "offsetY": o, "blur": 4, "spread": 0,
         "hidden": False, "color": {"color": "#000000", "opacity": 0.4}}
        for o in (2, 4)
    ]  # fmt: skip
    ids["glow"] = b.add(
        page,
        "rect",
        "glow",
        root,
        x=500,
        y=350,
        w=20,
        h=20,
        fills=dark,
        constraintsH="right",
        constraintsV="bottom",
        shadow=shadows,
        blur={"type": "layer-blur", "value": 2, "hidden": False},
    )
    # a vector shape that stretches with the board (scale constraint): JavaFX scales it
    wave = [
        {"command": "move-to", "params": {"x": 100, "y": 300}},
        {"command": "line-to", "params": {"x": 200, "y": 320}},
    ]
    ids["wave"] = b.add(
        page,
        "path",
        "wave",
        root,
        x=100,
        y=300,
        w=100,
        h=20,
        content=wave,
        fills=dark,
        constraintsH="scale",
        constraintsV="top",
    )
    return b, ids


LAB_YAML = """\
project:
  package: com.example.lab
"""


def _fill(color: str) -> list[dict[str, Any]]:
    return [{"fillColor": color, "fillOpacity": 1}]


def _stroke(color: str, width: float = 1) -> list[dict[str, Any]]:
    return [
        {
            "strokeColor": color,
            "strokeOpacity": 1,
            "strokeWidth": width,
            "strokeAlignment": "inner",
            "strokeStyle": "solid",
        }
    ]


# Stage 7: the look of each variant, by component set and state value
CONTROL_VARIANTS: dict[str, dict[str, tuple[str, str]]] = {
    # set: state value -> (fill or stroke colour, text colour)
    "Btn": {
        "Varsayılan": ("#1D4ED8", "#FFFFFF"),
        "Üzerinde": ("#3B82F6", "#FFFFFF"),
        "Basılı": ("#1E3A8A", "#E0E7FF"),
        "Pasif": ("#9CA3AF", "#F3F4F6"),
        "Odak": ("#2563EB", "#FFFFFF"),
    },
    "Field": {"default": ("#9CA3AF", "#111827"), "hovered": ("#4B5563", "#111827"),
              "focused": ("#7C3AED", "#111827")},
    "Lamp": {"OK": ("#16A34A", "#FFFFFF"), "Warning": ("#CA8A04", "#000000"),
             "Alarm": ("#DC2626", "#FFFFFF")},
    "Valve": {"On": ("#0891B2", "#FFFFFF"), "Off": ("#E5E7EB", "#374151")},
}  # fmt: skip


def build_controls(builder: DesignBuilder | None = None) -> tuple[DesignBuilder, dict[str, str]]:
    """Stage 7: every control role, variant states (Turkish names too) and a board without
    layout whose layer (paint) order is the reverse of the reading order."""
    b = builder or DesignBuilder()
    f = b.file("Controls")
    components = b.page(f, "Components")
    first: dict[str, str] = {}  # set -> component id of its first (default) variant
    for set_name, looks in CONTROL_VARIANTS.items():
        variant_id = b.new_id()
        for i, (value, (paint, ink)) in enumerate(looks.items()):
            look: dict[str, Any] = (
                {"strokes": _stroke(paint, 2)} if set_name == "Field" else {"fills": _fill(paint)}
            )
            main = b.add(components, "frame", f"{set_name}, {value}", x=0, y=50 * i, w=120, h=36,
                         **look)  # fmt: skip
            b.add(components, "text", "Text", main, x=10, y=50 * i + 8, w=100, h=20,
                  content=text_content(value, color=ink))  # fmt: skip
            comp_id = b.new_id()
            f.components[comp_id] = {
                "id": comp_id,
                "name": set_name,
                "path": "Controls",
                "mainInstanceId": main,
                "mainInstancePage": components.id,
                "variantId": variant_id,
                "variantProperties": [{"name": "State", "value": value}],
            }
            first.setdefault(set_name, comp_id)
    page = b.page(f, "Screens")
    ids: dict[str, str] = {}
    root = ids["root"] = b.add(page, "frame", "screen:Controls", w=400, h=760, fills=WHITE)

    def instance(set_name: str) -> dict[str, Any]:
        paint, _ = next(iter(CONTROL_VARIANTS[set_name].values()))
        look: dict[str, Any] = (
            {"strokes": _stroke(paint, 2)} if set_name == "Field" else {"fills": _fill(paint)}
        )
        return {"componentId": first[set_name], "componentFile": f.id, **look}

    def text(parent: str, value: str, x: float, y: float, color: str = "#000000") -> None:
        b.add(page, "text", value, parent, x=x, y=y, w=80, h=20,
              content=text_content(value, color=color))  # fmt: skip

    # (name, layer name, x, y, w, h, extra, text) in reading order
    rows: list[tuple[str, str, float, float, float, float, dict[str, Any], str | None]] = [
        ("name", "input:name", 24, 20, 200, 32, instance("Field"), "Adınız"),
        ("secret", "password:secret", 24, 60, 200, 32, {"strokes": _stroke("#9CA3AF")}, None),
        ("notes", "textarea:notes", 24, 100, 200, 60, {"strokes": _stroke("#9CA3AF")}, None),
        ("agree", "checkbox:agree", 24, 170, 200, 24, {}, "Kabul ediyorum"),
        ("small", "radio:small {group=size}", 24, 200, 90, 24, {}, "Küçük"),
        ("large", "radio:large {group=size}", 124, 200, 90, 24, {}, "Büyük"),
        ("bold", "toggle:bold", 24, 230, 80, 28, {"fills": _fill("#E5E7EB")}, "Kalın"),
        ("city", "combo:city", 24, 270, 200, 30, {}, None),
        ("items", "list:items", 24, 310, 200, 60, {}, None),
        ("day", "date:day", 24, 380, 200, 30, {}, None),
        ("level", "slider:level", 24, 420, 200, 24, {}, None),
        ("charge", "progress:charge", 24, 450, 200, 12, {}, None),
        ("lamp", "status:lamp", 24, 470, 120, 30, instance("Lamp"), "OK"),
        ("valve", "switch:valve", 24, 510, 80, 30, instance("Valve"), "On"),
        ("save", "button:save", 24, 550, 120, 36, instance("Btn"), "Kaydet"),
        ("refresh", "button:refresh", 160, 550, 120, 36, {"fills": _fill("#F3F4F6")}, None),
        ("help", "link:help", 24, 600, 100, 20, {}, "Yardım"),
        ("errorMessage", "label:errorMessage", 24, 630, 300, 20, {}, " "),
        ("orders", "table:orders", 24, 660, 200, 80, {}, None),
        ("logo", "image:logo", 240, 660, 60, 60, {"fills": _fill("#CBD5E1")}, None),
    ]
    # layers are added bottom to top in the reverse order: paint order != reading order
    for name, layer, x, y, w, h, extra, label in reversed(rows):
        kind = "text" if layer.startswith("label:") else "frame"
        if kind == "text":
            ids[name] = b.add(page, "text", layer, root, x=x, y=y, w=w, h=h,
                              content=text_content(label or " "))  # fmt: skip
            continue
        ids[name] = b.add(page, "frame", layer, root, x=x, y=y, w=w, h=h, **extra)
        if label is not None:
            sets = {"name": "Field", "lamp": "Lamp", "valve": "Valve", "save": "Btn"}
            ink = (
                next(iter(CONTROL_VARIANTS[sets[name]].values()))[1] if name in sets else "#000000"
            )
            text(ids[name], label, x + 10, y + 4, ink)
    # an icon button: a flex row of [icon, text] becomes the Labeled's graphic
    refresh = page.shapes[ids["refresh"]]
    refresh.update(_flex("row", 8, 8))
    refresh["layoutAlignItems"] = "center"
    icon = ids["refreshIcon"] = b.add(
        page, "path", "icon", ids["refresh"], x=168, y=560, w=16, h=16,
        content=[{"command": "move-to", "params": {"x": 168, "y": 568}},
                 {"command": "line-to", "params": {"x": 184, "y": 568}}],
        strokes=_stroke("#111827", 2),
    )  # fmt: skip
    del icon
    b.add(page, "text", "Yenile", ids["refresh"], x=192, y=558, w=60, h=20,
          content=text_content("Yenile", color="#111827"))  # fmt: skip
    return b, ids


CONTROLS_YAML = """\
project:
  package: com.example.controls
"""


def _link(action: str, destination: str | None = None, **extra: Any) -> dict[str, Any]:
    link: dict[str, Any] = {"eventType": "click", "actionType": action, "preserveScroll": False}
    if destination is not None:
        link["destination"] = destination
    return {**link, **extra}


NAVIGATION_SIZE = (480.0, 360.0)


def build_navigation(builder: DesignBuilder | None = None) -> tuple[DesignBuilder, dict[str, str]]:
    """Stage 8: every prototype link kind between two screens and three dialogs.

    Home (480x360, no layout: children keep their constraints) has
    - openMenu at the top right (constraint right): opens Menu at a manual offset below
      itself, closes on a click outside;
    - filters: opens Filters in the middle of the window over a dimmed background;
    - help: toggles Tip at the top right corner of the panel (positionRelativeTo);
    - details: navigates to Details; site: opens a URL.
    Details has back (prev-screen). Menu has close (close-overlay without destination) and
    goDetails (navigate from inside an overlay). Filters has a checkbox and apply
    (close-overlay naming Filters).
    """
    b = builder or DesignBuilder()
    f = b.file("Navigation")
    page = b.page(f, "Screens")
    ids: dict[str, str] = {}
    width, height = NAVIGATION_SIZE
    ids["Menu"] = b.new_id()
    ids["Filters"] = b.new_id()
    ids["Tip"] = b.new_id()
    ids["Details"] = b.new_id()
    home = ids["Home"] = b.add(page, "frame", "screen:Home", w=width, h=height, fills=WHITE)
    fade = {"animation": {"animationType": "dissolve", "duration": 200, "easing": "linear"}}

    def button(parent: str, name: str, label: str, x: float, y: float, **extra: Any) -> str:
        shape = b.add(page, "frame", name, parent, x=x, y=y, w=100, h=32, fills=BLUE, **extra)
        b.add(page, "text", label, shape, x=x + 8, y=y + 6, w=84, h=20,
              content=text_content(label, color="#FFFFFF"))  # fmt: skip
        return shape

    ids["openMenu"] = button(
        home, "button:openMenu", "Menü", 360, 16, constraintsH="right",
        interactions=[_link("open-overlay", ids["Menu"], overlayPosType="manual",
                            overlayPosition={"x": -60, "y": 40}, closeClickOutside=True,
                            backgroundOverlay=False, positionRelativeTo=None, **fade)],
    )  # fmt: skip
    ids["filters"] = button(
        home, "button:filters", "Filtre", 20, 16,
        interactions=[_link("open-overlay", ids["Filters"], overlayPosType="center",
                            positionRelativeTo=home, backgroundOverlay=True,
                            closeClickOutside=False)],
    )  # fmt: skip
    panel = ids["panel"] = b.add(page, "frame", "panel", home, x=20, y=120, w=300, h=200,
                                 fills=[{"fillColor": "#E2E8F0", "fillOpacity": 1}])  # fmt: skip
    ids["help"] = button(
        panel, "button:help", "Yardım", 40, 140,
        interactions=[_link("toggle-overlay", ids["Tip"], overlayPosType="top-right",
                            positionRelativeTo=panel)],
    )  # fmt: skip
    ids["details"] = button(
        home, "button:details", "Ayrıntı", 20, 64,
        interactions=[_link("navigate", ids["Details"], **fade)],
    )  # fmt: skip
    ids["site"] = button(
        home, "link:site", "Site", 140, 64,
        interactions=[_link("open-url", url="https://example.com/")],
    )  # fmt: skip
    b.add(page, "text", "label:errorMessage", home, x=20, y=330, w=300, h=20,
          content=text_content(" "))  # fmt: skip

    details = b.add(page, "frame", "screen:Details", id=ids["Details"], x=600, w=width,
                    h=height, fills=WHITE)  # fmt: skip
    ids["back"] = button(details, "button:back", "Geri", 620, 16,
                         interactions=[_link("prev-screen")])  # fmt: skip

    menu = b.add(page, "frame", "dialog:Menu", id=ids["Menu"], x=0, y=500, w=160, h=120,
                 fills=[{"fillColor": "#F8FAFC", "fillOpacity": 1}])  # fmt: skip
    ids["close"] = button(menu, "button:close", "Kapat", 30, 516,
                          interactions=[_link("close-overlay", "")])  # fmt: skip
    ids["goDetails"] = button(menu, "button:goDetails", "Ayrıntı", 30, 564,
                              interactions=[_link("navigate", ids["Details"])])  # fmt: skip

    filters = b.add(page, "frame", "dialog:Filters", id=ids["Filters"], x=200, y=500, w=200,
                    h=140, fills=[{"fillColor": "#FFFFFF", "fillOpacity": 1}])  # fmt: skip
    ids["onlyActive"] = b.add(page, "frame", "checkbox:onlyActive", filters, x=216, y=516,
                              w=160, h=24)  # fmt: skip
    b.add(page, "text", "Etkin", ids["onlyActive"], x=240, y=518, w=100, h=20,
          content=text_content("Etkin"))  # fmt: skip
    ids["apply"] = button(filters, "button:apply", "Uygula", 216, 580,
                          interactions=[_link("close-overlay", ids["Filters"])])  # fmt: skip

    tip = b.add(page, "frame", "dialog:Tip", id=ids["Tip"], x=500, y=500, w=120, h=60,
                fills=[{"fillColor": "#FEF3C7", "fillOpacity": 1}])  # fmt: skip
    b.add(page, "text", "label:tipText", tip, x=510, y=510, w=100, h=20,
          content=text_content("İpucu"))  # fmt: skip
    return b, ids


NAVIGATION_YAML = """\
project:
  package: com.example.nav
"""


def build_parts(
    builder: DesignBuilder | None = None, *, differ: bool = False
) -> tuple[DesignBuilder, dict[str, str]]:
    """Stage 8: one include part on two screens. Home is a flex row (the part is its first,
    fixed-width child); Settings has no layout (the part keeps its constraints). The part has
    two navigation buttons and a toggle whose value both screens share. `differ`: the copy on
    Settings has an extra layer."""
    b = builder or DesignBuilder()
    f = b.file("Parts")
    page = b.page(f, "Screens")
    ids: dict[str, str] = {"Home": b.new_id(), "Settings": b.new_id()}
    gray = [{"fillColor": "#1E293B", "fillOpacity": 1}]

    def sidebar(screen: str, x0: float, extra: dict[str, Any]) -> str:
        bar = b.add(page, "frame", "include:Sidebar", screen, x=x0, y=0, w=120, h=300,
                    fills=gray, **extra)  # fmt: skip
        for i, (name, target) in enumerate((("toHome", "Home"), ("toSettings", "Settings"))):
            button = b.add(page, "frame", f"button:{name}", bar, x=x0 + 10, y=20 + 44 * i,
                           w=100, h=32, fills=BLUE,
                           interactions=[_link("navigate", ids[target])])  # fmt: skip
            b.add(page, "text", target, button, x=x0 + 18, y=26 + 44 * i, w=84, h=20,
                  content=text_content(target, color="#FFFFFF"))  # fmt: skip
        compact = b.add(page, "frame", "toggle:compact", bar, x=x0 + 10, y=120, w=100,
                        h=28, fills=[{"fillColor": "#E5E7EB", "fillOpacity": 1}])  # fmt: skip
        b.add(page, "text", "Dar", compact, x=x0 + 18, y=124, w=80, h=20,
              content=text_content("Dar"))  # fmt: skip
        if differ and screen == ids["Settings"]:
            b.add(page, "rect", "extra", bar, x=x0 + 10, y=200, w=20, h=20, fills=BLUE)
        return bar

    home = b.add(page, "frame", "screen:Home", id=ids["Home"], w=420, h=300, fills=WHITE,
                 **_flex("row", 0))  # fmt: skip
    ids["homeBar"] = sidebar(home, 0, {"layoutItemVSizing": "fill"})
    content = b.add(page, "frame", "content", home, x=120, y=0, w=300, h=300,
                    fills=[{"fillColor": "#F1F5F9", "fillOpacity": 1}],
                    layoutItemHSizing="fill", layoutItemVSizing="fill")  # fmt: skip
    b.add(page, "text", "Ana sayfa", content, x=140, y=20, w=200, h=20,
          content=text_content("Ana sayfa"))  # fmt: skip
    settings = b.add(page, "frame", "screen:Settings", id=ids["Settings"], x=500, w=420,
                     h=300, fills=WHITE)  # fmt: skip
    ids["settingsBar"] = sidebar(settings, 500, {"constraintsV": "topbottom"})
    b.add(page, "text", "Ayarlar", settings, x=640, y=20, w=200, h=20,
          content=text_content("Ayarlar"))  # fmt: skip
    return b, ids


PARTS_YAML = """\
project:
  package: com.example.parts
"""


# -- Stage 9: data ------------------------------------------------------------------------

DATA_SIZE: Final = (680, 420)
DATA_ORDERS: Final = (
    ("Ayşe Yılmaz", "€1,250.50", "Açık"),
    ("Mehmet Demir", "€980", "Kapalı"),
    ("Can Öz", "€12,400", "Açık"),
)
DATA_ALERTS: Final = (
    ("Satış uyarısı", "Hedefin %75'i"),
    ("Stok uyarısı", "Vana 3 düşük"),
)


def build_data(builder: DesignBuilder | None = None) -> tuple[DesignBuilder, dict[str, str]]:
    """Stage 9: a designed table, a list of cards and two combos on one screen.

    - table:orders, rows drawn in a column flex: a grey header row (Müşteri, Tutar, Durum)
      and three sample rows, white and light grey in turn;
    - list:alerts, a column flex with gap 8: two cards, each with label:title and
      label:detail;
    - combo:mode {options=Otomatik|Manuel} (fixed items) and combo:city (from the backend);
    - button:apply sends the inputs (the combos' selections); label:errorMessage.
    """
    b = builder or DesignBuilder()
    f = b.file("Data")
    page = b.page(f, "Screens")
    ids: dict[str, str] = {}
    width, height = DATA_SIZE
    screen = ids["Orders"] = b.add(page, "frame", "screen:Orders", w=width, h=height,
                                   fills=WHITE)  # fmt: skip
    table = ids["orders"] = b.add(page, "frame", "table:orders", screen, x=20, y=20, w=400,
                                  h=128, fills=WHITE, strokes=_stroke("#CBD5E1"),
                                  **_flex("column", 0))  # fmt: skip
    columns = (12, 172, 292)

    def row(name: str, y: float, values: tuple[str, ...], fill: str, weight: str) -> str:
        shape = b.add(page, "frame", name, table, x=20, y=y, w=400, h=32, fills=_fill(fill))
        for x, value in zip(columns, values, strict=True):
            content = text_content(value, size="13", weight=weight, color="#0F172A")
            b.add(page, "text", value, shape, x=20 + x, y=y + 7, w=110, h=18, content=content)
        return shape

    ids["header"] = row("header", 20, ("Müşteri", "Tutar", "Durum"), "#E2E8F0", "700")
    for index, values in enumerate(DATA_ORDERS):
        ids[f"row{index}"] = row(f"row {index}", 52 + 32 * index, values,
                                 "#FFFFFF" if index % 2 == 0 else "#F8FAFC", "400")  # fmt: skip

    alerts = ids["alerts"] = b.add(page, "frame", "list:alerts", screen, x=440, y=20, w=220,
                                   h=200, **_flex("column", 8))  # fmt: skip
    for index, (title, detail) in enumerate(DATA_ALERTS):
        y = 20 + 64 * index
        card = ids[f"card{index}"] = b.add(page, "frame", "card", alerts, x=440, y=y, w=220,
                                           h=56, fills=_fill("#FEF3C7"))  # fmt: skip
        b.add(page, "text", "label:title", card, x=452, y=y + 8, w=196, h=18,
              content=text_content(title, size="13", weight="700"))  # fmt: skip
        b.add(page, "text", "label:detail", card, x=452, y=y + 30, w=196, h=18,
              content=text_content(detail, size="12", color="#78350F"))  # fmt: skip

    for name, layer, x, value in (
        ("mode", "combo:mode {options=Otomatik|Manuel}", 20, "Otomatik"),
        ("city", "combo:city", 200, "Ankara"),
    ):
        ids[name] = b.add(page, "frame", layer, screen, x=x, y=180, w=160, h=32,
                          fills=WHITE, strokes=_stroke("#94A3B8"))  # fmt: skip
        b.add(page, "text", value, ids[name], x=x + 10, y=187, w=120, h=18,
              content=text_content(value))  # fmt: skip
    ids["apply"] = b.add(page, "frame", "button:apply", screen, x=20, y=240, w=120, h=36,
                         fills=BLUE)  # fmt: skip
    b.add(page, "text", "Uygula", ids["apply"], x=32, y=248, w=96, h=20,
          content=text_content("Uygula", color="#FFFFFF"))  # fmt: skip
    b.add(page, "text", "label:errorMessage", screen, x=20, y=290, w=400, h=20,
          content=text_content(" "))  # fmt: skip
    return b, ids


DATA_YAML = """\
project:
  package: com.example.data
"""

LIVE_YAML: Final = (
    DATA_YAML
    + """\
screens:
  Orders:
    collections:
      alerts: { update: live, maxRate: 10 }
"""
)
