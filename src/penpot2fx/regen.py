"""What a regeneration means for hand-written code (SPEC 6).

Compares the previous lock file with the new generation:
- renamed layers (pinned to their old Java name until `--accept-renames`),
- elements and screens that left the design,
- generated identifiers that disappeared but are still used in `src/main/java`,
- user files that are no longer generated ("sahipsiz": never deleted).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from penpot2fx.analyzer.core import Rename
from penpot2fx.identifiers import constant_case

_TOKEN = re.compile(r"[A-Za-z_$][\w$]*")
# comments and string/char literals; blanked (newlines kept) so that line numbers hold
_NOT_CODE = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.DOTALL)


def code_only(text: str) -> str:
    """Java source with comments and literals blanked out; line numbers are kept."""
    return _NOT_CODE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


MAX_USAGES = 200  # beyond this the report only counts


@dataclass(frozen=True, slots=True)
class Usage:
    path: str  # relative to the project
    line: int
    name: str
    suggestion: str | None = None


@dataclass
class Regeneration:
    renames: list[Rename] = field(default_factory=list)
    accepted: bool = False
    removed: list[str] = field(default_factory=list)  # "Login" or "Login.forgotPassword"
    usages: list[Usage] = field(default_factory=list)
    orphans: list[str] = field(default_factory=list)

    @property
    def vanished(self) -> list[str]:
        """Names still used by hand-written code; kept in the lock until fixed."""
        return sorted({u.name for u in self.usages})

    @property
    def empty(self) -> bool:
        return not (self.renames or self.removed or self.usages or self.orphans)

    def render_text(self, *, dry_run: bool = False) -> list[str]:
        lines: list[str] = []
        if self.renames:
            done = "uygulanacak" if dry_run else "uygulandı"
            state = done if self.accepted else "bekliyor (--accept-renames)"
            lines.append(f"Yeniden adlandırma {state}:")
            lines += [f"  {r.old} → {r.new}  [{r.location}]" for r in self.renames]
        if self.removed:
            lines.append(
                "Tasarımdan çıkanlar (üretilen kodu kaldırıldı): " + ", ".join(self.removed)
            )
        if self.usages:
            lines.append("Elle yazılmış kodda artık üretilmeyen adlar (derleme hatası verecek):")
            for u in self.usages[:20]:
                hint = f" → {u.suggestion}" if u.suggestion else ""
                lines.append(f"  {u.path}:{u.line}: {u.name}{hint}")
            if len(self.usages) > 20:
                lines.append(f"  ... ve {len(self.usages) - 20} yer daha (raporda)")
        if self.orphans:
            lines.append("Sahipsiz kullanıcı dosyaları (silinmedi; taşıyın ya da silin):")
            lines += [f"  {path}" for path in self.orphans]
        return lines

    def render_markdown(self) -> list[str]:
        if self.empty:
            return []
        out = ["## Yeniden üretim", ""]
        if self.renames:
            if self.accepted:
                out.append("Yeniden adlandırmalar **uygulandı**:")
            else:
                out.append(
                    "Katman adları değişti; Java adları **eski hâliyle tutuldu**. Uygulamak için "
                    "`p2fx generate ... --accept-renames` "
                    "(etkisi: `p2fx diff ... --accept-renames`)."
                )
            out.append("")
            out += [f"- `{r.old}` → `{r.new}` ({r.role.value}, {r.location})" for r in self.renames]
            out.append("")
        if self.removed:
            out.append("Tasarımdan çıkanlar; üretilen kodları kaldırıldı:")
            out.append("")
            out += [f"- `{name}`" for name in self.removed]
            out.append("")
        if self.usages:
            out.append(
                "Elle yazılmış kodda artık üretilmeyen adlar. Bu satırlar derleme hatası verir "
                "(`@Override` metodu dahil); bu beklenen davranıştır:"
            )
            out.append("")
            for u in self.usages[:MAX_USAGES]:
                hint = f" → `{u.suggestion}`" if u.suggestion else ""
                out.append(f"- `{u.path}:{u.line}`: `{u.name}`{hint}")
            if len(self.usages) > MAX_USAGES:
                out.append(f"- ... ve {len(self.usages) - MAX_USAGES} yer daha")
            out.append("")
        if self.orphans:
            out.append(
                "Sahipsiz kullanıcı dosyaları: artık üretilmiyor, silinmedi. İçlerindeki kodu "
                "taşıyıp silin; yoksa derleme hata verir:"
            )
            out.append("")
            out += [f"- `{path}`" for path in self.orphans]
            out.append("")
        return out


def pins_from_lock(lock: dict[str, Any] | None) -> dict[str, str]:
    """ "page id/shape id" -> Java name (screen name or the node's own name)."""
    if not lock or not isinstance(lock.get("ids"), dict):
        return {}
    return {
        str(key): str(value).rsplit(".", 1)[-1]
        for key, value in lock["ids"].items()
        if isinstance(value, str)
    }


def aliases_from_lock(lock: dict[str, Any] | None) -> dict[str, str]:
    """Accepted renames p2fx.yaml still used last time: "page/shape" -> old name."""
    pairs = (item.split("=", 1) for item in _str_list(lock, "aliases") if "=" in item)
    return {key: old for key, old in pairs}


def _str_list(lock: dict[str, Any] | None, key: str) -> list[str]:
    value = (lock or {}).get(key)
    return [str(v) for v in value] if isinstance(value, list) else []


def user_java_files(out: Path) -> list[Path]:
    """Hand-written Java of every module (`<module>/src/main/java`, `src/test/java`)."""
    if not out.is_dir():
        return []
    found: list[Path] = []
    for module in sorted(p for p in out.iterdir() if p.is_dir() and not p.name.startswith(".")):
        for kind in ("main", "test"):
            root = module / "src" / kind / "java"
            if root.is_dir() and not root.is_symlink():
                found += sorted(
                    p for p in root.rglob("*.java") if p.is_file() and not p.is_symlink()
                )
    return found


def _rename_pairs(renames: list[Rename]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for r in renames:
        pairs.append((r.old, r.new))
        if r.screen:
            pairs.append((constant_case(r.old), constant_case(r.new)))
        else:
            pairs.append((r.old[:1].upper() + r.old[1:], r.new[:1].upper() + r.new[1:]))
    return pairs


def _suggest(name: str, pairs: list[tuple[str, str]], names: set[str]) -> str | None:
    for old, new in pairs:
        if old and old in name:
            candidate = name.replace(old, new)
            if candidate in names:
                return candidate
    return None


def compare(
    lock: dict[str, Any] | None,
    out: Path,
    *,
    ids: dict[str, str],
    names: set[str],
    user_files: set[str],
    renames: list[Rename],
    accepted: bool,
) -> Regeneration:
    result = Regeneration(renames=list(renames), accepted=accepted)
    if lock is None:
        return result
    raw_ids = lock.get("ids")
    old_ids: dict[str, Any] = raw_ids if isinstance(raw_ids, dict) else {}
    gone = sorted({str(v) for k, v in old_ids.items() if k not in ids})
    gone_screens = {g for g in gone if "." not in g}
    result.removed = [g for g in gone if "." not in g or g.split(".", 1)[0] not in gone_screens]

    vanished = (set(_str_list(lock, "names")) | set(_str_list(lock, "vanished"))) - names
    if vanished:
        pairs = _rename_pairs(renames) if accepted else []
        for path in user_java_files(out):
            relative = path.relative_to(out).as_posix()
            text = code_only(path.read_text(encoding="utf-8", errors="replace"))
            for number, line in enumerate(text.splitlines(), start=1):
                for token in dict.fromkeys(_TOKEN.findall(line)):
                    if token in vanished:
                        result.usages.append(
                            Usage(relative, number, token, _suggest(token, pairs, names))
                        )

    result.orphans = [
        path
        for path in sorted(set(_str_list(lock, "user_files")) - user_files)
        if (out / path).is_file()
    ]

    return result
