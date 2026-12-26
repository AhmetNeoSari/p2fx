"""Bounded, read-only access to the ZIP container of a .penpot package (SPEC 8).

Never extracts to disk. Rejects path traversal, duplicate names, oversized entries and
zip bombs. Entries ending in `.json.<codec>` are decompressed by their suffix, the way
Penpot's importer does it; an unknown codec is an explicit error naming the entry.
"""

from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import IO, Any, Self

import zstandard

from penpot2fx.errors import PenpotFormatError

LEGACY_BINARY_MAGIC = bytes.fromhex("010b1a865063")
ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06")
ZSTD_MAX_WINDOW = 1 << 25  # same window Penpot's writer uses (2^25 bytes)
_CODEC_RE = re.compile(r"\.json\.([^/.]+)$")
_READ_BLOCK = 1 << 20


@dataclass(frozen=True, slots=True)
class Limits:
    max_entries: int = 500_000
    max_text_entry: int = 32 * 1024 * 1024
    max_text_total: int = 1024 * 1024 * 1024
    max_binary_entry: int = 100 * 1024 * 1024


def _read_capped(stream: IO[bytes], cap: int, name: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        block = stream.read(_READ_BLOCK)
        if not block:
            break
        total += len(block)
        if total > cap:
            raise PenpotFormatError(
                f"Paket girdisi izin verilen boyutu ({cap} bayt) aşıyor: {name}"
            )
        chunks.append(block)
    return b"".join(chunks)


def _check_name(name: str) -> None:
    parts = name.split("/")
    if (
        name.startswith("/")
        or "\\" in name
        or "\x00" in name
        or ".." in parts
        or re.match(r"^[A-Za-z]:", name)
    ):
        raise PenpotFormatError(f"Pakette güvensiz dosya yolu var: {name!r}")


class Archive:
    """A .penpot ZIP opened for bounded reads."""

    def __init__(self, path: Path, limits: Limits | None = None) -> None:
        self.path = path
        self.limits = limits or Limits()
        self._text_total = 0
        try:
            with path.open("rb") as fh:
                head = fh.read(8)
        except FileNotFoundError:
            raise PenpotFormatError(f"Dosya bulunamadı: {path}") from None
        except IsADirectoryError:
            raise PenpotFormatError(f"Bu bir klasör, .penpot dosyası değil: {path}") from None
        if head.startswith(LEGACY_BINARY_MAGIC):
            raise PenpotFormatError(
                f"{path.name} eski ikili .penpot biçiminde ve desteklenmiyor. "
                "Dosyayı Penpot'a yeniden içe aktarıp yeni biçimde dışa aktarın."
            )
        if not head.startswith(ZIP_MAGICS):
            raise PenpotFormatError(f"{path.name} geçerli bir .penpot (ZIP) dosyası değil.")
        try:
            self._zip = zipfile.ZipFile(path)
        except zipfile.BadZipFile as exc:
            raise PenpotFormatError(f"{path.name} bozuk bir ZIP dosyası: {exc}") from None
        infos = self._zip.infolist()
        if len(infos) > self.limits.max_entries:
            self._zip.close()
            raise PenpotFormatError(
                f"Pakette çok fazla girdi var ({len(infos)} > {self.limits.max_entries})."
            )
        self._infos: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            _check_name(info.filename)
            if info.is_dir():
                continue
            if info.filename in self._infos:
                self._zip.close()
                raise PenpotFormatError(f"Pakette aynı adla iki girdi var: {info.filename}")
            self._infos[info.filename] = info

    # -- context management -------------------------------------------------------------

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._zip.close()

    # -- queries ------------------------------------------------------------------------

    @property
    def names(self) -> list[str]:
        """Entry names in archive order (directories excluded)."""
        return list(self._infos)

    def has(self, name: str) -> bool:
        return name in self._infos

    def _info(self, name: str) -> zipfile.ZipInfo:
        try:
            return self._infos[name]
        except KeyError:
            raise PenpotFormatError(f"Pakette beklenen girdi yok: {name}") from None

    # -- reads --------------------------------------------------------------------------

    def read_bytes(self, name: str) -> bytes:
        info = self._info(name)
        cap = self.limits.max_binary_entry
        if info.file_size > cap:
            raise PenpotFormatError(f"Paket girdisi izin verilen boyutu aşıyor: {name}")
        with self._zip.open(info) as fh:
            return _read_capped(fh, cap, name)

    def read_text(self, name: str) -> str:
        info = self._info(name)
        cap = self.limits.max_text_entry
        codec_match = _CODEC_RE.search(name)
        try:
            with self._zip.open(info) as fh:
                if codec_match is None:
                    if info.file_size > cap:
                        raise PenpotFormatError(
                            f"Paket girdisi izin verilen boyutu ({cap} bayt) aşıyor: {name}"
                        )
                    raw = _read_capped(fh, cap, name)
                elif codec_match.group(1) == "zstd":
                    dctx = zstandard.ZstdDecompressor(max_window_size=ZSTD_MAX_WINDOW)
                    with dctx.stream_reader(fh, read_across_frames=True) as reader:
                        raw = _read_capped(reader, cap, name)
                else:
                    raise PenpotFormatError(
                        f"Tanınmayan sıkıştırma biçimi '{codec_match.group(1)}': {name}. "
                        "Desteklenen: zstd."
                    )
        except zstandard.ZstdError as exc:
            raise PenpotFormatError(f"zstd çözülemedi: {name}: {exc}") from None
        except zipfile.BadZipFile as exc:
            raise PenpotFormatError(f"ZIP girdisi okunamadı: {name}: {exc}") from None
        self._text_total += len(raw)
        if self._text_total > self.limits.max_text_total:
            raise PenpotFormatError("Paketteki metin girdilerinin toplam boyutu sınırı aşıyor.")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            raise PenpotFormatError(f"Girdi UTF-8 değil: {name}") from None

    def read_json(self, name: str) -> Any:
        text = self.read_text(name)
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise PenpotFormatError(f"Geçersiz JSON: {name}: {exc}") from None

    def read_jsonl_pairs(self, name: str) -> list[tuple[str, Any]]:
        """Read a chunk entry: one `[key, value]` JSON array per line."""
        pairs: list[tuple[str, Any]] = []
        for lineno, line in enumerate(self.read_text(name).splitlines(), start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise PenpotFormatError(f"Geçersiz JSON satırı: {name}:{lineno}: {exc}") from None
            if not (isinstance(item, list) and len(item) == 2 and isinstance(item[0], str)):
                raise PenpotFormatError(
                    f"Parça satırı [anahtar, değer] biçiminde değil: {name}:{lineno}"
                )
            pairs.append((item[0], item[1]))
        return pairs
