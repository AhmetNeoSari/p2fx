"""Font files from the user's `fonts:` folders (SPEC 5.2 "Fontlar").

JavaFX matches CSS weights only between Regular and Bold of one family: a Medium (500) or
SemiBold (600) file declares its own family ("Poppins Medium") and is reached only by that
name. So the generator reads each file's `name` and `OS/2` tables and writes the family the
file declares, with `bold` only for a file that is the Bold style of its family.

Only the sfnt container (TrueType / OpenType, `.ttf` / `.otf`) is read. A file that cannot be
read is reported, never fatal.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

FONT_SUFFIXES = (".ttf", ".otf")
MAX_FONT_BYTES = 32 * 1024 * 1024
_SFNT_VERSIONS = (b"\x00\x01\x00\x00", b"OTTO", b"true")


@dataclass(frozen=True, slots=True)
class FontFace:
    file_name: str
    family: str  # name id 1: the family JavaFX reports and CSS must use
    subfamily: str  # name id 2: Regular | Bold | Italic | Bold Italic
    typographic_family: str  # name id 16, else id 1: the family designers see
    weight: int  # OS/2 usWeightClass
    italic: bool
    variable: bool  # has an `fvar` table: JavaFX shows only its default instance

    @property
    def css_bold(self) -> bool:
        return self.subfamily.lower().startswith("bold")


def _tables(data: bytes) -> dict[bytes, tuple[int, int]]:
    if len(data) < 12 or data[:4] not in _SFNT_VERSIONS:
        return {}
    (count,) = struct.unpack_from(">H", data, 4)
    tables = {}
    for i in range(count):
        at = 12 + 16 * i
        if at + 16 > len(data):
            return {}
        tag, _checksum, offset, length = struct.unpack_from(">4sIII", data, at)
        if offset + length > len(data):
            continue
        tables[tag] = (offset, length)
    return tables


def _names(data: bytes, offset: int, length: int) -> dict[int, str]:
    """Name id -> string; Windows English first, then any Windows, Unicode, Mac."""
    if length < 6:
        return {}
    _format, count, strings = struct.unpack_from(">HHH", data, offset)
    found: dict[int, tuple[int, str]] = {}
    for i in range(count):
        at = offset + 6 + 12 * i
        if at + 12 > offset + length:
            break
        platform, _encoding, language, name_id, size, start = struct.unpack_from(
            ">HHHHHH", data, at
        )
        begin = offset + strings + start
        raw = data[begin : begin + size]
        if platform == 3:
            rank = 0 if language == 0x409 else 1
            text = raw.decode("utf-16-be", errors="replace")
        elif platform == 0:
            rank, text = 2, raw.decode("utf-16-be", errors="replace")
        elif platform == 1:
            rank, text = 3, raw.decode("latin-1")
        else:
            continue
        if name_id not in found or rank < found[name_id][0]:
            found[name_id] = (rank, text.strip())
    return {k: v for k, (_rank, v) in found.items()}


def read_face(data: bytes, file_name: str) -> FontFace | None:
    try:
        tables = _tables(data)
        if b"name" not in tables:
            return None
        names = _names(data, *tables[b"name"])
        family = names.get(1)
        if not family:
            return None
        weight, italic = 400, "italic" in names.get(2, "").lower()
        if b"OS/2" in tables:
            offset, length = tables[b"OS/2"]
            if length >= 64:
                (weight,) = struct.unpack_from(">H", data, offset + 4)
                (selection,) = struct.unpack_from(">H", data, offset + 62)
                italic = bool(selection & 1)
        return FontFace(
            file_name=file_name,
            family=family,
            subfamily=names.get(2, "Regular"),
            typographic_family=names.get(16) or family,
            weight=weight,
            italic=italic,
            variable=b"fvar" in tables,
        )
    except (struct.error, ValueError):
        return None


def norm(family: str) -> str:
    return "".join(c for c in family.lower() if c.isalnum())


def match(faces: list[FontFace], family: str, weight: int, italic: bool) -> FontFace | None:
    """The file to draw `family` at `weight`: same family, same slant if there is one,
    nearest weight (heavier wins a tie, like CSS above 500); None when the family is absent."""
    wanted = norm(family)
    candidates = [f for f in faces if norm(f.typographic_family) == wanted]
    candidates = candidates or [f for f in faces if norm(f.family) == wanted]
    if not candidates:
        return None
    slanted = [f for f in candidates if f.italic == italic] or candidates
    return min(slanted, key=lambda f: (abs(f.weight - weight), -f.weight, f.file_name))


def scan(folder: Path) -> list[tuple[str, bytes]]:
    """Font files of a folder (not recursive), sorted by name: (file name, bytes)."""
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(folder.iterdir()):
        wanted = path.suffix.lower() in FONT_SUFFIXES and path.is_file()
        if wanted and path.stat().st_size <= MAX_FONT_BYTES:
            out.append((path.name, path.read_bytes()))
    return out
