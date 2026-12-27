"""Read a .penpot package of manifest version 1, 2 or 3 into the model (SPEC 2.1).

Layout differences end here:

- version 1: one JSON entry per shape and per library object;
- version 2: pages and families packed into JSONL chunks of `[key, value]` lines;
- version 3: as version 2, chunks compressed with zstd (`.json.zstd`).

The structure of each page and family is decided by what the package carries, and a
mismatch with the manifest version is reported, not trusted blindly: the file is right.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from penpot2fx.constants import ROOT_ID
from penpot2fx.diagnostics import Diagnostics
from penpot2fx.errors import PenpotFormatError
from penpot2fx.model import KNOWN_SHAPE_TYPES, Package, Page, PenpotFile, Shape, StorageObject
from penpot2fx.reader.archive import Archive, Limits
from penpot2fx.reader.expand import expand_shape
from penpot2fx.tokens import TokenLibrary

SUPPORTED_VERSIONS: Final = (1, 2, 3)
MANIFEST_TYPE: Final = "penpot/export-files"
FAMILIES: Final = ("media", "colors", "components", "typographies", "thumbnails")

_UUID: Final = r"[0-9a-fA-F-]{36}"
_CHUNK: Final = r"chunks/(\d+)\.json(?:\.[^/.]+)?"
_RE_FILE: Final = re.compile(rf"files/({_UUID})\.json")
_RE_PAGE: Final = re.compile(rf"files/({_UUID})/pages/({_UUID})\.json")
_RE_SHAPE: Final = re.compile(rf"files/({_UUID})/pages/({_UUID})/({_UUID})\.json")
_RE_PAGE_CHUNK: Final = re.compile(rf"files/({_UUID})/pages/({_UUID})/{_CHUNK}")
_RE_FAMILY_HEADER: Final = re.compile(rf"files/({_UUID})/({'|'.join(FAMILIES)})\.json")
_RE_FAMILY_CHUNK: Final = re.compile(rf"files/({_UUID})/({'|'.join(FAMILIES)})/{_CHUNK}")
_RE_FAMILY_ENTRY: Final = re.compile(
    rf"files/({_UUID})/(media|colors|components|typographies)/({_UUID})\.json"
)
_RE_THUMBNAIL: Final = re.compile(rf"files/({_UUID})/thumbnails/([^/]+)/({_UUID})/({_UUID})\.json")
_RE_TOKENS: Final = re.compile(rf"files/({_UUID})/(tokens|tokens-status)\.json")
_RE_OBJECT_META: Final = re.compile(rf"objects/({_UUID})\.json")
_RE_OBJECT_BINARY: Final = re.compile(rf"objects/({_UUID})(\.[A-Za-z0-9+]+)")
_RE_OBJECT_CHUNK: Final = re.compile(rf"objects/{_CHUNK}")
_OBJECTS_HEADER: Final = "objects.json"
_PAGE_KEYS: Final = frozenset(
    {"id", "name", "index", "chunks", "objects", "options", "flows", "background"}
)
# Feature the compact writer adds to the manifest; a layout detail, not a design feature.
LAYOUT_FEATURES: Final = frozenset({"binfile/compact-v1"})


@dataclass
class _FileEntries:
    file: str | None = None
    pages: dict[str, str] = field(default_factory=dict)
    shapes: dict[str, dict[str, str]] = field(default_factory=lambda: defaultdict(dict))
    page_chunks: dict[str, dict[int, str]] = field(default_factory=lambda: defaultdict(dict))
    family_headers: dict[str, str] = field(default_factory=dict)
    family_chunks: dict[str, dict[int, str]] = field(default_factory=lambda: defaultdict(dict))
    family_entries: dict[str, dict[str, str]] = field(default_factory=lambda: defaultdict(dict))
    tokens: str | None = None
    tokens_status: str | None = None


@dataclass
class _Index:
    files: dict[str, _FileEntries] = field(default_factory=lambda: defaultdict(_FileEntries))
    object_meta: dict[str, str] = field(default_factory=dict)
    object_binary: dict[str, str] = field(default_factory=dict)
    object_header: str | None = None
    object_chunks: dict[int, str] = field(default_factory=dict)
    unknown: list[str] = field(default_factory=list)


def _index_entries(names: list[str]) -> _Index:
    index = _Index()
    for name in names:
        if name == "manifest.json":
            continue
        if m := _RE_FILE.fullmatch(name):
            index.files[m[1]].file = name
        elif m := _RE_PAGE.fullmatch(name):
            index.files[m[1]].pages[m[2]] = name
        elif m := _RE_SHAPE.fullmatch(name):
            index.files[m[1]].shapes[m[2]][m[3]] = name
        elif m := _RE_PAGE_CHUNK.fullmatch(name):
            index.files[m[1]].page_chunks[m[2]][int(m[3])] = name
        elif m := _RE_FAMILY_HEADER.fullmatch(name):
            index.files[m[1]].family_headers[m[2]] = name
        elif m := _RE_FAMILY_CHUNK.fullmatch(name):
            index.files[m[1]].family_chunks[m[2]][int(m[3])] = name
        elif m := _RE_FAMILY_ENTRY.fullmatch(name):
            index.files[m[1]].family_entries[m[2]][m[3]] = name
        elif m := _RE_THUMBNAIL.fullmatch(name):
            index.files[m[1]].family_entries["thumbnails"][f"{m[2]}/{m[3]}/{m[4]}"] = name
        elif m := _RE_TOKENS.fullmatch(name):
            if m[2] == "tokens":
                index.files[m[1]].tokens = name
            else:
                index.files[m[1]].tokens_status = name
        elif name == _OBJECTS_HEADER:
            index.object_header = name
        elif m := _RE_OBJECT_CHUNK.fullmatch(name):
            index.object_chunks[int(m[1])] = name
        elif m := _RE_OBJECT_META.fullmatch(name):
            index.object_meta[m[1]] = name
        elif m := _RE_OBJECT_BINARY.fullmatch(name):
            index.object_binary[m[1]] = name
        else:
            index.unknown.append(name)
    return index


def _read_chunks(
    archive: Archive, header_path: str, chunks: dict[int, str], count: Any
) -> dict[str, Any]:
    """Merge chunk entries `0..count-1` into one map; missing or repeated keys fail."""
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise PenpotFormatError(f"Geçersiz parça sayısı ({count!r}): {header_path}")
    extra = sorted(i for i in chunks if i >= count)
    if extra:
        raise PenpotFormatError(
            f"{header_path} {count} parça bildiriyor ama {extra[0]} numaralı parça da var."
        )
    merged: dict[str, Any] = {}
    for i in range(count):
        if i not in chunks:
            raise PenpotFormatError(f"{header_path} için {i} numaralı parça eksik.")
        for key, value in archive.read_jsonl_pairs(chunks[i]):
            if key in merged:
                raise PenpotFormatError(f"'{key}' anahtarı parçalarda iki kez geçiyor: {chunks[i]}")
            merged[key] = value
    return merged


def _read_family(
    archive: Archive, entries: _FileEntries, family: str
) -> tuple[dict[str, Any], bool | None]:
    """Return the family map and whether it was packed (None when absent)."""
    header = entries.family_headers.get(family)
    per_entry = entries.family_entries.get(family, {})
    chunks = entries.family_chunks.get(family, {})
    if header is not None and per_entry:
        raise PenpotFormatError(
            f"'{family}' hem paketlenmiş ({header}) hem tek tek girdilerle geliyor."
        )
    if header is not None:
        payload = archive.read_json(header)
        if not isinstance(payload, dict):
            raise PenpotFormatError(f"Paketlenmiş koleksiyon bir nesne değil: {header}")
        if chunks or "chunks" in payload:
            members = {k: v for k, v in payload.items() if k != "chunks"}
            if members:
                raise PenpotFormatError(
                    f"Parçalı koleksiyon başlığında fazladan alan var: {header}"
                )
            return _read_chunks(archive, header, chunks, payload.get("chunks")), True
        return payload, True
    if chunks:
        raise PenpotFormatError(f"'{family}' parçaları var ama başlık girdisi yok.")
    if per_entry:
        return {key: archive.read_json(name) for key, name in per_entry.items()}, False
    return {}, None


def _read_page(
    archive: Archive,
    file_id: str,
    page_id: str,
    entries: _FileEntries,
    diagnostics: Diagnostics,
) -> tuple[Page, bool]:
    """Return the page and whether it used the compact structure."""
    page_path = entries.pages[page_id]
    raw = archive.read_json(page_path)
    if not isinstance(raw, dict):
        raise PenpotFormatError(f"Sayfa girdisi bir nesne değil: {page_path}")
    if raw.get("id") is not None and str(raw["id"]) != page_id:
        raise PenpotFormatError(f"Sayfa kimliği girdi adıyla uyuşmuyor: {page_path}")
    shape_entries = entries.shapes.get(page_id, {})
    chunks = entries.page_chunks.get(page_id, {})

    objects: dict[str, Any]
    if "chunks" in raw:
        if "objects" in raw or shape_entries:
            raise PenpotFormatError(f"Sayfa şekilleri hem parçalarda hem başka yerde: {page_path}")
        objects = _read_chunks(archive, page_path, chunks, raw["chunks"])
        compact = True
    elif chunks:
        raise PenpotFormatError(f"Sayfanın parçaları var ama sayısı bildirilmemiş: {page_path}")
    elif "objects" in raw:
        if shape_entries:
            raise PenpotFormatError(f"Sayfa şekilleri hem sayfada hem ayrı girdilerde: {page_path}")
        if not isinstance(raw["objects"], dict):
            raise PenpotFormatError(f"Sayfadaki 'objects' bir nesne değil: {page_path}")
        objects = raw["objects"]
        compact = True
    else:
        objects = {}
        for shape_id, name in shape_entries.items():
            data = archive.read_json(name)
            if not isinstance(data, dict):
                raise PenpotFormatError(f"Şekil girdisi bir nesne değil: {name}")
            if data.get("id") is not None and str(data["id"]) != shape_id:
                raise PenpotFormatError(f"Şekil kimliği girdi adıyla uyuşmuyor: {name}")
            objects[shape_id] = data
        compact = False

    shapes: dict[str, Shape] = {}
    for key, value in objects.items():
        if not isinstance(value, dict):
            raise PenpotFormatError(f"Şekil '{key}' bir nesne değil: {page_path}")
        shapes[key] = Shape(expand_shape(value, key, page_id))

    raw_options = raw.get("options")
    options: dict[str, Any] = raw_options if isinstance(raw_options, dict) else {}
    # Legacy pages keep flows and background under `options`; newer ones at the top.
    flows = raw["flows"] if "flows" in raw else options.get("flows", [])
    if isinstance(flows, dict):
        flows = list(flows.values())
    background = raw.get("background", options.get("background"))
    extra = {k: v for k, v in raw.items() if k not in _PAGE_KEYS}
    index = raw.get("index")
    page = Page(
        id=page_id,
        name=str(raw.get("name", "")),
        index=index if isinstance(index, int) and not isinstance(index, bool) else 0,
        shapes=shapes,
        flows=[f for f in flows if isinstance(f, dict)] if isinstance(flows, list) else [],
        background=None if background is None else str(background),
        extra=extra,
    )
    _check_tree(file_id, page, diagnostics)
    return page, compact


def _check_tree(file_id: str, page: Page, diagnostics: Diagnostics) -> None:
    where = f"sayfa '{page.name}'"
    root = page.root
    if not page.shapes:
        return
    if root is None:
        diagnostics.warn("page-no-root", "Sayfada kök şekil yok; sayfa boş sayıldı", where)
        return
    if root.type != "frame":
        raise PenpotFormatError(f"Sayfa '{page.name}' kök şekli frame değil (dosya {file_id}).")
    missing = Counter[str]()
    for shape in page.shapes.values():
        for child in shape.child_ids:
            if child not in page.shapes:
                missing[shape.name] += 1
    for parent_name, count in sorted(missing.items()):
        diagnostics.warn(
            "shape-child-missing",
            f"'{parent_name}' şeklinin {count} çocuğu pakette yok",
            where,
        )
    reachable = {s.id for s in page.walk()}
    orphans = [s for s in page.shapes.values() if s.id not in reachable]
    if orphans:
        names = ", ".join(sorted(f"'{s.name}'" for s in orphans)[:5])
        diagnostics.warn(
            "shape-orphan",
            f"{len(orphans)} şekil ağaçta bağlı değil, dönüştürülmeyecek (ör. {names})",
            where,
        )
    unknown = Counter(s.type for s in page.shapes.values() if s.type not in KNOWN_SHAPE_TYPES)
    for shape_type, count in sorted(unknown.items()):
        diagnostics.warn(
            "shape-type-unknown", f"Tanınmayan şekil tipi '{shape_type}' ({count} adet)", where
        )


def _read_file(
    archive: Archive,
    meta: dict[str, Any],
    entries: _FileEntries,
    diagnostics: Diagnostics,
) -> tuple[PenpotFile, set[bool]]:
    file_id = str(meta["id"])
    structures: set[bool] = set()
    data: dict[str, Any] = {}
    if entries.file is not None:
        loaded = archive.read_json(entries.file)
        data = loaded if isinstance(loaded, dict) else {}
    else:
        diagnostics.warn("file-entry-missing", f"files/{file_id}.json yok", f"dosya {file_id}")
    if not entries.pages:
        diagnostics.warn("file-no-pages", "Dosyada sayfa yok", f"dosya '{meta.get('name')}'")
    pages = []
    for page_id in entries.pages:
        page, compact = _read_page(archive, file_id, page_id, entries, diagnostics)
        pages.append(page)
        structures.add(compact)
    pages.sort(key=lambda p: (p.index, p.name, p.id))

    families: dict[str, dict[str, Any]] = {}
    for family in FAMILIES:
        content, packed = _read_family(archive, entries, family)
        families[family] = content
        if packed is not None:
            structures.add(packed)

    tokens = None
    location = f"dosya '{meta.get('name')}' tokens.json"
    if entries.tokens is not None:
        tokens = TokenLibrary.parse(archive.read_json(entries.tokens), diagnostics, location)
    tokens_status = archive.read_json(entries.tokens_status) if entries.tokens_status else None

    penpot_file = PenpotFile(
        id=file_id,
        name=str(meta.get("name", data.get("name", ""))),
        features=[str(f) for f in meta.get("features", []) if f not in LAYOUT_FEATURES],
        data=data,
        pages=pages,
        components=families["components"],
        colors=families["colors"],
        typographies=families["typographies"],
        media=families["media"],
        thumbnails=families["thumbnails"],
        tokens=tokens,
        tokens_status=tokens_status,
    )
    return penpot_file, structures


def _read_objects(archive: Archive, index: _Index) -> tuple[dict[str, StorageObject], bool | None]:
    if index.object_header is not None and index.object_meta:
        raise PenpotFormatError(
            "Depolama nesneleri hem objects.json hem tek tek girdilerle geliyor."
        )
    packed: bool | None = None
    metas: dict[str, Any] = {}
    if index.object_header is not None:
        payload = archive.read_json(index.object_header)
        if not isinstance(payload, dict):
            raise PenpotFormatError("objects.json bir nesne değil.")
        if index.object_chunks or "chunks" in payload:
            metas = _read_chunks(
                archive, index.object_header, index.object_chunks, payload.get("chunks")
            )
        else:
            metas = payload
        packed = True
    elif index.object_chunks:
        raise PenpotFormatError("objects/chunks var ama objects.json başlığı yok.")
    elif index.object_meta:
        metas = {key: archive.read_json(name) for key, name in index.object_meta.items()}
        packed = False
    objects: dict[str, StorageObject] = {}
    for key, meta in metas.items():
        if not isinstance(meta, dict):
            raise PenpotFormatError(f"Depolama nesnesi kaydı bir nesne değil: {key}")
        size = meta.get("size")
        objects[key] = StorageObject(
            id=key,
            content_type=str(meta.get("contentType", "")),
            size=size if isinstance(size, int) else None,
            entry=index.object_binary.get(key),
            meta=meta,
        )
    return objects, packed


def read_package(path: Path, limits: Limits | None = None) -> Package:
    """Read a .penpot file. Raises `PenpotFormatError` with an actionable Turkish message."""
    diagnostics = Diagnostics()
    with Archive(path, limits) as archive:
        if not archive.has("manifest.json"):
            raise PenpotFormatError(
                f"{path.name} içinde manifest.json yok; .penpot dışa aktarımı değil."
            )
        manifest = archive.read_json("manifest.json")
        if not isinstance(manifest, dict):
            raise PenpotFormatError("manifest.json bir nesne değil.")
        if manifest.get("type") != MANIFEST_TYPE:
            diagnostics.warn(
                "manifest-type",
                f"manifest.json tipi beklenmiyor: {manifest.get('type')!r} "
                f"(beklenen {MANIFEST_TYPE})",
            )
        version = manifest.get("version")
        if version not in SUPPORTED_VERSIONS:
            raise PenpotFormatError(
                f"Desteklenmeyen .penpot düzen sürümü: {version!r}. Desteklenenler: 1, 2, 3."
            )
        files_meta = manifest.get("files")
        if not isinstance(files_meta, list) or not all(
            isinstance(f, dict) and "id" in f for f in files_meta
        ):
            raise PenpotFormatError("manifest.json 'files' listesi eksik ya da bozuk.")

        index = _index_entries(archive.names)
        expected_compact = version in (2, 3)
        files: list[PenpotFile] = []
        structures: set[bool] = set()
        for meta in files_meta:
            entries = index.files.get(str(meta["id"]), _FileEntries())
            penpot_file, used = _read_file(archive, meta, entries, diagnostics)
            files.append(penpot_file)
            structures |= used
        objects, packed_objects = _read_objects(archive, index)
        if packed_objects is not None:
            structures.add(packed_objects)

        if structures and structures != {expected_compact}:
            found = "paketlenmiş" if expected_compact is False else "tek tek"
            diagnostics.warn(
                "layout-mismatch",
                f"manifest sürüm {version} diyor ama paket {found} girdiler de içeriyor; "
                "içerik olduğu gibi okundu",
            )
        listed = {str(f["id"]) for f in files_meta}
        for extra_id in sorted(set(index.files) - listed):
            diagnostics.warn(
                "file-not-in-manifest",
                f"manifest'te olmayan dosya girdileri yok sayıldı: {extra_id}",
            )
        for name in index.unknown:
            diagnostics.warn("entry-unknown", f"Tanınmayan paket girdisi okunmadı: {name}")
        missing_binaries = sorted(o.id for o in objects.values() if o.entry is None)
        for object_id in missing_binaries:
            diagnostics.warn(
                "object-binary-missing", f"Depolama nesnesinin dosyası yok: {object_id}"
            )

    relations = [
        (str(r[0]), str(r[1]))
        for r in manifest.get("relations", [])
        if isinstance(r, list) and len(r) == 2
    ]
    return Package(
        path=path,
        layout_version=int(version),
        manifest=manifest,
        files=files,
        relations=relations,
        objects=objects,
        diagnostics=diagnostics,
    )


__all__ = ["ROOT_ID", "read_package"]


def read_objects(package: Package, object_ids: list[str]) -> dict[str, bytes]:
    """Bytes of storage objects (images, thumbnails) by id; missing or unreadable ones are
    left out. The package is opened again with the same bounds as the first read."""
    wanted = [package.objects[i] for i in object_ids if i in package.objects]
    out: dict[str, bytes] = {}
    if not wanted:
        return out
    try:
        with Archive(package.path) as archive:
            for obj in wanted:
                if obj.entry and archive.has(obj.entry):
                    try:
                        out[obj.id] = archive.read_bytes(obj.entry)
                    except PenpotFormatError:
                        continue
    except PenpotFormatError:
        return out
    return out
