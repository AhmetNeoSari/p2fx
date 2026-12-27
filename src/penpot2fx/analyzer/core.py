"""Find screens, roles, fields and actions; build the IR (SPEC 3, ADR-005).

Role priority: p2fx.yaml override > layer name > component name. Guesses are never
applied; lint reports them as suggestions.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final

from penpot2fx import fonts, ir
from penpot2fx.analyzer import convert, rows, states
from penpot2fx.config import ActionConfig, Config, ConfigFile, ScreenConfig
from penpot2fx.diagnostics import Diagnostics
from penpot2fx.identifiers import camel_case, constant_case, kebab_case, pascal_case
from penpot2fx.inspect import iter_text_nodes
from penpot2fx.javatypes import JavaType, TypeError_, parse_type
from penpot2fx.model import Package, Page, PenpotFile, Shape
from penpot2fx.naming import (
    CLICKABLE_ROLES,
    CONTAINER_ROLES,
    FORMAT_COMPATIBLE,
    RESERVED_IDS,
    SCREEN_ROLES,
    TEXT_INPUT_ROLES,
    Role,
    format_value_type,
    parse_name,
)
from penpot2fx.reader import read_objects
from penpot2fx.tokens import TokenLibrary

NAVIGATION_ACTIONS: Final = frozenset(
    {"navigate", "open-overlay", "toggle-overlay", "close-overlay", "prev-screen", "open-url"}
)
EVENT_TYPES: Final = frozenset(
    {"click", "mouse-press", "mouse-over", "mouse-enter", "mouse-leave", "after-delay"}
)
INTERACTION_STATES: Final = frozenset({"default", "hover", "pressed", "disabled", "focus"})
OUTPUT_ROLES: Final = frozenset({Role.LABEL, Role.PROGRESS, Role.IMAGE})
ROW_ROLES: Final = frozenset({Role.LIST, Role.TABLE})  # rows drawn from the design
STATE_PROPERTY_NAMES: Final = frozenset({"state", "status", "durum"})
# roles drawn as one JavaFX control: another control inside them is lost
HOLDING_ROLES: Final = frozenset(
    {
        Role.BUTTON,
        Role.LINK,
        Role.CHECKBOX,
        Role.TOGGLE,
        Role.RADIO,
        Role.STATUS,
        Role.SWITCH,
        Role.INPUT,
        Role.PASSWORD,
        Role.TEXTAREA,
        Role.COMBO,
        Role.DATE,
        Role.SLIDER,
        Role.PROGRESS,
    }
)
LABEL_KINDS: Final = {
    "double": ir.FieldKind.DOUBLE,
    "int": ir.FieldKind.INTEGER,
    "boolean": ir.FieldKind.BOOLEAN,
}
VALUE_KINDS: Final = {
    ir.FieldKind.STRING: "String",
    ir.FieldKind.BOOLEAN: "boolean",
    ir.FieldKind.DOUBLE: "double",
    ir.FieldKind.DATE: "LocalDate",
    ir.FieldKind.SELECTION: "String",
}


@dataclass(frozen=True, slots=True)
class Assignment:
    role: Role
    ident: str
    flags: tuple[tuple[str, str], ...]
    source: str  # override | name | component
    override_key: str | None = None

    def flag(self, key: str) -> str | None:
        return dict(self.flags).get(key)


@dataclass(frozen=True, slots=True)
class Rename:
    """A layer whose Java name differs from the one in the lock file (SPEC 6)."""

    page_id: str
    shape_id: str
    board_id: str  # the top-level board (screen) it belongs to; itself for a screen
    location: str
    role: Role
    old: str
    new: str

    @property
    def screen(self) -> bool:
        return self.role in SCREEN_ROLES


@dataclass
class _Control:
    node: ir.Node
    assignment: Assignment
    shape: Shape
    form: str | None


@dataclass
class _ScreenContext:
    page: Page
    board: Shape
    name: str
    config: ScreenConfig
    key: str  # the key under `screens:` in p2fx.yaml (screen name or design id)
    controls: list[_Control] = field(default_factory=list)
    part: bool = False  # an include part, not a screen


@dataclass
class Analysis:
    package: Package
    penpot_file: PenpotFile
    config_file: ConfigFile
    design: ir.Design
    diagnostics: Diagnostics
    assignments: dict[tuple[str, str], Assignment]  # (page id, shape id)
    screen_shapes: dict[str, tuple[Page, Shape]]
    renames: list[Rename] = field(default_factory=list)
    # "page id/shape id" -> old Java name still used in p2fx.yaml after an accepted rename
    aliases: dict[str, str] = field(default_factory=dict)


def analyze(
    package: Package,
    config_file: ConfigFile | None = None,
    file_selector: str | None = None,
    *,
    pins: Mapping[str, str] | None = None,
    accept_renames: bool = False,
    aliases: Mapping[str, str] | None = None,
) -> Analysis:
    """`pins` maps "page id/shape id" to the Java name of the previous generation. A layer
    renamed since keeps that name unless `accept_renames` (SPEC 6)."""
    analyzer = _Analyzer(package, config_file or ConfigFile(Config()), file_selector)
    analyzer.pins = dict(pins or {})
    analyzer.accept_renames = accept_renames
    analyzer.aliases = dict(aliases or {})
    return analyzer.run()


class _Analyzer:
    def __init__(
        self, package: Package, config_file: ConfigFile, file_selector: str | None
    ) -> None:
        self.package = package
        self.config_file = config_file
        self.config = config_file.config
        self.file = package.main_file(file_selector)
        self.diagnostics = Diagnostics()
        # Shape ids are unique only within a page (a duplicated page keeps them).
        self.assignments: dict[tuple[str, str], Assignment] = {}
        self.screen_names: dict[str, str] = {}  # penpot board id -> screen name
        self.screen_aliases: dict[str, str] = {}  # ident / board name / java name -> screen name
        self.user_types: set[str] = set(self.config.types)
        self.checked_variants: set[str] = set()  # sets reported by _check_state_content
        self.row_types: list[ir.TypeSpec] = []  # made from designed tables and lists
        self.pins: dict[str, str] = {}
        self.accept_renames = False
        self.renames: list[Rename] = []
        self.aliases: dict[str, str] = {}  # from the lock: renames accepted earlier
        self.yaml_renames: list[Rename] = []  # old names p2fx.yaml may still use
        self.used_aliases: dict[str, str] = {}
        self.old_screen_names: dict[str, tuple[str, str]] = {}  # old -> (new, board id)
        self.warned_screen_refs: set[str] = set()
        # include occurrences in the order they were met: (page, shape, part name, screen)
        self.include_uses: list[tuple[Page, Shape, str, str]] = []
        self.windows: dict[str, str] = {}  # dialog name -> p2fx.yaml window

    # -- helpers -----------------------------------------------------------------------

    def _report(self, page: Page, shape: Shape) -> convert.Report:
        def report(code: str, message: str) -> None:
            self.diagnostics.warn(
                code,
                message,
                page.describe(shape),
                shape_id=shape.id,
                penpot=code.startswith("unsupported"),
            )

        return report

    def _yaml_error(self, message: str, *path: str | int, hint: str = "") -> None:
        self.diagnostics.error(
            "config-reference", message, self.config_file.where(*path), hint=hint
        )

    # -- roles -------------------------------------------------------------------------

    def _override_index(self) -> dict[str, list[tuple[Page, Shape]]]:
        index: dict[str, list[tuple[Page, Shape]]] = defaultdict(list)
        for page in self.file.pages:
            for board in page.top_level_boards() if page.root else []:
                labels = {board.name}
                parsed = parse_name(board.name)
                if parsed:
                    labels |= {parsed.ident, pascal_case(parsed.ident)}
                index[f"{page.name}/{board.name}"].append((page, board))
                for shape in page.walk(board):
                    if shape is not board:
                        for label in labels:
                            index[f"{label}/{shape.name}"].append((page, shape))
            for shape in page.shapes.values():
                index[f"id:{shape.id}"].append((page, shape))
                # shape ids are unique only within a page: a copied page repeats them
                index[f"{page.name}/id:{shape.id}"].append((page, shape))
                index[shape.name].append((page, shape))
        return index

    def _resolve_overrides(self) -> None:
        if not self.config.overrides:
            return
        index = self._override_index()
        for key, override in self.config.overrides.items():
            matches = list({(p.id, s.id): (p, s) for p, s in index.get(key, [])}.values())
            if not matches:
                self._yaml_error(
                    f"overrides: '{key}' tasarımda bulunamadı",
                    "overrides",
                    key,
                    hint=(
                        "'Ekran/Katman adı', 'Sayfa/Board adı' ya da 'id:<şekil kimliği>' kullanın"
                    ),
                )
                continue
            if len(matches) > 1:
                listing = "; ".join(f"{p.describe(s)} ({p.name}/id:{s.id})" for p, s in matches[:8])
                self._yaml_error(
                    f"overrides: '{key}' {len(matches)} şekle uyuyor: {listing}",
                    "overrides",
                    key,
                    hint="anahtarı 'Sayfa/id:<şekil kimliği>' biçiminde yazın (kimlik yalnızca "
                    "sayfa içinde benzersizdir)",
                )
                continue
            page, shape = matches[0]
            self.assignments[page.id, shape.id] = Assignment(
                override.role, override.id, tuple(sorted(override.flags.items())), "override", key
            )

    def _name_assignment(self, shape: Shape) -> Assignment | None:
        if shape.type == "text" and _is_auto_named(shape):
            return None
        parsed = parse_name(shape.name)
        if parsed:
            return Assignment(
                parsed.role, parsed.ident, tuple(sorted(parsed.flags.items())), "name"
            )
        if shape.get("componentId"):
            component = self.package.find_component(shape, self.file)
            if component:
                parsed = parse_name(str(component.get("name", "")))
                if parsed:
                    return Assignment(
                        parsed.role, parsed.ident, tuple(sorted(parsed.flags.items())), "component"
                    )
        return None

    def _assign_roles(self) -> None:
        for page in self.file.pages:
            for shape in page.shapes.values():
                if (page.id, shape.id) in self.assignments or shape.is_root:
                    continue
                assignment = self._name_assignment(shape)
                if assignment:
                    self.assignments[page.id, shape.id] = assignment

    def _apply_pins(self) -> None:
        """SPEC 6: a renamed layer keeps its Java name until the rename is accepted."""
        if not self.pins:
            self._collect_yaml_renames()
            return
        for page in self.file.pages:
            for shape in page.walk():
                key = (page.id, shape.id)
                assignment = self.assignments.get(key)
                old = self.pins.get(f"{page.id}/{shape.id}")
                if assignment is None or old is None or assignment.source == "override":
                    continue  # overrides are edited in p2fx.yaml on purpose
                screen = assignment.role in SCREEN_ROLES
                to_java = (lambda t: pascal_case(t, fallback="Screen")) if screen else camel_case
                new = to_java(assignment.ident)
                if new == old or to_java(old) != old:
                    continue
                board_id = page.ancestry(shape)[0].id
                rename = Rename(
                    page.id, shape.id, board_id, page.describe(shape), assignment.role, old, new
                )
                self.renames.append(rename)
                if self.accept_renames:
                    self.diagnostics.info(
                        "rename-applied",
                        f"Java adı değişti: {old} → {new}",
                        rename.location,
                        hint="elle yazılmış dosyalarda değişmesi gereken yerler raporda",
                        shape_id=shape.id,
                    )
                    continue
                self.assignments[key] = replace(assignment, ident=old)
                self.diagnostics.warn(
                    "rename-pending",
                    f"katman adı değişti ama Java adı '{old}' olarak tutuldu (yeni ad: '{new}')",
                    rename.location,
                    hint="yeni adı uygulamak için --accept-renames; etkisini önce "
                    "'p2fx diff --accept-renames' ile görün",
                    shape_id=shape.id,
                )
        self._collect_yaml_renames()

    def _collect_yaml_renames(self) -> None:
        """Old names p2fx.yaml may keep using: renames accepted now or in an earlier run."""
        if self.accept_renames:
            self.yaml_renames += self.renames
        for page in self.file.pages:
            for shape in page.walk():
                old = self.aliases.get(f"{page.id}/{shape.id}")
                assignment = self.assignments.get((page.id, shape.id))
                if old is None or assignment is None:
                    continue
                screen = assignment.role in SCREEN_ROLES
                current = (
                    pascal_case(assignment.ident, fallback="Screen")
                    if screen
                    else camel_case(assignment.ident)
                )
                if current == old or any(
                    r.shape_id == shape.id and r.old == old for r in self.yaml_renames
                ):
                    continue
                board_id = page.ancestry(shape)[0].id
                self.yaml_renames.append(
                    Rename(
                        page.id,
                        shape.id,
                        board_id,
                        page.describe(shape),
                        assignment.role,
                        old,
                        current,
                    )
                )

    # -- screens -----------------------------------------------------------------------

    def _find_screens(self) -> list[tuple[Page, Shape, Assignment]]:
        screens = []
        for page in self.file.pages:
            top = {b.id for b in page.top_level_boards()}
            for shape in page.walk():
                assignment = self.assignments.get((page.id, shape.id))
                if not assignment or assignment.role not in SCREEN_ROLES:
                    continue
                if shape.id in top:
                    screens.append((page, shape, assignment))
                else:
                    self.diagnostics.warn(
                        "screen-not-top-level",
                        f"'{shape.name}' ekran rolünde ama sayfanın en üst düzeyinde değil; ekran "
                        "sayılmadı",
                        page.describe(shape),
                        hint="ekran board'unu sayfanın en üst seviyesine taşıyın",
                        shape_id=shape.id,
                        penpot=True,
                    )
        return screens

    def _register_screens(
        self, screens: list[tuple[Page, Shape, Assignment]]
    ) -> list[tuple[Page, Shape, Assignment, str]]:
        by_name: dict[str, list[tuple[Page, Shape]]] = defaultdict(list)
        for page, board, assignment in screens:
            by_name[pascal_case(assignment.ident, fallback="Screen")].append((page, board))
        named = []
        for page, board, assignment in screens:
            name = pascal_case(assignment.ident, fallback="Screen")
            if len(by_name[name]) > 1:
                if (page, board) == by_name[name][0]:
                    listing = "; ".join(f"{p.describe(b)} (id:{b.id})" for p, b in by_name[name])
                    self.diagnostics.error(
                        "screen-duplicate",
                        f"'{name}' adlı birden fazla ekran var: {listing}",
                        hint=(
                            "ekran kimliklerini farklı yapın ya da birini overrides ile yeniden "
                            "adlandırın"
                        ),
                        penpot=True,
                    )
                continue
            self.screen_names[board.id] = name
            for alias in (name, assignment.ident, board.name):
                self.screen_aliases.setdefault(alias, name)
            for old in self._accepted(board.id, screen=True):
                self.screen_aliases.setdefault(old, name)
                self.old_screen_names[old] = (name, board.id)
            named.append((page, board, assignment, name))
        return named

    def _screen_ref(self, ref: str) -> str | None:
        renamed = self.old_screen_names.get(ref)
        if renamed is not None and ref not in self.warned_screen_refs:
            self.warned_screen_refs.add(ref)
            self._warn_yaml(renamed[1], ref, renamed[0])
        return self.screen_aliases.get(ref) or self.screen_aliases.get(pascal_case(ref))

    # -- nodes -------------------------------------------------------------------------

    def _node(
        self,
        page: Page,
        shape: Shape,
        parent: Shape | None,
        ctx: _ScreenContext,
        form: str | None,
        in_rows: bool = False,
    ) -> ir.Node:
        """`in_rows`: inside a list or table, whose rows are drawn from the design."""
        report = self._report(page, shape)
        assignment = self.assignments.get((page.id, shape.id)) if parent is not None else None
        if assignment and assignment.role in SCREEN_ROLES:
            assignment = None  # nested screens were reported in _find_screens
        if assignment and in_rows and assignment.role is not Role.LABEL:
            self.diagnostics.warn(
                "row-control",
                f"'{shape.name}' bir liste ya da tablo satırının içinde; satır içi kontroller "
                "çevrilmez, görünümü çizilir",
                page.describe(shape),
                shape_id=shape.id,
                penpot=True,
            )
            assignment = None
        rows_below = in_rows or bool(assignment and assignment.role in ROW_ROLES)
        self._check_unsupported(page, shape, report)
        child_form = form
        if assignment and assignment.role is Role.FORM:
            child_form = camel_case(assignment.ident)
        include = None
        if assignment and assignment.role is Role.INCLUDE:
            # the part is built once, from its first occurrence (SPEC 3.1)
            include = pascal_case(assignment.ident, fallback="Part")
            self.include_uses.append((page, shape, include, ctx.name))
        children = (
            ()
            if include
            else tuple(
                self._node(page, child, shape, ctx, child_form, rows_below)
                for child in convert.ordered_children(shape, page)
            )
        )
        component = (
            self.package.find_component(shape, self.file) if shape.get("componentId") else None
        )
        variant: tuple[tuple[str, str], ...] = ()
        if component and isinstance(component.get("variantProperties"), list):
            variant = tuple(
                (str(v.get("name", "")), str(v.get("value", "")))
                for v in component["variantProperties"]
                if isinstance(v, dict)
            )
        kind = (
            ir.NodeKind(shape.type)
            if shape.type in ir.NodeKind._value2member_map_
            else ir.NodeKind.RECT
        )
        node = ir.Node(
            id=shape.id,
            name=shape.name,
            kind=kind,
            rect=convert.relative_rect(shape, parent),
            style=convert.style(shape, self.file, report),
            role=assignment.role if assignment else None,
            ident=assignment.ident if assignment else None,
            java_name=camel_case(assignment.ident) if assignment else None,
            flags=assignment.flags if assignment else (),
            layout=convert.layout(shape, report),
            sizing=convert.sizing(shape, report),
            constraints=convert.constraints(shape, report),
            text=convert.text(shape, report) if shape.type == "text" else None,
            path=convert.path_data(shape, report) if shape.type in ("path", "bool") else None,
            bool_op=_bool_op(shape, report) if shape.type == "bool" else None,
            mask=bool(shape.get("maskedGroup")) and bool(children),
            fill_rule=convert.fill_rule(shape),
            rotation=0.0 if convert.baked_rotation(shape) else convert.num(shape.get("rotation")),
            component=str(component.get("name")) if component else None,
            variant=variant,
            states=(
                states.state_styles(self.package, self.file, shape, assignment.role, report)
                if assignment and assignment.role not in CONTAINER_ROLES
                else ()
            ),
            check=(
                states.check_look(self.package, self.file, page, shape)
                if assignment and assignment.role in (Role.CHECKBOX, Role.RADIO)
                else None
            ),
            include=include,
            children=children,
            paint_reversed=bool(children) and convert.reverses_children(shape),
        )
        if assignment and not in_rows:
            ctx.controls.append(_Control(node, assignment, shape, form))
        return node

    def _check_unsupported(self, page: Page, shape: Shape, report: convert.Report) -> None:
        if shape.type == "svg-raw":
            report(
                "unsupported-svg-raw",
                "ham SVG çevrilmiyor; yedek görsel ya da yer tutucu kullanılacak",
            )
        if shape.get("blendMode") in convert.UNSUPPORTED_BLEND:
            report(
                "unsupported-blend",
                f"'{shape.get('blendMode')}' karışım modunun JavaFX karşılığı yok",
            )
        if shape.type == "text" and any(
            convert.num(n.get("letterSpacing")) != 0 for n in iter_text_nodes(shape.get("content"))
        ):
            report(
                "unsupported-letter-spacing",
                "harf aralığının JavaFX karşılığı yok; yok sayılacak",
            )
        for interaction in shape.interactions:
            event = interaction.get("eventType")
            action = interaction.get("actionType")
            if event not in EVENT_TYPES or action not in NAVIGATION_ACTIONS:
                report("value-unknown", f"tanınmayan etkileşim: {event!r} / {action!r}")
            elif event != "click":
                report(
                    "unsupported-event",
                    f"'{event}' olayı desteklenmiyor; yalnızca click çevrilir",
                )
            animation = interaction.get("animation")
            if isinstance(animation, dict) and animation.get("animationType"):
                # SPEC 5.4: transitions are left out in the first version and reported
                self.diagnostics.info(
                    "animation-ignored",
                    f"'{animation.get('animationType')}' geçiş animasyonu yok sayıldı; "
                    "ekran ya da overlay hemen açılır",
                    page.describe(shape),
                    shape_id=shape.id,
                    penpot=True,
                )
            if (
                self.assignments.get((page.id, shape.id)) is None
                and event == "click"
                and not self._inside_control(page, shape)
            ):
                self.diagnostics.warn(
                    "interaction-without-role",
                    f"'{shape.name}' tıklanınca '{action}' yapıyor ama rolü yok; etkileşim "
                    "çevrilmeyecek",
                    page.describe(shape),
                    hint="öğeyi 'button:kimlik' ya da 'link:kimlik' olarak adlandırın",
                    shape_id=shape.id,
                    penpot=True,
                )

    def _inside_control(self, page: Page, shape: Shape) -> bool:
        return any(
            (a := self.assignments.get((page.id, s.id))) is not None
            and a.role in CLICKABLE_ROLES | {Role.STATUS, Role.SWITCH}
            for s in page.ancestry(shape)[:-1]
        )

    # -- fields and actions -------------------------------------------------------------

    def _state_type(
        self, ctx: _ScreenContext, java_name: str, default: str
    ) -> tuple[JavaType, str, int]:
        cfg = ctx.config.state.get(java_name)
        expr = cfg.type if cfg else default
        try:
            jtype = parse_type(expr, self.user_types, allow_enum=True)
        except TypeError_ as exc:
            self._yaml_error(
                f"{ctx.name}.state.{java_name}: {exc}",
                "screens",
                ctx.key,
                "state",
                java_name,
                "type",
            )
            jtype = JavaType("String")
        return jtype, (cfg.update if cfg else "event"), (cfg.maxRate if cfg else 30)

    def _check_nested_controls(self, ctx: _ScreenContext) -> None:
        """A JavaFX control cannot hold another control: the inner one is not drawn."""
        by_id = {c.node.id: c for c in ctx.controls}
        for outer in ctx.controls:
            if outer.assignment.role not in HOLDING_ROLES:
                continue
            for inner_node in outer.node.walk()[1:]:
                inner = by_id.get(inner_node.id)
                if inner is None or inner.assignment.role is Role.LABEL:
                    continue
                self.diagnostics.warn(
                    "control-in-control",
                    f"'{ctx.name}' ekranında '{outer.assignment.role}:{outer.assignment.ident}' "
                    f"içinde '{inner.assignment.role}:{inner.assignment.ident}' var; JavaFX bir "
                    "kontrolün içine başka kontrol koyamaz, içteki çizilmez",
                    ctx.page.describe(inner.shape),
                    hint="ikisini yan yana koyun ve rolsüz bir satır board'una alın",
                    shape_id=inner.shape.id,
                    penpot=True,
                )

    def _check_state_content(self, ctx: _ScreenContext) -> None:
        """Inner changes between the state variants of a status or switch are not converted."""
        for control in ctx.controls:
            role = control.assignment.role
            if role not in (Role.STATUS, Role.SWITCH):
                continue
            variants, lost = states.lost_changes(self.package, self.file, control.shape)
            if not lost or variants in self.checked_variants:
                continue
            self.checked_variants.add(variants)
            self.diagnostics.warn(
                "state-content",
                f"'{control.node.component}' bileşeninin {' ve '.join(lost)} duruma göre "
                "değişiyor; uygulamada yalnızca zemin, kenarlık ve yazı rengi değişir, içerik "
                "çizilen örnekteki gibi kalır",
                ctx.page.describe(control.shape),
                hint="durumu kutunun kendi dolgusu ve yazı rengiyle gösterin; değişen yazı için "
                "yanına 'label:kimlik' koyun",
                shape_id=control.shape.id,
                penpot=True,
            )

    def _format_type(self, ctx: _ScreenContext, control: _Control, name: str) -> str | None:
        """The value type of a label's {format=...}; None without one (or when it is wrong)."""
        pattern = control.assignment.flag("format")
        if not pattern:
            return None
        value_type, problem = format_value_type(pattern)
        if problem:
            self.diagnostics.error(
                "label-format",
                f"'{ctx.name}' ekranında 'label:{name}' biçimi '{pattern}': {problem}",
                ctx.page.describe(control.shape),
                hint="biçimde tek bir Java String.format değeri olsun: {format=%.1f bar}",
                shape_id=control.shape.id,
                penpot=True,
            )
        return value_type

    def _check_format_type(
        self,
        ctx: _ScreenContext,
        control: _Control,
        name: str,
        value_type: str | None,
        jtype: JavaType,
    ) -> None:
        accepted = FORMAT_COMPATIBLE.get(value_type or "")
        if accepted is None or jtype.render() in accepted:
            return
        self._yaml_error(
            f"{ctx.name}.state.{name}: tip '{jtype.render()}', ama tasarımdaki biçim "
            f"'{control.assignment.flag('format')}' bir {value_type} bekliyor",
            "screens",
            ctx.key,
            "state",
            name,
            "type",
        )

    def _variant_enum(self, shape: Shape) -> str | None:
        component = self.package.find_component(shape, self.file)
        if not component or not component.get("variantId"):
            return None
        variant_id = component["variantId"]
        source = self.package.file(str(shape.get("componentFile") or self.file.id)) or self.file
        values: list[str] = []
        for record in source.components.values():
            if record.get("variantId") != variant_id or record.get("deleted"):
                continue
            for prop in record.get("variantProperties") or []:
                if (
                    isinstance(prop, dict)
                    and str(prop.get("name", "")).lower() in STATE_PROPERTY_NAMES
                ):
                    value = str(prop.get("value", ""))
                    if value.lower() in INTERACTION_STATES:
                        continue  # Ek A rule 8: these become pseudo-classes, not values
                    if value and value not in values:
                        values.append(value)
        return f"enum[{', '.join(values)}]" if values else None

    def _fields_and_actions(
        self, ctx: _ScreenContext
    ) -> tuple[list[ir.FieldSpec], list[ir.ActionSpec]]:
        fields: list[ir.FieldSpec] = []
        radio_groups: dict[str, list[_Control]] = defaultdict(list)
        clickables: list[_Control] = []
        for control in ctx.controls:
            role, node = control.assignment.role, control.node
            name = node.java_name or "item"
            if role in TEXT_INPUT_ROLES:
                fields.append(ir.FieldSpec(name, ir.FieldKind.STRING, role, (node.id,)))
            elif role in (Role.CHECKBOX, Role.TOGGLE):
                drawn_on = states.drawn_selected(self.package, self.file, control.shape)
                fields.append(
                    ir.FieldSpec(
                        name,
                        ir.FieldKind.BOOLEAN,
                        role,
                        (node.id,),
                        default="true" if drawn_on else "false",
                    )
                )
            elif role is Role.RADIO:
                radio_groups[camel_case(control.assignment.flag("group") or "selection")].append(
                    control
                )
            elif role in (Role.COMBO, Role.LIST, Role.TABLE):
                fields.append(self._collection_field(ctx, control, name))
            elif role is Role.DATE:
                fields.append(ir.FieldSpec(name, ir.FieldKind.DATE, role, (node.id,)))
            elif role in (Role.SLIDER, Role.PROGRESS):
                fields.append(
                    ir.FieldSpec(name, ir.FieldKind.DOUBLE, role, (node.id,), default="0")
                )
            elif role is Role.IMAGE:
                fields.append(ir.FieldSpec(name, ir.FieldKind.URI, role, (node.id,)))
            elif role is Role.LABEL:
                if name in RESERVED_IDS:
                    continue
                value_type = self._format_type(ctx, control, name)
                if name in ctx.config.state:
                    jtype, update, rate = self._state_type(ctx, name, value_type or "String")
                    self._check_format_type(ctx, control, name, value_type, jtype)
                    fields.append(
                        ir.FieldSpec(
                            name,
                            ir.FieldKind.STATE,
                            role,
                            (node.id,),
                            _plain_text(node),
                            jtype,
                            update,
                            rate,
                        )
                    )
                elif value_type in LABEL_KINDS:
                    fields.append(
                        ir.FieldSpec(
                            name,
                            LABEL_KINDS[value_type],
                            role,
                            (node.id,),
                            default=_sample_number(_plain_text(node), value_type),
                        )
                    )
                else:
                    fields.append(
                        ir.FieldSpec(
                            name, ir.FieldKind.STRING, role, (node.id,), default=_plain_text(node)
                        )
                    )
            elif role is Role.STATUS:
                default = self._variant_enum(control.shape) or "enum[ON, OFF]"
                jtype, update, rate = self._state_type(ctx, name, default)
                drawn = constant_case(_drawn_state(node), fallback="")
                if drawn not in jtype.enum_values:
                    drawn = ""
                fields.append(
                    ir.FieldSpec(
                        name, ir.FieldKind.STATE, role, (node.id,), drawn, jtype, update, rate
                    )
                )
                if control.assignment.flag("clickable") or name in ctx.config.actions:
                    clickables.append(control)
            elif role is Role.SWITCH:
                jtype, update, rate = self._state_type(ctx, name, "boolean")
                if jtype.name not in ("boolean", "Boolean"):
                    self._yaml_error(
                        f"{ctx.name}.state.{name}: switch yalnızca boolean olabilir "
                        f"({jtype.name} verildi); başka değerler için status kullanın",
                        "screens",
                        ctx.key,
                        "state",
                        name,
                        "type",
                    )
                    jtype = JavaType("boolean")
                drawn = "true" if states.fold(_drawn_state(node)) in states.TRUE_WORDS else ""
                fields.append(
                    ir.FieldSpec(
                        name, ir.FieldKind.STATE, role, (node.id,), drawn, jtype, update, rate
                    )
                )
                clickables.append(control)
            elif role in CLICKABLE_ROLES:
                clickables.append(control)
        for group, members in sorted(radio_groups.items()):
            fields.append(
                ir.FieldSpec(
                    group,
                    ir.FieldKind.SELECTION,
                    Role.RADIO,
                    tuple(m.node.id for m in members),
                    options=tuple(m.node.java_name or "" for m in members),
                )
            )
        known = {f.java_name for f in fields}
        for state_name in sorted(ctx.config.state):
            if state_name not in known:
                jtype, update, rate = self._state_type(ctx, state_name, "String")
                fields.append(
                    ir.FieldSpec(state_name, ir.FieldKind.STATE, None, (), "", jtype, update, rate)
                )
        actions = [self._action(ctx, control, fields) for control in clickables]
        handled = {c.node.java_name for c in clickables}
        for action_name in ctx.config.actions:
            if action_name not in handled:
                self._yaml_error(
                    f"{ctx.name}.actions.{action_name}: ekranda bu kimlikle buton, link, switch "
                    "ya da status yok",
                    "screens",
                    ctx.key,
                    "actions",
                    action_name,
                )
        for collection_name in ctx.config.collections:
            if not any(
                f.java_name == collection_name and f.kind is ir.FieldKind.COLLECTION for f in fields
            ):
                self._yaml_error(
                    f"{ctx.name}.collections.{collection_name}: ekranda bu kimlikle combo, list "
                    "ya da table yok",
                    "screens",
                    ctx.key,
                    "collections",
                    collection_name,
                )
        return fields, actions

    def _navigation(self, ctx: _ScreenContext, control: _Control) -> ir.Navigation | None:
        shapes = [
            control.shape,
            *[
                s
                for s in ctx.page.walk(control.shape)
                if s is not control.shape and (ctx.page.id, s.id) not in self.assignments
            ],
        ]
        for shape in shapes:
            for interaction in shape.interactions:
                if interaction.get("eventType") != "click":
                    continue
                action = interaction.get("actionType")
                destination = interaction.get("destination")
                target = self.screen_names.get(str(destination)) if destination else None
                where = ctx.page.describe(shape)
                if action == "prev-screen":
                    return ir.Navigation(ir.NavigationKind.BACK)
                if action == "close-overlay":
                    # no destination: the overlay the link is in, which is this screen
                    own = None if ctx.part else ctx.name
                    return ir.Navigation(ir.NavigationKind.CLOSE_DIALOG, target or own)
                if action == "open-url":
                    return ir.Navigation(
                        ir.NavigationKind.OPEN_URL, url=str(interaction.get("url", ""))
                    )
                if action in ("navigate", "open-overlay", "toggle-overlay"):
                    if target is None:
                        self.diagnostics.warn(
                            "navigation-target",
                            f"'{shape.name}' bağının hedefi bir ekran değil; bağ yok sayıldı",
                            where,
                            hint="hedef board'u 'screen:Ad' ya da 'dialog:Ad' olarak adlandırın",
                            shape_id=shape.id,
                            penpot=True,
                        )
                        continue
                    if action == "navigate":
                        return ir.Navigation(ir.NavigationKind.GO_TO, target)
                    kind = (
                        ir.NavigationKind.OPEN_DIALOG
                        if action == "open-overlay"
                        else ir.NavigationKind.TOGGLE_DIALOG
                    )
                    placement = None
                    if target in self.windows:
                        self.diagnostics.info(
                            "overlay-window",
                            f"'{target}' ayrı pencerede açılıyor (p2fx.yaml window); bağın "
                            "overlay konumu ve karartması kullanılmadı",
                            where,
                            shape_id=shape.id,
                        )
                    else:
                        placement = self._placement(ctx, shape, interaction)
                    return ir.Navigation(kind, target, overlay=placement)
        return None

    def _placement(
        self, ctx: _ScreenContext, shape: Shape, interaction: dict[str, Any]
    ) -> ir.OverlayPlacement:
        """Penpot's calc-overlay-position (common/types/shape/interactions.cljc): a manual
        position is an offset from the frame of the link's shape (the shape itself when it
        is a board); the other positions align the overlay inside `positionRelativeTo`,
        or inside the window when that is the screen or missing."""
        position = str(interaction.get("overlayPosType") or "center")
        if position not in ir.OVERLAY_POSITIONS:
            self.diagnostics.warn(
                "value-unknown",
                f"tanınmayan overlay konumu '{position}'; ortalandı",
                ctx.page.describe(shape),
                shape_id=shape.id,
            )
            position = "center"
        x = y = 0.0
        if position == "manual":
            frame = shape if shape.type == "frame" else ctx.page.shapes.get(shape.frame_id or "")
            anchor = self._anchor(ctx, frame)
            offset = interaction.get("overlayPosition")
            if isinstance(offset, dict):
                x, y = convert.num(offset.get("x")), convert.num(offset.get("y"))
        else:
            relative = interaction.get("positionRelativeTo")
            anchor = self._anchor(ctx, ctx.page.shapes.get(str(relative)) if relative else None)
        return ir.OverlayPlacement(
            position,
            anchor,
            x,
            y,
            dimmed=interaction.get("backgroundOverlay") is True,
            close_outside=interaction.get("closeClickOutside") is True,
        )

    def _anchor(self, ctx: _ScreenContext, shape: Shape | None) -> str | None:
        """The drawn node an overlay is placed against: `shape`, or the control around it
        (a control's parts are not separate nodes). None: the screen itself, or a shape
        outside it."""
        if shape is None:
            return None
        chain = ctx.page.ancestry(shape)
        ids = [s.id for s in chain]
        if ctx.board.id not in ids:
            return None
        inside = chain[ids.index(ctx.board.id) + 1 :]
        for part in inside:
            assignment = self.assignments.get((ctx.page.id, part.id))
            if assignment is not None and assignment.role not in CONTAINER_ROLES:
                return part.id
        return inside[-1].id if inside else None

    def _action(
        self, ctx: _ScreenContext, control: _Control, fields: list[ir.FieldSpec]
    ) -> ir.ActionSpec:
        role, node = control.assignment.role, control.node
        ident = node.java_name or "action"
        cfg: ActionConfig | None = ctx.config.actions.get(ident)
        path = ("screens", ctx.key, "actions", ident)
        navigation = self._navigation(ctx, control) if role in CLICKABLE_ROLES else None
        if role is Role.SWITCH:
            java_name, kind = f"request{ident[:1].upper()}{ident[1:]}", ir.ActionKind.COMMAND
        elif role is Role.STATUS:
            java_name, kind = f"press{ident[:1].upper()}{ident[1:]}", ir.ActionKind.COMMAND
        else:
            java_name = ident
            kind = ir.ActionKind.NAVIGATION if navigation else ir.ActionKind.BACKEND
        if cfg is not None:
            kind = ir.ActionKind(cfg.kind)
            if kind is ir.ActionKind.NAVIGATION and navigation is None:
                self._yaml_error(
                    f"{ctx.name}.actions.{ident}: kind navigation ama Penpot'ta prototip bağı yok",
                    *path,
                    "kind",
                )
                kind = ir.ActionKind.BACKEND
        request: tuple[ir.DataField, ...] = ()
        if kind in (ir.ActionKind.BACKEND, ir.ActionKind.COMMAND):
            value_fields = {f.java_name: f for f in fields if _is_input(f)}
            if role is Role.SWITCH:
                state = next((f for f in fields if f.java_name == ident), None)
                request = (
                    ir.DataField(
                        "value", state.type if state and state.type else JavaType("boolean")
                    ),
                )
            elif cfg is not None and cfg.request is not None:
                chosen = []
                for index, name in enumerate(cfg.request):
                    spec = value_fields.get(name)
                    if spec is None:
                        self._yaml_error(
                            f"{ctx.name}.actions.{ident}.request: '{name}' ekranda bir giriş "
                            "alanı değil",
                            *path,
                            "request",
                            index,
                            hint=f"ekrandaki alanlar: {', '.join(sorted(value_fields)) or 'yok'}",
                        )
                        continue
                    chosen.append(spec)
                request = tuple(_data_field(f) for f in chosen)
            elif role in CLICKABLE_ROLES:
                in_form = [f for f in fields if _is_input(f) and _form_of(ctx, f) == control.form]
                scope = in_form if control.form is not None else [f for f in fields if _is_input(f)]
                request = tuple(_data_field(f) for f in scope)
        response: tuple[ir.DataField, ...] = ()
        on_success = None
        if cfg is not None:
            response = self._data_fields(cfg.response, (*path, "response"))
            if cfg.onSuccess is not None:
                on_success = self._screen_ref(cfg.onSuccess)
                if on_success is None:
                    self._yaml_error(
                        f"{ctx.name}.actions.{ident}.onSuccess: '{cfg.onSuccess}' adlı ekran yok",
                        *path,
                        "onSuccess",
                        hint=f"ekranlar: {', '.join(sorted(set(self.screen_names.values())))}",
                    )
        return ir.ActionSpec(
            java_name=java_name,
            kind=kind,
            node_ids=(node.id,),
            request=request,
            response=response,
            navigation=navigation if kind is ir.ActionKind.NAVIGATION else None,
            on_success=on_success,
        )

    def _collection_field(self, ctx: _ScreenContext, control: _Control, name: str) -> ir.FieldSpec:
        """A combo, list or table: its items, columns and sample rows (ADR-014)."""
        role, node = control.assignment.role, control.node
        cfg = ctx.config.collections.get(name)
        path = ("screens", ctx.key, "collections", name)
        where = ctx.page.describe(control.shape)
        found = (
            rows.table(node)
            if role is Role.TABLE
            else rows.listing(node)
            if role is Role.LIST
            else rows.combo(node)
        )
        if found.loose_cells:
            self.diagnostics.warn(
                "cells-without-row",
                f"'{ctx.name}' ekranında '{role}:{name}' içindeki metinler satır board'larına "
                "alınmamış; her metin ayrı bir satır olur ve kolonlar kaybolur",
                where,
                hint="başlığı ve her satırı kendi board'una koyun; tablonun adını (başlık "
                "yazısı) tablonun dışına alın",
                shape_id=node.id,
                penpot=True,
            )
        for message in found.notes:
            self.diagnostics.info(
                "collection-design", f"'{name}': {message}", where, shape_id=node.id, penpot=True
            )
        options = list(cfg.options) if cfg and cfg.options else []
        flag = control.assignment.flag("options")
        if flag and not options:
            options = [o.strip() for o in flag.split("|") if o.strip()]
        if options and role is not Role.COMBO:
            self.diagnostics.warn(
                "options-not-combo",
                f"'{name}': sabit seçenekler (options) yalnızca combo için; yok sayıldı",
                where,
                shape_id=node.id,
            )
            options = []
        columns = list(found.columns)
        if cfg and cfg.item:
            try:
                item = parse_type(cfg.item, self.user_types)
            except TypeError_ as exc:
                self._yaml_error(f"{ctx.name}.collections.{name}: {exc}", *path, "item")
                item = JavaType("String")
            columns = self._fit_columns(columns, item, name, where)
        elif columns and any(c.field for c in columns):
            item = self._row_type(ctx, name, [c.field for c in columns])
        else:
            item = JavaType("String")
        samples = tuple(s[: len(columns)] if columns else s[:1] for s in found.samples)
        collection = ir.Collection(
            columns=tuple(columns),
            template_id=found.template_id,
            header_id=found.header_id,
            row_ids=tuple(found.row_ids),
            samples=tuple((o,) for o in options) if options else samples,
            fixed=bool(options),
            selected=(
                found.samples[0][0]
                if options and found.samples and found.samples[0][0] in options
                else None
            ),
            source=cfg.source if cfg else None,
            live=bool(cfg and cfg.update == "live"),
            max_rate=cfg.maxRate if cfg else 30,
        )
        return ir.FieldSpec(
            name, ir.FieldKind.COLLECTION, role, (node.id,), type=item, collection=collection
        )

    def _fit_columns(
        self, columns: list[ir.Column], item: JavaType, name: str, where: str
    ) -> list[ir.Column]:
        """Columns of a p2fx.yaml item type: by name, then by position (ADR-014)."""
        if not columns:
            return columns
        if not item.user:
            return [replace(columns[0], field="")]  # the item itself
        members = [camel_case(m) for m in self.config.types.get(item.name, {})]
        out: list[ir.Column] = []
        free = [m for m in members if m not in {c.field for c in columns}]
        for column in columns:
            if column.field in members:
                out.append(column)
            elif free:
                out.append(replace(column, field=free.pop(0)))
            else:
                self.diagnostics.warn(
                    "column-unknown",
                    f"'{name}': '{column.title or column.field}' kolonu {item.name} tipinde yok; "
                    "kolon çizilmedi",
                    where,
                    shape_id=column.node_id,
                )
        return out

    def _row_type(self, ctx: _ScreenContext, name: str, members: list[str]) -> JavaType:
        """A contract class for the rows of a designed table or list: String members."""
        taken = self.user_types | {t.name for t in self.row_types}
        type_name = pascal_case(name) + "Row"
        if type_name in taken:
            type_name = ctx.name + type_name
        n = 2
        while type_name in taken:
            type_name, n = f"{ctx.name}{pascal_case(name)}Row{n}", n + 1
        fields = tuple(ir.DataField(m, JavaType("String")) for m in members if m)
        self.row_types.append(ir.TypeSpec(type_name, fields))
        return JavaType(type_name, user=True)

    def _load(
        self, ctx: _ScreenContext, fields: list[ir.FieldSpec]
    ) -> tuple[tuple[ir.DataField, ...], list[ir.FieldSpec]]:
        """The screen's load response; collections without one get it implicitly, one list
        per collection (ADR-014). Returns the response and the fields with their source."""
        key = ctx.key
        filled = [f for f in fields if f.collection and not f.collection.fixed]
        if ctx.config.load is None:
            load = tuple(
                ir.DataField(f.collection.source or f.java_name, JavaType("List", (f.type,)))
                for f in filled
                if f.collection and f.type
            )
            if len({d.name for d in load}) != len(load):
                self._yaml_error(
                    f"{ctx.name}.collections: iki koleksiyon aynı source alanını kullanıyor",
                    "screens",
                    key,
                    "collections",
                )
            out = [
                replace(
                    f,
                    collection=replace(f.collection, source=f.collection.source or f.java_name),
                )
                if f in filled and f.collection
                else f
                for f in fields
            ]
            return load, out
        load = self._data_fields(ctx.config.load.response, ("screens", key, "load", "response"))
        by_name = {d.name: d for d in load}
        out = []
        for f in fields:
            if f not in filled or f.collection is None:
                out.append(f)
                continue
            source = f.collection.source
            if source is None and f.java_name in by_name:
                source = f.java_name
            if source is not None and source not in by_name:
                self._yaml_error(
                    f"{ctx.name}.collections.{f.java_name}.source: load cevabında '{source}' yok",
                    "screens",
                    key,
                    "collections",
                    f.java_name,
                    "source",
                    hint=f"load cevabındaki alanlar: {', '.join(sorted(by_name)) or 'yok'}",
                )
                source = None
            elif source is not None and by_name[source].type != JavaType(
                "List", (f.type or JavaType("String"),)
            ):
                expected = f"List<{f.type.render() if f.type else 'String'}>"
                self._yaml_error(
                    f"{ctx.name}.load.response.{source}: '{f.java_name}' için tipi "
                    f"{expected} olmalı",
                    "screens",
                    key,
                    "load",
                    "response",
                    source,
                )
                source = None
            if source is None:
                self.diagnostics.info(
                    "collection-unfilled",
                    f"'{ctx.name}.{f.java_name}' load ile dolmuyor; kendi kodunuzla doldurun",
                    ctx.page.describe(ctx.board),
                    shape_id=f.node_ids[0],
                )
            out.append(replace(f, collection=replace(f.collection, source=source)))
        return load, out

    def _data_fields(
        self, raw: dict[str, str], path: tuple[str | int, ...]
    ) -> tuple[ir.DataField, ...]:
        out = []
        for name, expr in raw.items():
            try:
                out.append(ir.DataField(camel_case(name), parse_type(expr, self.user_types)))
            except TypeError_ as exc:
                self._yaml_error(f"{'.'.join(str(p) for p in path[1:])}.{name}: {exc}", *path, name)
        return tuple(out)

    def _check_members(
        self, ctx: _ScreenContext, fields: list[ir.FieldSpec], actions: list[ir.ActionSpec]
    ) -> None:
        idents: dict[str, list[_Control]] = defaultdict(list)
        for control in ctx.controls:
            idents[control.node.java_name or ""].append(control)
        for name, controls in sorted(idents.items()):
            if len(controls) > 1:
                listing = "; ".join(
                    f"{ctx.page.describe(c.shape)} (id:{c.shape.id})" for c in controls
                )
                self.diagnostics.error(
                    "id-duplicate",
                    f"'{ctx.name}' ekranında '{name}' kimliği {len(controls)} kez geçiyor: "
                    f"{listing}",
                    hint="her etkileşimli öğeye ekran içinde tek bir kimlik verin",
                    shape_id=controls[1].shape.id,
                    penpot=True,
                )
        members: dict[str, str] = {"errorMessage": "ayrılmış özellik"}
        entries = [(f.java_name, f"alan ({f.role or 'state'})") for f in fields]
        for action in actions:
            entries.append((action.java_name, "eylem metodu"))
            if action.kind in (ir.ActionKind.BACKEND, ir.ActionKind.COMMAND):
                entries.append(
                    (f"{action.java_name}Running", f"'{action.java_name}' eyleminin durum özelliği")
                )
        for name, what in entries:
            if name in members and name != "errorMessage":
                self.diagnostics.error(
                    "member-collision",
                    f"'{ctx.name}' ekranında '{name}' adı iki kez üretilecek: {members[name]} ve "
                    f"{what}",
                    hint="kimliklerden birini değiştirin",
                    penpot=True,
                )
            members.setdefault(name, what)

    # -- design-level ------------------------------------------------------------------

    def _types(self) -> tuple[ir.TypeSpec, ...]:
        specs = []
        for name, members in self.config.types.items():
            specs.append(
                ir.TypeSpec(pascal_case(name), self._data_fields(members, ("types", name)))
            )
        return (*specs, *self.row_types)

    def _colors(self) -> tuple[tuple[str, ir.Color], ...]:
        out: dict[str, ir.Color] = {}

        def put(name: str, value: ir.Color) -> None:
            key, n = name, 2
            while key in out:
                key, n = f"{name}-{n}", n + 1
            out[key] = value

        for record in self.file.colors.values():
            c = convert.color(record.get("color"), record.get("opacity", 1))
            if c is not None:
                put(
                    kebab_case(
                        f"{record.get('path', '')} {record.get('name', '')}", fallback="color"
                    ),
                    c,
                )
        tokens = self.file.tokens or TokenLibrary()
        resolved = tokens.resolve_active(self.diagnostics, f"dosya '{self.file.name}' tokens.json")
        active = tokens.active_tokens()
        for name, value in resolved.items():
            if active[name].type == "color":
                c = convert.color(value) if isinstance(value, str) else None
                if c is not None:
                    put(kebab_case(name, fallback="color"), c)
        return tuple(out.items())

    def _font_folders(self) -> list[tuple[Path, tuple[str | int, ...]]]:
        """`fonts:` folders of p2fx.yaml and, when present, `fonts/` beside it."""
        base = self.config_file.path.parent if self.config_file.path else None
        if base is None:
            return []
        folders: list[tuple[Path, tuple[str | int, ...]]] = []
        for family, folder in sorted(self.config.fonts.items()):
            path = (base / folder).resolve()
            if not path.is_dir():
                self.diagnostics.warn(
                    "font-folder",
                    f"'{family}' için yazı tipi klasörü yok: {folder}",
                    self.config_file.where("fonts", family),
                )
            folders.append((path, ("fonts", family)))
        default = (base / "fonts").resolve()
        if default.is_dir() and all(f != default for f, _ in folders):
            folders.append((default, ()))
        return folders

    def _fonts(
        self, screens: list[ir.Screen]
    ) -> tuple[tuple[ir.FontUse, ...], tuple[ir.FontFile, ...]]:
        """SPEC 5.2: each designed (family, weight, slant) mapped to a font file, if any."""
        faces: list[fonts.FontFace] = []
        data: dict[str, bytes] = {}
        for folder, _where in self._font_folders():
            for name, content in fonts.scan(folder):
                if name in data:
                    continue  # the same file name in two folders: the first wins
                face = fonts.read_face(content, name)
                if face is None:
                    self.diagnostics.warn(
                        "font-unreadable", f"yazı tipi dosyası okunamadı: {folder / name}"
                    )
                    continue
                faces.append(face)
                data[name] = content
        uses: list[ir.FontUse] = []
        missing: dict[str, list[str]] = {}
        variable: set[str] = set()
        for family, weight, italic in used_fonts(screens):
            face = fonts.match(faces, family, weight, italic)
            if face is None:
                missing.setdefault(family, []).append(f"{weight}{' italik' if italic else ''}")
                uses.append(ir.FontUse(family, weight, italic, family, weight >= 600, italic))
                continue
            if face.variable:
                variable.add(face.file_name)
            if face.weight != weight or face.italic != italic:
                self.diagnostics.warn(
                    "font-weight",
                    f"'{family}' {weight}{' italik' if italic else ''} için dosya yok; "
                    f"en yakını kullanıldı: {face.file_name} ({face.weight})",
                )
            uses.append(
                ir.FontUse(
                    family,
                    weight,
                    italic,
                    face.family,
                    face.css_bold,
                    face.italic,
                    face.file_name,
                )
            )
        for family, weights in sorted(missing.items()):
            # info, not a warning: the font may be installed on the target machine
            self.diagnostics.info(
                "font-missing",
                f"'{family}' yazı tipi dosyası yok ({', '.join(weights)}); hedef makinede "
                "kurulu değilse sistem yazı tipi kullanılır ve metin boyutları değişir",
                hint=f"'{family}' TTF/OTF dosyalarını p2fx.yaml yanındaki fonts/ klasörüne "
                f"koyun (ya da p2fx.yaml: fonts: {{ {family}: klasör/ }})",
            )
        for name in sorted(variable):
            self.diagnostics.warn(
                "font-variable",
                f"{name} değişken yazı tipi; JavaFX yalnızca varsayılan ağırlığını çizer",
                hint="ağırlık başına statik TTF dosyalarını kullanın",
            )
        used = {u.file_name for u in uses if u.file_name}
        files = tuple(ir.FontFile(n, data[n]) for n in sorted(used))
        return tuple(uses), files

    def _images(self, screens: list[ir.Screen]) -> tuple[ir.ImageAsset, ...]:
        """Images used by image fills: bundled when JavaFX can decode them (SPEC 5.2)."""
        wanted: dict[str, str] = {}  # object id -> where it is used first
        for screen in screens:
            for node in screen.root.walk():
                for paint in node.style.fills:
                    if paint.image and paint.image not in wanted:
                        wanted[paint.image] = f"{screen.name} / {node.name}"
        data = read_objects(self.package, sorted(wanted))
        assets = []
        for object_id in sorted(wanted):
            obj = self.package.objects.get(object_id)
            kind = obj.content_type if obj else ""
            extension = IMAGE_TYPES.get(kind)
            if object_id not in data:
                self.diagnostics.warn(
                    "image-missing", "görsel pakette yok; yer tutucu çizilecek", wanted[object_id]
                )
            elif extension is None:
                self.diagnostics.warn(
                    "image-format",
                    f"görsel biçimi JavaFX'te açılmıyor ({kind or 'bilinmiyor'}); yer tutucu "
                    "çizilecek",
                    wanted[object_id],
                    hint="görseli Penpot'ta PNG ya da JPEG olarak yeniden yükleyin",
                )
            else:
                assets.append(ir.ImageAsset(object_id, extension, data[object_id]))
        return tuple(assets)

    def _screen_ir(self, ctx: _ScreenContext, *, dialog: bool = False) -> ir.Screen:
        page, board, name = ctx.page, ctx.board, ctx.name
        root = self._node(page, board, None, ctx, None)
        fields, actions = self._fields_and_actions(ctx)
        self._check_members(ctx, fields, actions)
        self._check_nested_controls(ctx)
        self._check_state_content(ctx)
        load, fields = self._load(ctx, fields)
        if any(
            a.kind in (ir.ActionKind.BACKEND, ir.ActionKind.COMMAND) for a in actions
        ) and not any(c.node.java_name == "errorMessage" for c in ctx.controls):
            self.diagnostics.info(
                "no-error-label",
                f"'{name}' ekranında label:errorMessage yok; backend hataları ekranda görünmeyecek",
                page.describe(board),
                hint="ekrana 'label:errorMessage' adlı bir metin ekleyin",
                shape_id=board.id,
                penpot=True,
            )
        background = page.background if not ctx.part else None
        return ir.Screen(
            name=name,
            constant=constant_case(name),
            penpot_id=board.id,
            page=page.name,
            board=board.name,
            dialog=dialog,
            page_id=page.id,
            root=root,
            fields=tuple(fields),
            actions=tuple(actions),
            load=load,
            background=convert.color(background) if background else None,
            part=ctx.part,
            window=self.windows.get(name) if dialog else None,
        )

    def _parts(self, screen_names: set[str]) -> list[ir.Screen]:
        """One part per include name, built from its first occurrence; a part may include
        another part. Later occurrences that differ are reported (SPEC 3.1)."""
        parts: list[ir.Screen] = []
        built: dict[str, tuple[Page, Shape]] = {}
        index = 0
        while index < len(self.include_uses):
            page, shape, name, screen = self.include_uses[index]
            index += 1
            if name in built:
                first_page, first = built[name]
                if _signature(first_page, first) != _signature(page, shape):
                    self.diagnostics.warn(
                        "include-differs",
                        f"'{name}' parçası '{screen}' içinde ilk kullanımından farklı; "
                        "her yerde ilki gösterilecek",
                        page.describe(shape),
                        hint="parçanın bütün kullanımlarını aynı bileşenin kopyası yapın",
                        shape_id=shape.id,
                        penpot=True,
                    )
                continue
            built[name] = (page, shape)
            if name in screen_names:
                self.diagnostics.error(
                    "include-name",
                    f"'{name}' hem ekran hem include parçası adı",
                    page.describe(shape),
                    hint="parçaya ekranlardan farklı bir ad verin",
                    shape_id=shape.id,
                    penpot=True,
                )
                continue
            config = self.config.screens.get(name) or ScreenConfig()
            if config.window:
                self._yaml_error(
                    f"screens.{name}.window: '{name}' bir include parçası; ayrı pencerede "
                    "yalnızca dialog'lar açılır",
                    "screens",
                    name,
                    "window",
                )
            ctx = _ScreenContext(page, shape, name, config, name, part=True)
            parts.append(self._screen_ir(ctx))
        return parts

    def _start_screen(self, screens: list[ir.Screen]) -> str:
        start = self.config.project.startScreen
        if start is not None:
            resolved = self._screen_ref(start)
            if resolved is not None:
                return resolved
            self._yaml_error(
                f"project.startScreen: '{start}' adlı ekran yok", "project", "startScreen"
            )
        flows = [
            self.screen_names.get(str(flow.get("startingFrame")))
            for page in self.file.pages
            for flow in page.flows
        ]
        regular = [s.name for s in screens if not s.dialog and not s.part]
        # Penpot starts a flow at any board with a link, dialogs too: prefer a real screen
        candidates = [n for n in flows if n in regular] or regular or [n for n in flows if n]
        return candidates[0] if candidates else screens[0].name if screens else "Main"

    def _accepted(self, board_id: str, screen: bool) -> dict[str, str]:
        """Old Java names of one screen p2fx.yaml may still use -> new name."""
        return {
            r.old: r.new for r in self.yaml_renames if r.board_id == board_id and r.screen == screen
        }

    def _screen_key(self, board: Shape, name: str, assignment: Assignment) -> str:
        """The key under `screens:`; after an accepted rename the old name still works."""
        if name in self.config.screens:
            return name
        for old in self._accepted(board.id, screen=True):
            if old in self.config.screens:
                self._warn_yaml(board.id, old, name, "screens", old)
                return old
        return assignment.ident

    def _renamed_config(self, board: Shape, key: str) -> ScreenConfig:
        """SPEC 6: after --accept-renames, old names in p2fx.yaml are read as the new ones
        (p2fx.yaml is the user's: it is never rewritten) and each use is reported."""
        config = self.config.screens.get(key) or ScreenConfig()
        renames = self._accepted(board.id, screen=False)
        if not renames:
            return config

        def renamed(mapping: dict[str, Any], section: str) -> dict[str, Any]:
            out: dict[str, Any] = {}
            for name, value in mapping.items():
                new = renames.get(name)
                if new is not None and new not in mapping:
                    self._warn_yaml(board.id, name, new, "screens", key, section, name)
                out[new if new is not None and new not in mapping else name] = value
            return out

        actions: dict[str, ActionConfig] = {}
        for name, original in renamed(config.actions, "actions").items():
            action = original
            if action.request is not None:
                request = []
                for index, field_name in enumerate(action.request):
                    new = renames.get(field_name)
                    if new is not None:
                        old_name = next((o for o, n in renames.items() if n == name), name)
                        self._warn_yaml(
                            board.id,
                            field_name,
                            new,
                            *("screens", key, "actions", old_name, "request", index),
                        )
                    request.append(new or field_name)
                action = action.model_copy(update={"request": request})
            actions[name] = action
        return config.model_copy(
            update={
                "actions": actions,
                "state": renamed(config.state, "state"),
                "collections": renamed(config.collections, "collections"),
            }
        )

    def _warn_yaml(self, board_id: str, old: str, new: str, *path: str | int) -> None:
        for r in self.yaml_renames:
            if r.board_id == board_id and r.old == old:
                self.used_aliases[f"{r.page_id}/{r.shape_id}"] = old
        self.diagnostics.warn(
            "rename-yaml",
            f"p2fx.yaml hâlâ eski adı kullanıyor: {old} → {new}",
            self.config_file.where(*path),
            hint=f"'{old}' yerine '{new}' yazın",
        )

    def _check_config_screens(self) -> None:
        parts = {name for _, _, name, _ in self.include_uses}
        for key in self.config.screens:
            if key not in self.screen_aliases and key not in parts:
                self._yaml_error(
                    f"screens: '{key}' adlı ekran tasarımda yok",
                    "screens",
                    key,
                    hint=f"ekranlar: {', '.join(sorted(set(self.screen_names.values()))) or 'yok'}",
                )

    def run(self) -> Analysis:
        self._resolve_overrides()
        self._assign_roles()
        self._apply_pins()
        found = self._find_screens()
        if not found:
            boards = [f"{p.name}/{b.name}" for p in self.file.pages for b in p.top_level_boards()]
            self.diagnostics.error(
                "no-screens",
                "Tasarımda ekran bulunamadı",
                f"dosya '{self.file.name}'",
                hint="sayfanın en üst seviyesindeki board'ları 'screen:Ad' olarak adlandırın "
                "ya da p2fx.yaml overrides ile rol verin. Üst düzey board'lar: "
                + ", ".join(boards[:10]),
                penpot=True,
            )
        named = self._register_screens(found)
        screens: list[ir.Screen] = []
        screen_shapes: dict[str, tuple[Page, Shape]] = {}
        contexts: list[tuple[_ScreenContext, bool]] = []
        for page, board, assignment, name in named:
            key = self._screen_key(board, name, assignment)
            ctx = _ScreenContext(page, board, name, self._renamed_config(board, key), key)
            dialog = assignment.role is Role.DIALOG
            contexts.append((ctx, dialog))
            if ctx.config.window and not dialog:
                self._yaml_error(
                    f"screens.{key}.window: '{name}' bir dialog değil; ayrı pencerede yalnızca "
                    "dialog'lar açılır",
                    "screens",
                    key,
                    "window",
                )
            elif ctx.config.window:
                self.windows[name] = ctx.config.window
        # every dialog's window is known before links to it are read
        for ctx, dialog in contexts:
            screens.append(self._screen_ir(ctx, dialog=dialog))
            screen_shapes[ctx.name] = (ctx.page, ctx.board)
        screens += self._parts({s.name for s in screens})
        self._check_config_screens()
        project = self.config.project
        design = ir.Design(
            project=ir.ProjectSpec(
                group_id=project.groupId,
                artifact_id=project.artifactId,
                package=project.package,
                name=project.name or self.file.name,
                javafx_version=project.javafxVersion,
                javafx_sdk=project.javafxSdk,
                start_screen=self._start_screen(screens),
            ),
            screens=tuple(screens),
            types=self._types(),
            colors=self._colors(),
        )
        font_uses, font_files = self._fonts(screens)
        design = replace(
            design, fonts=font_uses, font_files=font_files, images=self._images(screens)
        )
        return Analysis(
            self.package,
            self.file,
            self.config_file,
            design,
            self.diagnostics,
            self.assignments,
            screen_shapes,
            self.renames,
            dict(sorted(self.used_aliases.items())),
        )


def _signature(page: Page, shape: Shape) -> tuple[Any, ...]:
    """Layer names and types of a subtree: equal for copies of the same part."""
    return (
        shape.name,
        shape.type,
        tuple(_signature(page, child) for child in page.children(shape)),
    )


def _is_auto_named(shape: Shape) -> bool:
    """Penpot names text layers after their content; such a name is not a role."""
    content = "".join(str(n.get("text", "")) for n in iter_text_nodes(shape.get("content")))
    return bool(content.strip()) and " ".join(content.split()) == " ".join(shape.name.split())


def _sample_number(text: str, value_type: str) -> str:
    """The design's example value as a Java literal ("154 bar" -> 154.0); "" without one."""
    if value_type == "boolean":
        return "true" if states.fold(text) in states.TRUE_WORDS else "false"
    match = re.search(r"[-+]?\d+(?:[.,]\d+)?", text)
    if not match:
        return ""
    number = float(match.group().replace(",", "."))
    if value_type == "int":
        return str(int(number))
    return repr(number)


def _drawn_state(node: ir.Node) -> str:
    """The State value of the variant the design shows; "" when there is none."""
    return next((v for k, v in node.variant if k.lower() in STATE_PROPERTY_NAMES), "")


def _plain_text(node: ir.Node) -> str:
    for candidate in node.walk():
        if candidate.text is not None and (candidate is node or candidate.role is None):
            return candidate.text.plain
    return ""


def _form_of(ctx: _ScreenContext, spec: ir.FieldSpec) -> str | None:
    for control in ctx.controls:
        if control.node.id in spec.node_ids:
            return control.form
    return None


def _is_input(spec: ir.FieldSpec) -> bool:
    """A value the user enters: labels, progress bars and images are outputs; a combo's
    selection is an input."""
    if spec.kind is ir.FieldKind.COLLECTION:
        return spec.role is Role.COMBO
    return spec.kind in VALUE_KINDS and spec.role not in OUTPUT_ROLES


def _data_field(spec: ir.FieldSpec) -> ir.DataField:
    if spec.kind is ir.FieldKind.COLLECTION:
        return ir.DataField(spec.java_name, spec.type or JavaType("String"))
    return ir.DataField(
        spec.java_name, JavaType(VALUE_KINDS[spec.kind]), sensitive=spec.role is Role.PASSWORD
    )


IMAGE_TYPES: Final = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/gif": "gif",
    "image/bmp": "bmp",
}
BOOL_OPS: Final = frozenset({"union", "difference", "intersection", "exclude"})


def _bool_op(shape: Shape, report: convert.Report) -> str:
    return convert.choice(shape.get("boolType"), BOOL_OPS, "union", "boolType", report)


def used_fonts(screens: list[ir.Screen]) -> list[tuple[str, int, bool]]:
    used: set[tuple[str, int, bool]] = set()
    for screen in screens:
        for node in screen.root.walk():
            if node.text:
                for paragraph in node.text.paragraphs:
                    for run in paragraph.runs:
                        used.add((run.font_family, run.font_weight, run.italic))
    return sorted(used)


def screen_summary(analysis: Analysis) -> list[dict[str, Any]]:
    """Plain data for `inspect` and tests."""
    out = []
    for screen in analysis.design.screens:
        roles: dict[str, int] = defaultdict(int)
        for node in screen.root.walk():
            if node.role and node is not screen.root:
                roles[node.role.value] += 1
        out.append(
            {
                "name": screen.name,
                "dialog": screen.dialog,
                "page": screen.page,
                "board": screen.board,
                "roles": dict(sorted(roles.items())),
                "fields": [f.java_name for f in screen.fields],
                "actions": [(a.java_name, a.kind.value) for a in screen.actions],
            }
        )
    return out


def render_screen_summary(analysis: Analysis) -> str:
    """The screens/roles part of `p2fx inspect`."""
    design = analysis.design
    lines = [f"Ekranlar ({analysis.penpot_file.name}): {len(design.screens)}"]
    for item in screen_summary(analysis):
        kind = "dialog" if item["dialog"] else "ekran"
        start = ", başlangıç" if item["name"] == design.project.start_screen else ""
        lines.append(f"  - {item['name']} ({kind}{start}) [{item['page']} / {item['board']}]")
        roles = ", ".join(f"{role} {count}" for role, count in item["roles"].items())
        lines.append(f"      Roller: {roles or 'yok'}")
        lines.append(f"      Alanlar: {', '.join(item['fields']) or 'yok'}")
        actions = ", ".join(f"{name} ({kind_})" for name, kind_ in item["actions"])
        lines.append(f"      Eylemler: {actions or 'yok'}")
    errors = sum(1 for d in analysis.diagnostics if d.severity.value == "hata")
    warnings = sum(1 for d in analysis.diagnostics if d.severity.value == "uyarı")
    if errors or warnings:
        lines.append(f"  Anlam sorunları: {errors} hata, {warnings} uyarı (ayrıntı: p2fx lint)")
    return "\n".join(lines) + "\n"
