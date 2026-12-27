"""Variants of a control become JavaFX pseudo-class states (SPEC 5.3, Ek A rule 8).

A control placed on a screen is an instance of one variant ("state=default"). Its siblings
in the same variant set that differ in a state property ("state=hovered") are drawn by
Penpot as their own main components; their look becomes CSS for `:hover`, `:pressed`,
`:disabled`, `:focused`, `:selected`, and for the values of status and switch roles.
"""

from __future__ import annotations

from typing import Any, Final

from penpot2fx import ir
from penpot2fx.analyzer import convert
from penpot2fx.identifiers import constant_case, words
from penpot2fx.model import Package, Page, PenpotFile, Shape
from penpot2fx.naming import Role

# Property names whose values are states; Turkish too ("durum")
STATE_NAMES: Final = frozenset({"state", "status", "durum", "hal"})
# Property names of an on/off look (checkbox, toggle, radio, switch)
SELECTION_NAMES: Final = frozenset(
    {"selected", "checked", "value", "on", "active", "secili", "isaretli", "deger", "acik"}
)
# Folded words (identifiers.words, Turkish letters by the fixed table) -> pseudo-class
INTERACTION: Final[dict[str, str]] = {
    **dict.fromkeys(("default", "normal", "rest", "enabled", "idle", "varsayilan"), "default"),
    **dict.fromkeys(
        ("hover", "hovered", "hovering", "over", "mouse over", "uzerinde", "ustunde",
         "fare uzerinde", "fare ustunde"),
        "hover",
    ),
    **dict.fromkeys(
        ("pressed", "press", "down", "clicked", "basili", "basilmis", "tiklandi", "tiklanmis"),
        "pressed",
    ),
    **dict.fromkeys(
        ("disabled", "inactive", "pasif", "devre disi", "etkisiz", "kullanilamaz"), "disabled"
    ),
    **dict.fromkeys(("focus", "focused", "odak", "odakli", "odaklanmis"), "focused"),
    **dict.fromkeys(("selected", "checked", "secili", "secilmis", "isaretli"), "selected"),
}  # fmt: skip
TRUE_WORDS: Final = frozenset({"true", "yes", "on", "1", "evet", "acik", "var"})
FALSE_WORDS: Final = frozenset({"false", "no", "off", "0", "hayir", "kapali", "yok"})
GLYPH_KINDS: Final = frozenset({"path", "bool", "circle", "rect", "frame"})
SELECTABLE: Final = frozenset({Role.CHECKBOX, Role.TOGGLE, Role.RADIO})


def fold(value: str) -> str:
    return " ".join(words(value)).lower()


def interaction(value: str) -> str | None:
    """'Hovered' -> 'hover', 'Varsayılan' -> 'default'; None for anything else."""
    return INTERACTION.get(fold(value))


def status_pseudo(value: str) -> str:
    """The pseudo-class ViewSupport.bindState turns on for an enum value."""
    return constant_case(value).lower().replace("_", "-")


def _props(component: dict[str, Any]) -> dict[str, str]:
    return {
        fold(str(p.get("name", ""))): str(p.get("value", ""))
        for p in component.get("variantProperties") or []
        if isinstance(p, dict)
    }


def _pseudo(name: str, value: str, role: Role) -> str | None:
    """The state a property value stands for, given the control's role."""
    if name not in STATE_NAMES and name not in SELECTION_NAMES:
        return None
    seen = interaction(value)
    if seen is not None:
        return None if seen == "default" else seen
    flag = fold(value)
    if role is Role.SWITCH and (flag in TRUE_WORDS or flag in FALSE_WORDS):
        return "on" if flag in TRUE_WORDS else "off"
    if role in SELECTABLE and name in SELECTION_NAMES and flag in TRUE_WORDS:
        return "selected"
    if role is Role.STATUS and name in STATE_NAMES and value.strip():
        return status_pseudo(value)
    return None


def _boolean(value: str) -> bool:
    return fold(value) in TRUE_WORDS or fold(value) in FALSE_WORDS


def _first_text_color(source: PenpotFile, page_id: str, root: Shape) -> ir.Color | None:
    page = source.page(page_id)
    if page is None:
        return None
    for shape in page.walk(root):
        if shape.type == "text":
            text = convert.text(shape, lambda code, message: None)
            for paragraph in text.paragraphs if text else ():
                for run in paragraph.runs:
                    if run.color is not None:
                        return run.color
    return None


def lost_changes(package: Package, owner: PenpotFile, shape: Shape) -> tuple[str, list[str]]:
    """What the state variants of a status or switch change that CSS states do not carry over:
    (variant set id, Turkish descriptions). Only the box and its text colour follow a state."""
    component = package.find_component(shape, owner)
    if not component or not component.get("variantId"):
        return "", []
    source = package.file(str(shape.get("componentFile") or owner.id)) or owner
    texts: set[tuple[str, ...]] = set()
    boards: set[tuple[str, ...]] = set()
    for record in source.components.values():
        if record.get("variantId") != component["variantId"] or record.get("deleted"):
            continue
        page = source.page(str(record.get("mainInstancePage")))
        main = page.shapes.get(str(record.get("mainInstanceId"))) if page else None
        if page is None or main is None:
            continue
        inner = [s for s in page.walk(main) if s.id != main.id]
        found = [convert.text(s, lambda code, message: None) for s in inner if s.type == "text"]
        texts.add(tuple(t.plain.strip() for t in found if t))
        boards.add(
            tuple(
                str([fill.get("fillColor") for fill in s.get("fills") or []])
                for s in inner
                if s.type == "frame"
            )
        )
    lost = []
    if len(texts) > 1:
        lost.append("yazısı")
    if len(boards) > 1:
        lost.append("iç board'larının rengi")
    return str(component["variantId"]), lost


def _selected(component: dict[str, Any]) -> bool | None:
    """Whether a variant is the checked look; None when no property says so."""
    for name, value in sorted(_props(component).items()):
        if name in SELECTION_NAMES or name in STATE_NAMES:
            flag = fold(value)
            if interaction(value) == "selected":
                return True
            if name in SELECTION_NAMES and (flag in TRUE_WORDS or flag in FALSE_WORDS):
                return flag in TRUE_WORDS
    return None


def drawn_selected(package: Package, owner: PenpotFile, shape: Shape) -> bool:
    """Whether the design places the checked variant of a check box or toggle."""
    component = package.find_component(shape, owner)
    return bool(component and _selected(component))


def _glyphs(source: PenpotFile, page: Page, root: Shape, prefix: str) -> tuple[ir.Node, ...]:
    """The painted shapes below a control except its texts, in paint order."""

    def silent(code: str, message: str) -> None:
        """The shapes were reported where they are placed."""

    out: list[ir.Node] = []

    def visit(parent: Shape) -> None:
        for shape in convert.paint_order(parent, page):
            if shape.get("hidden") or shape.type == "text":
                continue
            kind = shape.type if shape.type in GLYPH_KINDS else None
            style = convert.style(shape, source, silent)
            if kind is not None and (style.fills or style.strokes):
                out.append(
                    ir.Node(
                        id=f"{prefix}{len(out)}",
                        name=shape.name,
                        kind=ir.NodeKind(kind),
                        rect=convert.relative_rect(shape, root),
                        style=style,
                        path=convert.path_data(shape, silent) if kind in ("path", "bool") else None,
                        fill_rule=convert.fill_rule(shape),
                        rotation=0.0
                        if convert.baked_rotation(shape)
                        else convert.num(shape.get("rotation")),
                    )
                )
            if shape.type in ("frame", "group"):
                visit(shape)

    visit(root)
    return tuple(out)


def _within(inner: ir.Rect, outer: ir.Rect) -> bool:
    return (
        inner.x >= outer.x - 1
        and inner.y >= outer.y - 1
        and inner.x + inner.width <= outer.x + outer.width + 1
        and inner.y + inner.height <= outer.y + outer.height + 1
    )


def check_look(
    package: Package, owner: PenpotFile, page: Page, shape: Shape
) -> ir.CheckLook | None:
    """The drawn box with and without its mark: the control itself and its variant sibling.
    Without a sibling, a shape inside the box is the mark. None: no box and mark are drawn."""
    mine = _glyphs(owner, page, shape, f"{shape.id}#own")
    component = package.find_component(shape, owner)
    selected = _selected(component) if component else None
    if component and selected is not None and component.get("variantId"):
        source = package.file(str(shape.get("componentFile") or owner.id)) or owner
        props = _props(component)
        siblings = []
        for record in source.components.values():
            if record.get("variantId") != component["variantId"] or record.get("deleted"):
                continue
            if _selected(record) is not (not selected):
                continue
            theirs = _props(record)
            distance = sum(props.get(k) != theirs.get(k) for k in set(props) | set(theirs))
            siblings.append((distance, str(record.get("id", "")), record))
        for _, _, record in sorted(siblings, key=lambda s: s[:2]):
            home = source.page(str(record.get("mainInstancePage")))
            main = home.shapes.get(str(record.get("mainInstanceId"))) if home else None
            if home is None or main is None:
                continue
            other = _glyphs(source, home, main, f"{shape.id}#other")
            if mine or other:
                return ir.CheckLook(other, mine) if selected else ir.CheckLook(mine, other)
    if len(mine) < 2:
        return None
    box = max(mine, key=lambda n: n.rect.width * n.rect.height)
    if not all(_within(n.rect, box.rect) for n in mine):
        return None
    return ir.CheckLook((box,), mine)


def state_styles(
    package: Package, owner: PenpotFile, shape: Shape, role: Role, report: convert.Report
) -> tuple[ir.StateStyle, ...]:
    """The looks of the instance's state siblings, one per pseudo-class, sorted."""
    component = package.find_component(shape, owner)
    if not component or not component.get("variantId"):
        return ()
    source = package.file(str(shape.get("componentFile") or owner.id)) or owner
    mine = _props(component)
    best: dict[str, tuple[int, str, dict[str, Any]]] = {}
    for record in source.components.values():
        if (
            record is component
            or record.get("variantId") != component["variantId"]
            or record.get("deleted")
        ):
            continue
        theirs = _props(record)
        differing = sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))
        states = [(k, p) for k in differing if (p := _pseudo(k, theirs.get(k, ""), role))]
        if len(states) != 1:
            continue
        others = [k for k in differing if k != states[0][0]]
        # an icon or placeholder shown or not does not change the colours; a type or theme does
        if not all(_boolean(mine.get(k, "")) and _boolean(theirs.get(k, "")) for k in others):
            continue
        pseudo = states[0][1]
        candidate = (len(others), str(record.get("id", "")), record)
        if pseudo not in best or candidate[:2] < best[pseudo][:2]:
            best[pseudo] = candidate
    out: list[ir.StateStyle] = []
    for pseudo, (_, _, record) in sorted(best.items()):
        page = source.page(str(record.get("mainInstancePage")))
        main = page.shapes.get(str(record.get("mainInstanceId"))) if page else None
        if page is None or main is None:
            report(
                "state-missing",
                f"'{pseudo}' durum varyantının ana bileşeni dosyada yok; durum çizilmeyecek",
            )
            continue
        out.append(
            ir.StateStyle(
                pseudo=pseudo,
                style=convert.style(main, source, report),
                text_color=_first_text_color(source, page.id, main),
            )
        )
    return tuple(out)
