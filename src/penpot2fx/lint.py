"""`p2fx lint`: design problems with fixes, as text or as a prompt for the Penpot model."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Final

from penpot2fx.analyzer import Analysis
from penpot2fx.diagnostics import Diagnostic, Diagnostics, Severity
from penpot2fx.inspect import iter_text_nodes
from penpot2fx.model import Page, Shape
from penpot2fx.naming import CONTAINER_ROLES, near_miss, parse_name

DEFAULT_NAME_RE: Final = re.compile(
    r"^(Rectangle|Ellipse|Board|Group|Path|Text|Image|Bool|Union|Difference|Intersection|"
    r"Exclude|Flatten|Component|Svg|Line|Curve|Mask)( \d+)?$"
)
_SEVERITY_ORDER: Final = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


def _inside(inner: dict[str, float], outer: dict[str, float]) -> bool:
    return (
        inner["x"] >= outer["x"] - 0.5
        and inner["y"] >= outer["y"] - 0.5
        and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + 0.5
        and inner["y"] + inner["height"] <= outer["y"] + outer["height"] + 0.5
    )


def design_checks(analysis: Analysis) -> Diagnostics:
    """Checks that look at the whole design, beyond what the analyzer needs."""
    out = Diagnostics()
    assignments = analysis.assignments
    for page in analysis.penpot_file.pages:
        for shape in page.walk():
            if shape.is_root:
                continue
            _check_name(out, page, shape)
            if (
                shape.interactions
                and (page.id, shape.id) not in assignments
                and DEFAULT_NAME_RE.match(shape.name)
            ):
                out.warn(
                    "default-name",
                    f"'{shape.name}' etkileşimli ama varsayılan adı taşıyor",
                    page.describe(shape),
                    hint="öğeye 'rol:kimlik' biçiminde bir ad verin (örnek: button:save)",
                    shape_id=shape.id,
                    penpot=True,
                )
    for page, board in analysis.screen_shapes.values():
        _check_screen(out, analysis, page, board)
    return out


def _check_name(out: Diagnostics, page: Page, shape: Shape) -> None:
    parsed = parse_name(shape.name)
    if parsed and parsed.slash_form:
        out.info(
            "slash-name",
            f"'{shape.name}' '/' ile yazılmış; Penpot bu adı değiştirebilir",
            page.describe(shape),
            hint=f"'{parsed.role.value}:{parsed.ident}' yazın",
            shape_id=shape.id,
            penpot=True,
        )
        return
    if shape.type == "text" and _text_equals_name(shape):
        return  # Penpot names text after its content: "Colophon: Font: Poppins" is normal
    miss = near_miss(shape.name)
    if miss is None:
        return
    written = re.split(r"\s*[:/]", shape.name.strip(), maxsplit=1)[0].lower()
    exact_role = miss.suggestion.split(":", 1)[0] == written
    if ":" not in shape.name:
        # '/' is Penpot's component path separator ("Inputs / search"): only an exact role
        # name is worth a hint, and only as information.
        if exact_role:
            out.info(
                "name-near-miss",
                miss.message,
                page.describe(shape),
                hint=f"bir kontrolse adı '{miss.suggestion}' yapın",
                shape_id=shape.id,
                penpot=True,
            )
        return
    out.warn(
        "name-near-miss",
        miss.message,
        page.describe(shape),
        hint=f"adı '{miss.suggestion}' yapın",
        shape_id=shape.id,
        penpot=True,
    )


def _text_equals_name(shape: Shape) -> bool:
    content = "".join(str(n.get("text", "")) for n in iter_text_nodes(shape.get("content")))
    return " ".join(content.split()) == " ".join(shape.name.split())


def _check_screen(out: Diagnostics, analysis: Analysis, page: Page, board: Shape) -> None:
    assignments = analysis.assignments
    no_layout: list[Shape] = []
    for shape in page.walk(board):
        children = page.children(shape)
        if shape.type == "frame" and children and shape.layout is None:
            role = assignments.get((page.id, shape.id))
            if role is None or role.role in CONTAINER_ROLES:
                no_layout.append(shape)
        # separate rect + text stacked to look like a control (guess: report only)
        rects = [
            c
            for c in children
            if c.type in ("rect", "frame")
            and not page.children(c)
            and (page.id, c.id) not in assignments
        ]
        texts = [c for c in children if c.type == "text" and (page.id, c.id) not in assignments]
        for rect in rects:
            inside = [t for t in texts if _inside(t.selrect, rect.selrect)]
            if inside and (page.id, shape.id) not in assignments:
                out.info(
                    "separate-rect-text",
                    f"'{rect.name}' ile '{inside[0].name}' üst üste duruyor; bir kontrol gibi "
                    "görünüyor",
                    page.describe(rect),
                    hint="buton ya da giriş alanıysa ikisini tek bir board yapın ve "
                    "'button:kimlik' / 'input:kimlik' olarak adlandırın",
                    shape_id=rect.id,
                    penpot=True,
                )
    if no_layout:
        names = ", ".join(f"'{s.name}'" for s in no_layout[:5])
        more = f" ve {len(no_layout) - 5} tane daha" if len(no_layout) > 5 else ""
        out.warn(
            "no-layout",
            f"{len(no_layout)} kapsayıcı board'da flex/grid yerleşim yok ({names}{more}); "
            "bunlar pencere boyutuna uyum sağlamaz",
            page.describe(board),
            hint="bu board'lara flex ya da grid yerleşim verin",
            shape_id=no_layout[0].id,
            penpot=True,
        )


def collect(analysis: Analysis, reader: Diagnostics | None = None) -> list[Diagnostic]:
    """All lint findings: reader, analyzer and design checks, errors first, no duplicates."""
    items: list[Diagnostic] = []
    seen: set[tuple[str, str, str]] = set()
    for source in (reader or Diagnostics(), analysis.diagnostics, design_checks(analysis)):
        for item in source:
            key = (item.code, item.location, item.message)
            if key not in seen:
                seen.add(key)
                items.append(item)
    order = {id(d): i for i, d in enumerate(items)}
    return sorted(items, key=lambda d: (_SEVERITY_ORDER[d.severity], order[id(d)]))


def render_text(analysis: Analysis, items: list[Diagnostic]) -> str:
    lines = [f"Dosya: {analysis.penpot_file.name}"]
    screens = analysis.design.screens
    if screens:
        lines.append(
            "Ekranlar: " + ", ".join(s.name + (" (dialog)" if s.dialog else "") for s in screens)
        )
    lines.append("")
    if not items:
        lines.append("Sorun bulunmadı.")
    lines.extend(d.render() for d in items)
    counts: dict[Severity, int] = defaultdict(int)
    for d in items:
        counts[d.severity] += 1
    lines += [
        "",
        f"Toplam: {counts[Severity.ERROR]} hata, {counts[Severity.WARNING]} uyarı, "
        f"{counts[Severity.INFO]} bilgi",
    ]
    return "\n".join(lines) + "\n"


def render_prompt(analysis: Analysis, items: list[Diagnostic]) -> str:
    """Instructions for the model connected to Penpot (SPEC 7)."""
    penpot = [d for d in items if d.penpot]
    if not penpot:
        return (
            f"'{analysis.penpot_file.name}' dosyasında Penpot'ta düzeltilecek bir sorun bulunmadı. "
            "Tasarımı değiştirme.\n"
        )
    lines = [
        f"Penpot'ta açık olan '{analysis.penpot_file.name}' dosyasında aşağıdaki düzeltmeleri yap.",
        "Konum 'sayfa / board / ... / katman' biçimindedir; şekil kimliği verilmişse şekli "
        "kimliğiyle bul. Yalnızca listelenen şekilleri değiştir, görünümü bozma.",
        "",
    ]
    for number, d in enumerate(penpot, 1):
        lines.append(f"{number}. {d.message}")
        if d.location:
            lines.append(f"   Konum: {d.location}")
        if d.shape_id:
            lines.append(f"   Şekil kimliği: {d.shape_id}")
        if d.hint:
            lines.append(f"   Yapılacak: {d.hint}")
    lines += [
        "",
        "Bitirince katman ağacını gözden geçir. Kuralların tamamı için 'p2fx rules' çıktısına bak.",
    ]
    return "\n".join(lines) + "\n"


def exit_code(items: list[Diagnostic], *, strict: bool) -> int:
    if any(d.severity is Severity.ERROR for d in items):
        return 1
    if strict and any(d.severity is Severity.WARNING for d in items):
        return 2
    return 0
