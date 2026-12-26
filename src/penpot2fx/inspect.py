"""`p2fx inspect`: a deterministic, human readable summary of a package (SPEC 7)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from penpot2fx.diagnostics import Diagnostics
from penpot2fx.model import Package, PenpotFile

LAYOUT_NAMES = {
    1: "sürüm 1 (şekil başına JSON)",
    2: "sürüm 2 (JSONL parçalar)",
    3: "sürüm 3 (zstd parçalar)",
}


@dataclass
class FileSummary:
    shape_types: Counter[str] = field(default_factory=Counter)
    layouts: Counter[str] = field(default_factory=Counter)
    interactions: Counter[str] = field(default_factory=Counter)
    fonts: dict[str, set[str]] = field(default_factory=dict)
    image_fills: int = 0
    component_instances: int = 0


def iter_text_nodes(content: Any) -> Iterator[dict[str, Any]]:
    """All nodes of a text `content` tree (root > paragraph-set > paragraph > leaves)."""
    if isinstance(content, dict):
        yield content
        for child in content.get("children", []) or []:
            yield from iter_text_nodes(child)


def summarize_file(penpot_file: PenpotFile) -> FileSummary:
    summary = FileSummary()
    for page in penpot_file.pages:
        for shape in page.shapes.values():
            summary.shape_types[shape.type] += 1
            if shape.type == "frame" and shape.layout:
                summary.layouts[shape.layout] += 1
            for interaction in shape.interactions:
                summary.interactions[str(interaction.get("actionType", "?"))] += 1
            if any(
                "fillImage" in fill for fill in shape.get("fills", []) if isinstance(fill, dict)
            ):
                summary.image_fills += 1
            if shape.get("componentId") and not shape.get("mainInstance"):
                summary.component_instances += 1
            if shape.type == "text":
                for node in iter_text_nodes(shape.get("content")):
                    family = node.get("fontFamily")
                    if family:
                        weights = summary.fonts.setdefault(str(family), set())
                        weight = node.get("fontWeight")
                        if weight is not None:
                            weights.add(str(weight))
    for typography in penpot_file.typographies.values():
        family = typography.get("fontFamily")
        if family:
            summary.fonts.setdefault(str(family), set()).add(
                str(typography.get("fontWeight", "400"))
            )
    return summary


def _counter_text(counter: Counter[str]) -> str:
    return ", ".join(f"{k} {v}" for k, v in sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])))


def render_inspect(package: Package, main_id: str | None) -> str:
    lines: list[str] = [
        f"Paket: {package.path.name}",
        f"Düzen: {LAYOUT_NAMES.get(package.layout_version, str(package.layout_version))}",
        f"Üreten: {package.manifest.get('generatedBy', '?')}",
        f"Dosya sayısı: {len(package.files)}"
        + (f", kitaplık bağı: {len(package.relations)}" if package.relations else ""),
        f"Depolama nesnesi: {len(package.objects)}",
    ]
    for penpot_file in package.files:
        lines.append("")
        marker = " [ana dosya]" if penpot_file.id == main_id else ""
        if penpot_file.id in package.library_ids:
            marker += " [kitaplık]"
        lines.append(f"Dosya: {penpot_file.name} ({penpot_file.id}){marker}")
        if penpot_file.features:
            lines.append(f"  Özellikler: {', '.join(sorted(penpot_file.features))}")
        summary = summarize_file(penpot_file)
        lines.append(f"  Şekil: {penpot_file.shape_count} ({_counter_text(summary.shape_types)})")
        lines.append(f"  Sayfalar ({len(penpot_file.pages)}):")
        for number, page in enumerate(penpot_file.pages, start=1):
            boards = page.top_level_boards()
            lines.append(
                f"    {number}. {page.name}: {len(page.shapes)} şekil, "
                f"{len(boards)} üst düzey board"
            )
            for board in boards:
                rect = board.selrect
                lines.append(f"       - {board.name} ({rect['width']:g}x{rect['height']:g})")
        deleted = sum(1 for c in penpot_file.components.values() if c.get("deleted"))
        variants = sum(1 for c in penpot_file.components.values() if c.get("variantId"))
        lines.append(
            f"  Bileşen: {len(penpot_file.components)}"
            f" (silinmiş {deleted}, varyant {variants}), "
            f"örnek kullanım: {summary.component_instances}"
        )
        lines.append(
            f"  Renk: {len(penpot_file.colors)}, tipografi: {len(penpot_file.typographies)}, "
            f"medya: {len(penpot_file.media)}, görsel dolgu: {summary.image_fills}, "
            f"küçük resim: {len(penpot_file.thumbnails)}"
        )
        lines.append(f"  Yerleşim: {_counter_text(summary.layouts) or 'yok'}")
        lines.append(f"  Etkileşim: {_counter_text(summary.interactions) or 'yok'}")
        if penpot_file.tokens is not None:
            tokens = penpot_file.tokens
            lines.append(
                f"  Token: {tokens.token_count} token, {len(tokens.sets)} set, "
                f"{len(tokens.themes)} tema; etkin setler: {', '.join(tokens.active_sets) or 'yok'}"
            )
            resolve_diagnostics = Diagnostics()
            resolved = tokens.resolve_active(resolve_diagnostics)
            lines.append(
                f"  Etkin token: {len(resolved)} çözüldü, {len(resolve_diagnostics)} çözülemedi"
            )
        else:
            lines.append("  Token: yok")
        if summary.fonts:
            lines.append("  Fontlar (paketle gelmez; fonts/ klasörüne konmalı):")
            for family in sorted(summary.fonts):
                weights = ", ".join(sorted(summary.fonts[family], key=lambda w: (len(w), w)))
                lines.append(f"    - {family}: {weights}")
    if len(package.diagnostics):
        lines.append("")
        lines.append(f"Uyarılar ({len(package.diagnostics)}):")
        lines.extend(f"  - {d.render()}" for d in package.diagnostics)
    return "\n".join(lines) + "\n"
