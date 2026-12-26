"""Raw Penpot data after reading (SPEC 8: `model`).

Shapes stay JSON dictionaries in canonical form (see `reader.expand`), so unknown fields
are kept. Typed accessors cover what the analyzer needs; traversal is always in tree
order, never dictionary order, to keep the output deterministic.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from penpot2fx.constants import ROOT_ID
from penpot2fx.diagnostics import Diagnostics
from penpot2fx.errors import P2fxError
from penpot2fx.tokens import TokenLibrary

KNOWN_SHAPE_TYPES: Final = frozenset(
    {"frame", "group", "rect", "circle", "path", "text", "image", "bool", "svg-raw"}
)


class Shape:
    """One Penpot shape. `data` is the canonical JSON dictionary."""

    __slots__ = ("data",)

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def __repr__(self) -> str:
        return f"Shape({self.type}, {self.name!r}, {self.id})"

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    @property
    def id(self) -> str:
        return str(self.data["id"])

    @property
    def name(self) -> str:
        return str(self.data.get("name", ""))

    @property
    def type(self) -> str:
        return str(self.data.get("type", ""))

    @property
    def parent_id(self) -> str | None:
        value = self.data.get("parentId")
        return None if value is None else str(value)

    @property
    def frame_id(self) -> str | None:
        value = self.data.get("frameId")
        return None if value is None else str(value)

    @property
    def child_ids(self) -> list[str]:
        return [str(c) for c in self.data.get("shapes", [])]

    @property
    def is_root(self) -> bool:
        return self.id == ROOT_ID

    @property
    def selrect(self) -> dict[str, float]:
        rect: dict[str, float] = self.data["selrect"]
        return rect

    @property
    def layout(self) -> str | None:
        value = self.data.get("layout")
        return None if value is None else str(value)

    @property
    def interactions(self) -> list[dict[str, Any]]:
        return list(self.data.get("interactions", []))


@dataclass
class Page:
    id: str
    name: str
    index: int
    shapes: dict[str, Shape]
    flows: list[dict[str, Any]] = field(default_factory=list)
    background: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def root(self) -> Shape | None:
        return self.shapes.get(ROOT_ID)

    def children(self, shape: Shape) -> list[Shape]:
        """Children in `shapes` order: z-order, the last one is on top."""
        return [self.shapes[c] for c in shape.child_ids if c in self.shapes]

    def walk(self, start: Shape | None = None) -> Iterator[Shape]:
        """Pre-order traversal from `start` (default: root), excluding nothing."""
        first = start if start is not None else self.root
        if first is None:
            return
        stack = [first]
        seen: set[str] = set()
        while stack:
            shape = stack.pop()
            if shape.id in seen:
                continue
            seen.add(shape.id)
            yield shape
            stack.extend(reversed(self.children(shape)))

    def top_level_boards(self) -> list[Shape]:
        root = self.root
        if root is None:
            return []
        return [s for s in self.children(root) if s.type == "frame"]

    def ancestry(self, shape: Shape) -> list[Shape]:
        """Ancestors from the top-level shape down to `shape`, root excluded."""
        chain: list[Shape] = []
        current: Shape | None = shape
        guard = 0
        while current is not None and not current.is_root and guard < 10_000:
            chain.append(current)
            parent = current.parent_id
            current = self.shapes.get(parent) if parent else None
            guard += 1
        return list(reversed(chain))

    def describe(self, shape: Shape) -> str:
        """Human readable location for messages: page / board / ... / layer."""
        names = [s.name for s in self.ancestry(shape)]
        return " / ".join([self.name, *names])


@dataclass(frozen=True, slots=True)
class StorageObject:
    id: str
    content_type: str
    size: int | None
    entry: str | None
    meta: dict[str, Any]


@dataclass
class PenpotFile:
    id: str
    name: str
    features: list[str]
    data: dict[str, Any]
    pages: list[Page]
    components: dict[str, dict[str, Any]] = field(default_factory=dict)
    colors: dict[str, dict[str, Any]] = field(default_factory=dict)
    typographies: dict[str, dict[str, Any]] = field(default_factory=dict)
    media: dict[str, dict[str, Any]] = field(default_factory=dict)
    thumbnails: dict[str, dict[str, Any]] = field(default_factory=dict)
    tokens: TokenLibrary | None = None
    tokens_status: Any = None

    @property
    def shape_count(self) -> int:
        return sum(len(p.shapes) for p in self.pages)

    def page(self, page_id: str) -> Page | None:
        return next((p for p in self.pages if p.id == page_id), None)

    def all_shapes(self) -> Iterator[tuple[Page, Shape]]:
        for page in self.pages:
            for shape in page.walk():
                yield page, shape


@dataclass
class Package:
    path: Path
    layout_version: int
    manifest: dict[str, Any]
    files: list[PenpotFile]
    relations: list[tuple[str, str]]
    objects: dict[str, StorageObject]
    diagnostics: Diagnostics

    def file(self, file_id: str) -> PenpotFile | None:
        return next((f for f in self.files if f.id == file_id), None)

    def find_component(self, shape: Shape, owner: PenpotFile) -> dict[str, Any] | None:
        """The component record of an instance, looked up in its `componentFile` (SPEC 2.1)."""
        component_id = shape.get("componentId")
        if component_id is None:
            return None
        file_id = shape.get("componentFile") or owner.id
        source = self.file(str(file_id))
        return None if source is None else source.components.get(str(component_id))

    @property
    def library_ids(self) -> set[str]:
        return {lib for _, lib in self.relations}

    def main_file(self, selector: str | None = None) -> PenpotFile:
        """The file whose boards become screens (SPEC 2.1: `--file` when ambiguous)."""
        if not self.files:
            raise P2fxError("Pakette hiç Penpot dosyası yok.")
        listing = ", ".join(f"'{f.name}' ({f.id})" for f in self.files)
        if selector is not None:
            matches = [f for f in self.files if selector in (f.id, f.name)]
            if len(matches) == 1:
                return matches[0]
            if not matches:
                raise P2fxError(f"--file '{selector}' pakette yok. Dosyalar: {listing}")
            raise P2fxError(
                f"--file '{selector}' birden fazla dosyaya uyuyor; kimliği kullanın: {listing}"
            )
        candidates = [f for f in self.files if f.id not in self.library_ids]
        if len(candidates) == 1:
            return candidates[0]
        raise P2fxError(
            f"Pakette birden fazla dosya var; ekranları üretecek olanı --file ile seçin: {listing}"
        )
