"""Safe ZIP access: legacy files, traversal, limits, codecs (SPEC 2.1, 8)."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import pytest
import zstandard

from penpot2fx.errors import PenpotFormatError
from penpot2fx.reader import Archive, Limits, read_package
from penpot_factory import build_kitchen_sink, convert_v1


def _zip(path: Path, entries: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return path


def test_legacy_binary_format_is_rejected_with_advice(tmp_path: Path) -> None:
    legacy = tmp_path / "old.penpot"
    legacy.write_bytes(bytes.fromhex("010b1a865063") + b"\x00" * 64)
    with pytest.raises(PenpotFormatError, match="yeniden içe aktarıp"):
        read_package(legacy)


def test_not_a_zip(tmp_path: Path) -> None:
    junk = tmp_path / "junk.penpot"
    junk.write_text("hello", encoding="utf-8")
    with pytest.raises(PenpotFormatError, match="ZIP"):
        read_package(junk)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(PenpotFormatError, match="bulunamadı"):
        read_package(tmp_path / "nope.penpot")


@pytest.mark.parametrize(
    "name", ["../evil.json", "/abs.json", "a/../../b.json", "C:/win.json", "a\\b.json"]
)
def test_unsafe_names_are_rejected(tmp_path: Path, name: str) -> None:
    path = _zip(tmp_path / "evil.penpot", {"manifest.json": b"{}", name: b"{}"})
    with pytest.raises(PenpotFormatError, match="güvensiz"):
        Archive(path)


def test_duplicate_names_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "dup.penpot"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("manifest.json", b"{}")
        with pytest.warns(UserWarning, match="Duplicate"):
            z.writestr("manifest.json", b"{}")
    with pytest.raises(PenpotFormatError, match="aynı adla"):
        Archive(path)


def test_entry_size_limit_counts_decompressed_bytes(tmp_path: Path) -> None:
    bomb = json.dumps({"x": "a" * 10_000}).encode()
    path = _zip(tmp_path / "bomb.penpot", {"manifest.json": bomb})
    with (
        Archive(path, Limits(max_text_entry=1000)) as archive,
        pytest.raises(PenpotFormatError, match="boyut"),
    ):
        archive.read_text("manifest.json")


def test_zstd_entry_size_limit(tmp_path: Path) -> None:
    payload = zstandard.ZstdCompressor().compress(b"a" * 10_000)
    path = _zip(tmp_path / "z.penpot", {"files/x/chunks/0.json.zstd": payload})
    with (
        Archive(path, Limits(max_text_entry=1000)) as archive,
        pytest.raises(PenpotFormatError, match="boyut"),
    ):
        archive.read_text("files/x/chunks/0.json.zstd")


def test_entry_count_limit(tmp_path: Path) -> None:
    path = _zip(tmp_path / "many.penpot", {f"e{i}.json": b"{}" for i in range(20)})
    with pytest.raises(PenpotFormatError, match="çok fazla"):
        Archive(path, Limits(max_entries=10))


def test_unknown_codec_names_the_entry(tmp_path: Path) -> None:
    v1 = build_kitchen_sink().write_v1(tmp_path / "v1.penpot")
    v2 = tmp_path / "v2.penpot"
    convert_v1(v1, v2, 2, budget=600)
    renamed = tmp_path / "br.penpot"
    with zipfile.ZipFile(v2) as src, zipfile.ZipFile(renamed, "w") as dst:
        for info in src.infolist():
            name = info.filename
            if name.endswith("/chunks/0.json") and "/pages/" in name:
                name += ".br"
            dst.writestr(name, src.read(info.filename))
    with pytest.raises(PenpotFormatError, match=r"Tanınmayan sıkıştırma biçimi 'br'") as exc:
        read_package(renamed)
    assert re.search(r"files/\S+/chunks/0\.json\.br", str(exc.value))


def test_unsupported_manifest_version(tmp_path: Path) -> None:
    manifest = {"type": "penpot/export-files", "version": 9, "files": []}
    path = _zip(tmp_path / "v9.penpot", {"manifest.json": json.dumps(manifest).encode()})
    with pytest.raises(PenpotFormatError, match=r"Desteklenmeyen \.penpot düzen sürümü: 9"):
        read_package(path)


def test_missing_chunk_is_an_error(tmp_path: Path) -> None:
    v1 = build_kitchen_sink().write_v1(tmp_path / "v1.penpot")
    v2 = tmp_path / "v2.penpot"
    convert_v1(v1, v2, 2, budget=600)
    broken = tmp_path / "broken.penpot"
    with zipfile.ZipFile(v2) as src, zipfile.ZipFile(broken, "w") as dst:
        for info in src.infolist():
            if "/pages/" in info.filename and info.filename.endswith("/chunks/1.json"):
                continue
            dst.writestr(info.filename, src.read(info.filename))
    with pytest.raises(PenpotFormatError, match="1 numaralı parça eksik"):
        read_package(broken)


def test_unknown_entries_are_reported_not_skipped(tmp_path: Path) -> None:
    v1 = build_kitchen_sink().write_v1(tmp_path / "v1.penpot")
    extra = tmp_path / "extra.penpot"
    with zipfile.ZipFile(v1) as src, zipfile.ZipFile(extra, "w") as dst:
        for info in src.infolist():
            dst.writestr(info.filename, src.read(info.filename))
        dst.writestr("files/whatever/plugin-data.json", b"{}")
    package = read_package(extra)
    assert package.diagnostics.codes()["entry-unknown"] == 1
