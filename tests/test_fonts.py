"""Stage 6: font files are read from their sfnt tables and matched to Penpot's families."""

from __future__ import annotations

import struct
from pathlib import Path

from penpot2fx import fonts
from penpot2fx.analyzer import analyze
from penpot2fx.config import load_config
from penpot2fx.diagnostics import Severity
from penpot2fx.reader import read_package
from penpot_factory import WHITE, DesignBuilder, text_content


def make_font(
    family: str,
    subfamily: str,
    weight: int,
    *,
    typographic: str | None = None,
    italic: bool = False,
    variable: bool = False,
) -> bytes:
    """A minimal sfnt file: a `name` table (Windows, English) and an `OS/2` table."""
    records = [(1, family), (2, subfamily)] + ([(16, typographic)] if typographic else [])
    strings = b""
    entries = b""
    for name_id, text in records:
        raw = text.encode("utf-16-be")
        entries += struct.pack(">HHHHHH", 3, 1, 0x409, name_id, len(raw), len(strings))
        strings += raw
    name = struct.pack(">HHH", 0, len(records), 6 + len(entries)) + entries + strings
    os2 = bytearray(78)
    struct.pack_into(">H", os2, 4, weight)
    struct.pack_into(">H", os2, 62, 1 if italic else 0)
    tables = {b"name": name, b"OS/2": bytes(os2)}
    if variable:
        tables[b"fvar"] = b"\x00" * 16
    head = struct.pack(">4sHHHH", b"\x00\x01\x00\x00", len(tables), 0, 0, 0)
    offset = 12 + 16 * len(tables)
    directory = b""
    body = b""
    for tag, data in sorted(tables.items()):
        directory += struct.pack(">4sIII", tag, 0, offset + len(body), len(data))
        body += data
    return head + directory + body


def test_reads_family_weight_and_style() -> None:
    face = fonts.read_face(
        make_font("Poppins Medium", "Regular", 500, typographic="Poppins"), "P-Medium.ttf"
    )
    assert face == fonts.FontFace(
        "P-Medium.ttf", "Poppins Medium", "Regular", "Poppins", 500, False, False
    )
    assert not face.css_bold
    bold = fonts.read_face(make_font("Poppins", "Bold Italic", 700, italic=True), "b.ttf")
    assert bold is not None
    assert bold.css_bold
    assert bold.italic


def test_broken_files_are_not_fonts() -> None:
    assert fonts.read_face(b"", "a.ttf") is None
    assert fonts.read_face(b"\x00\x01\x00\x00\x00\x05" + b"\x00" * 6, "b.ttf") is None
    assert fonts.read_face(make_font("X", "Regular", 400)[:40], "c.ttf") is None


def test_match_takes_nearest_weight_and_slant() -> None:
    faces = [
        fonts.FontFace("r.ttf", "Karla", "Regular", "Karla", 400, False, False),
        fonts.FontFace("b.ttf", "Karla", "Bold", "Karla", 700, False, False),
        fonts.FontFace("i.ttf", "Karla", "Italic", "Karla", 400, True, False),
    ]
    assert fonts.match(faces, "karla", 400, False) == faces[0]
    assert fonts.match(faces, "Karla", 600, False) == faces[1]
    assert fonts.match(faces, "Karla", 550, False) == faces[1]  # a tie goes heavier
    assert fonts.match(faces, "Karla", 400, True) == faces[2]
    assert fonts.match(faces, "Inter", 400, False) is None


def _design(tmp_path: Path, weights: list[int]) -> Path:
    b = DesignBuilder()
    f = b.file("Fonts")
    page = b.page(f, "Screens")
    root = b.add(page, "frame", "screen:Fonts", w=300, h=200, fills=WHITE)
    for i, weight in enumerate(weights):
        b.add(
            page,
            "text",
            f"t{i}",
            root,
            x=10,
            y=10 + 30 * i,
            w=200,
            h=20,
            content=text_content("Hello", family="Poppins", weight=str(weight)),
        )
    return b.write_v1(tmp_path / "fonts.penpot")


def test_analyzer_bundles_matching_files(tmp_path: Path) -> None:
    design = _design(tmp_path, [400, 500, 800])
    out = tmp_path / "out"
    (out / "fonts").mkdir(parents=True)
    (out / "fonts" / "Poppins-Regular.ttf").write_bytes(make_font("Poppins", "Regular", 400))
    (out / "fonts" / "Poppins-Medium.ttf").write_bytes(
        make_font("Poppins Medium", "Regular", 500, typographic="Poppins")
    )
    (out / "fonts" / "broken.ttf").write_bytes(b"not a font")
    (out / "p2fx.yaml").write_text("project:\n  package: com.example.fonts\n", encoding="utf-8")
    result = analyze(read_package(design), load_config(out / "p2fx.yaml"))
    uses = {(u.weight, u.css_family, u.css_bold, u.file_name) for u in result.design.fonts}
    assert uses == {
        (400, "Poppins", False, "Poppins-Regular.ttf"),
        (500, "Poppins Medium", False, "Poppins-Medium.ttf"),
        (800, "Poppins Medium", False, "Poppins-Medium.ttf"),  # nearest weight
    }
    assert [f.file_name for f in result.design.font_files] == [
        "Poppins-Medium.ttf",
        "Poppins-Regular.ttf",
    ]
    codes = {d.code for d in result.diagnostics.items}
    assert {"font-unreadable", "font-weight"} <= codes


def test_missing_font_is_information_only(tmp_path: Path) -> None:
    design = _design(tmp_path, [400])
    out = tmp_path / "out"
    out.mkdir()
    (out / "p2fx.yaml").write_text("project:\n  package: com.example.fonts\n", encoding="utf-8")
    result = analyze(read_package(design), load_config(out / "p2fx.yaml"))
    missing = [d for d in result.diagnostics.items if d.code == "font-missing"]
    assert missing
    assert all(d.severity is Severity.INFO for d in missing)
    assert result.design.fonts[0].file_name is None
