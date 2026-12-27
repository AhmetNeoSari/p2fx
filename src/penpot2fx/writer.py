"""Writes a generated project as one unit (SPEC 4.2, 6; CLAUDE.md rule 3).

- Generated files are rewritten; a generated file changed by hand (its hash differs from the
  lock) stops the run unless `force`.
- User files are written only when missing, even with `force`.
- Everything is first written to `.p2fx/tmp/`, then moved into place. If moving fails, the
  files already replaced are restored from backups.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from penpot2fx import __version__
from penpot2fx.errors import P2fxError
from penpot2fx.generators.files import OutputFile, Owner

LOCK: Final = ".p2fx/lock.json"
TMP: Final = ".p2fx/tmp"
LOCK_FORMAT: Final = 1
# A folder holding only these is still "new": write p2fx.yaml (and put font files in the
# default fonts/ folder beside it) first, then generate.
ALLOWED_IN_NEW: Final = frozenset({"p2fx.yaml", "fonts", ".git"})


class WriteError(P2fxError):
    pass


def sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass
class WritePlan:
    out: Path
    write: list[OutputFile] = field(default_factory=list)  # new or changed
    unchanged: list[str] = field(default_factory=list)
    user_kept: list[str] = field(default_factory=list)  # user files that already exist
    delete: list[str] = field(default_factory=list)  # generated files no longer produced
    modified: list[str] = field(default_factory=list)  # generated files changed by hand
    lock: dict[str, Any] = field(default_factory=dict)

    @property
    def changes(self) -> int:
        return len(self.write) + len(self.delete)


def read_lock(out: Path) -> dict[str, Any] | None:
    path = out / LOCK
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WriteError(f"{LOCK} okunamadı: {exc}") from None
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise WriteError(f"{LOCK} beklenen biçimde değil")
    return data


def _target(out: Path, relative: str) -> Path:
    if relative.startswith("/") or ".." in Path(relative).parts:
        raise WriteError(f"geçersiz çıktı yolu: {relative}")
    target = out / relative
    root = out.resolve()
    parent = target.parent
    while not parent.exists() and parent != out:
        parent = parent.parent
    if not parent.resolve().is_relative_to(root):
        raise WriteError(f"çıktı yolu proje klasörünün dışına çıkıyor (bağlantı?): {relative}")
    return target


def plan(
    out: Path,
    files: list[OutputFile],
    ids: dict[str, str],
    *,
    force: bool = False,
    extra: dict[str, Any] | None = None,
) -> WritePlan:
    """`extra` adds keys to the lock (names, user_files, vanished: see regen; verify)."""
    result = WritePlan(out)
    if out.exists() and not out.is_dir():
        raise WriteError(f"çıktı yolu bir klasör değil: {out}")
    lock = read_lock(out) if out.exists() else None
    foreign = (
        [e.name for e in out.iterdir() if e.name not in ALLOWED_IN_NEW] if out.exists() else []
    )
    if lock is None and foreign and not force:
        raise WriteError(
            f"'{out}' boş değil ve bir penpot2fx projesi değil ({LOCK} yok). Boş bir klasör "
            "verin ya da --force ile mevcut dosyaların üzerine yazmayı kabul edin "
            "(kullanıcı dosyalarına yine dokunulmaz)."
        )
    old_files: dict[str, str] = dict(lock["files"]) if lock else {}
    offered = set(lock.get("user_files", [])) if lock else set()
    new_hashes: dict[str, str] = {}
    for item in files:
        target = _target(out, item.path)
        digest = sha256(item.data)
        if item.owner in (Owner.USER, Owner.EXAMPLE):
            if target.exists():
                result.user_kept.append(item.path)
            elif item.owner is Owner.EXAMPLE and item.path in offered:
                result.user_kept.append(item.path)  # the user deleted the example: keep it so
            else:
                result.write.append(item)
            continue
        new_hashes[item.path] = digest
        if not target.exists():
            result.write.append(item)
            continue
        current = sha256(target.read_bytes())
        if current == digest:
            result.unchanged.append(item.path)
            continue
        if old_files.get(item.path) != current and not force:
            result.modified.append(item.path)
        result.write.append(item)
    for path, digest in sorted(old_files.items()):
        if path in new_hashes:
            continue
        target = _target(out, path)
        if not target.exists():
            continue
        if sha256(target.read_bytes()) != digest and not force:
            result.modified.append(path)
        result.delete.append(path)
    result.lock = {
        "format": LOCK_FORMAT,
        "generator": f"penpot2fx {__version__}",
        "files": dict(sorted(new_hashes.items())),
        "ids": dict(sorted(ids.items())),
        **{
            key: sorted(value) if isinstance(value, list | set) else value
            for key, value in sorted((extra or {}).items())
        },
    }
    return result


def lock_bytes(lock: dict[str, Any]) -> bytes:
    return (json.dumps(lock, indent=2, ensure_ascii=False, sort_keys=False) + "\n").encode("utf-8")


def apply(result: WritePlan) -> None:
    """Carry out a plan; refuses when generated files were changed by hand."""
    if result.modified:
        listing = "\n  ".join(result.modified)
        raise WriteError(
            "Üretilmiş dosyalar elle değiştirilmiş; hiçbir şey yazılmadı:\n  "
            f"{listing}\nDeğişikliği elle yazılan dosyaya taşıyın ya da --force ile ezin."
        )
    out = result.out
    lock_target = out / LOCK
    new_lock = lock_bytes(result.lock)
    if (
        not result.write
        and not result.delete
        and lock_target.is_file()
        and lock_target.read_bytes() == new_lock
    ):
        return  # nothing changed: not even a timestamp moves
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / TMP
    if tmp.exists():
        shutil.rmtree(tmp)
    staged_root = tmp / "new"
    backup_root = tmp / "backup"
    entries: list[tuple[Path, Path]] = []
    for item in result.write:
        staged = staged_root / item.path
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(item.data)
        entries.append((staged, out / item.path))
    lock_staged = staged_root / LOCK
    lock_staged.parent.mkdir(parents=True, exist_ok=True)
    lock_staged.write_bytes(new_lock)
    entries.append((lock_staged, out / LOCK))

    done: list[tuple[Path, Path | None]] = []  # (target, backup or None if it was new)
    try:
        for staged, target in entries:
            backup = None
            if target.exists():
                backup = backup_root / target.relative_to(out)
                backup.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, backup)
            target.parent.mkdir(parents=True, exist_ok=True)
            done.append((target, backup))
            os.replace(staged, target)
        for path in result.delete:
            target = out / path
            backup = backup_root / path
            backup.parent.mkdir(parents=True, exist_ok=True)
            os.replace(target, backup)
            done.append((target, backup))
    except OSError as exc:
        for target, backup in reversed(done):
            with contextlib.suppress(OSError):
                if backup is not None:
                    os.replace(backup, target)
                elif target.exists():
                    target.unlink()
        shutil.rmtree(tmp, ignore_errors=True)
        raise WriteError(f"yazma yarıda kaldı, eski hâline döndürüldü: {exc}") from None
    for path in result.delete:
        _remove_empty_parents(out, (out / path).parent)
    shutil.rmtree(tmp, ignore_errors=True)


def _remove_empty_parents(out: Path, directory: Path) -> None:
    while directory != out and directory.is_dir() and not any(directory.iterdir()):
        directory.rmdir()
        directory = directory.parent
