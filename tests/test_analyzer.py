"""Analyzer: screens, roles, fields, actions and the IR (SPEC 3, ADR-005)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from penpot2fx import ir
from penpot2fx.analyzer import Analysis, analyze, render_screen_summary
from penpot2fx.config import ConfigFile, parse_config
from penpot2fx.reader import read_package
from penpot2fx.sample_config import render_sample_config
from penpot_factory import (
    CONTROL_PANEL_YAML,
    LOGIN_YAML,
    WHITE,
    DesignBuilder,
    build_control_panel,
    build_login,
    text_content,
)


def _analyze(builder: DesignBuilder, tmp_path: Path, yaml_text: str = "") -> Analysis:
    package = read_package(builder.write_v1(tmp_path / "d.penpot"))
    return analyze(package, parse_config(yaml_text))


def _screen(analysis: Analysis, name: str) -> ir.Screen:
    screen = analysis.design.screen(name)
    assert screen is not None, [s.name for s in analysis.design.screens]
    return screen


def _codes(analysis: Analysis) -> list[str]:
    return [d.code for d in analysis.diagnostics]


def _errors(analysis: Analysis) -> list[str]:
    return [d.render() for d in analysis.diagnostics if d.severity.value == "hata"]


# --- SPEC Stage 2 acceptance -----------------------------------------------------------


def test_login_acceptance(tmp_path: Path) -> None:
    """Login örneğinde ekran, 2 giriş, 1 buton ve 1 backend eylemi bulunur."""
    analysis = _analyze(build_login(), tmp_path, LOGIN_YAML)
    assert _errors(analysis) == []
    login = _screen(analysis, "Login")
    inputs = [f for f in login.fields if f.role and f.role.value in ("input", "password")]
    assert [f.java_name for f in inputs] == ["username", "password"]
    buttons = [n for n in login.root.walk() if n.role and n.role.value == "button"]
    assert [b.java_name for b in buttons] == ["login"]
    backend = [a for a in login.actions if a.kind is ir.ActionKind.BACKEND]
    assert len(backend) == 1
    action = backend[0]
    assert action.java_name == "login"
    assert [(f.name, f.type.render(), f.sensitive) for f in action.request] == [
        ("username", "String", False),
        ("password", "String", True),
    ]
    assert [(f.name, f.type.render()) for f in action.response] == [("displayName", "String")]
    assert action.on_success == "Dashboard"
    assert analysis.design.project.package == "com.example.login"
    assert analysis.design.project.start_screen == "Login"


def test_login_without_yaml_uses_form_fields(tmp_path: Path) -> None:
    analysis = _analyze(build_login(), tmp_path)
    action = _screen(analysis, "Login").actions[0]
    assert action.kind is ir.ActionKind.BACKEND
    assert [f.name for f in action.request] == ["username", "password"]
    assert action.response == ()
    assert action.on_success is None


def test_error_message_label_is_reserved(tmp_path: Path) -> None:
    login = _screen(_analyze(build_login(), tmp_path), "Login")
    assert "errorMessage" not in [f.java_name for f in login.fields]
    assert any(n.java_name == "errorMessage" for n in login.root.walk())


def test_flex_children_are_in_layout_order(tmp_path: Path) -> None:
    login = _screen(_analyze(build_login(), tmp_path), "Login")
    assert [c.name for c in login.root.children] == ["Hoş geldiniz", "form:credentials"]
    form = login.root.children[1]
    assert [c.name for c in form.children] == [
        "input:username",
        "password:password",
        "button:login",
        "label:errorMessage",
    ]
    assert isinstance(login.root.layout, ir.FlexLayout)
    assert login.root.layout.direction == "column"
    assert login.root.layout.padding == ir.Padding(24, 24, 24, 24)
    assert form.sizing.horizontal == "fill"
    assert form.rect == ir.Rect(24, 66, 352, 220)


def test_style_and_text_in_ir(tmp_path: Path) -> None:
    login = _screen(_analyze(build_login(), tmp_path), "Login")
    button = next(n for n in login.root.walk() if n.java_name == "login")
    assert button.style.fills == (ir.Fill(color=ir.Color("#0066cc")),)
    assert button.style.radii == (6, 6, 6, 6)
    title = login.root.children[0]
    assert title.text is not None
    assert title.text.plain == "Hoş geldiniz"
    assert title.text.paragraphs[0].runs[0].font_weight == 700
    fonts = _analyze(build_login(), tmp_path).design.fonts
    assert [(f.family, f.weight, f.file_name) for f in fonts] == [
        ("Inter", 400, None),
        ("Inter", 700, None),
    ]


def test_analysis_is_deterministic(tmp_path: Path) -> None:
    designs = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        designs.append(_analyze(build_login(), tmp_path / name, LOGIN_YAML))
    assert designs[0].design == designs[1].design
    assert render_screen_summary(designs[0]) == render_screen_summary(designs[1])


# --- ADR-005: live state and commands --------------------------------------------------


def test_control_panel_state_and_commands(tmp_path: Path) -> None:
    analysis = _analyze(build_control_panel(), tmp_path, CONTROL_PANEL_YAML)
    assert _errors(analysis) == []
    panel = _screen(analysis, "ControlPanel")
    fields = {f.java_name: f for f in panel.fields}
    pump = fields["pump"]
    assert pump.kind is ir.FieldKind.STATE
    assert pump.type is not None
    assert pump.type.enum_values == ("ON", "OFF", "FAULT")  # from State= variants
    assert (pump.update, pump.max_rate) == ("event", 30)
    valve = fields["valve"]
    assert valve.type is not None
    assert valve.type.render() == "boolean"
    pressure = fields["pressure"]
    assert pressure.type is not None
    assert (pressure.type.render(), pressure.update, pressure.max_rate) == ("double", "stream", 30)
    assert fields["setpoint"].kind is ir.FieldKind.STRING
    actions = {a.java_name: a for a in panel.actions}
    assert {name: a.kind for name, a in actions.items()} == {
        "pressPump": ir.ActionKind.COMMAND,
        "requestValve": ir.ActionKind.COMMAND,
        "apply": ir.ActionKind.COMMAND,
    }
    assert [f.name for f in actions["requestValve"].request] == ["value"]
    assert [f.name for f in actions["apply"].request] == ["setpoint"]
    label = next(n for n in panel.root.walk() if n.java_name == "pressure")
    assert dict(label.flags) == {"format": "%.1f bar"}


def test_status_without_clickable_has_no_action(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("S")
    page = b.page(f, "P")
    screen = b.add(page, "frame", "screen:Panel", x=0, y=0, w=200, h=100)
    b.add(page, "frame", "status:link", screen, x=0, y=0, w=50, h=20)
    analysis = _analyze(
        b, tmp_path, "screens:\n  Panel:\n    state:\n      link: { type: 'enum[UP, DOWN]' }\n"
    )
    panel = _screen(analysis, "Panel")
    assert panel.actions == ()
    field = panel.fields[0]
    assert field.type is not None
    assert field.type.enum_values == ("UP", "DOWN")


# --- roles, overrides and errors -------------------------------------------------------


def _plain_design() -> DesignBuilder:
    b = DesignBuilder()
    f = b.file("Plain")
    page = b.page(f, "Main")
    board = b.add(page, "frame", "Settings", x=0, y=0, w=300, h=200, fills=WHITE)
    b.add(page, "rect", "Rectangle 12", board, x=10, y=10, w=80, h=30)
    b.add(page, "text", "Save", board, x=20, y=15, w=40, h=20, content=text_content("Save"))
    other = b.add(page, "frame", "Other", x=400, y=0, w=300, h=200)
    b.add(page, "rect", "Rectangle 12", other, x=10, y=10, w=80, h=30)
    return b


def test_overrides_give_roles_without_renaming(tmp_path: Path) -> None:
    yaml_text = """\
overrides:
  "Main/Settings": { role: screen, id: Settings }
  "Settings/Rectangle 12": { role: button, id: save }
"""
    analysis = _analyze(_plain_design(), tmp_path, yaml_text)
    assert _errors(analysis) == []
    settings = _screen(analysis, "Settings")
    assert [a.java_name for a in settings.actions] == ["save"]
    assert analysis.assignments[settings.page_id, settings.penpot_id].source == "override"


def test_ambiguous_override_lists_candidates(tmp_path: Path) -> None:
    yaml_text = 'overrides:\n  "Rectangle 12": { role: button, id: save }\n'
    analysis = _analyze(_plain_design(), tmp_path, yaml_text)
    errors = _errors(analysis)
    assert len([e for e in errors if "config-reference" in e]) == 1
    message = next(e for e in errors if "config-reference" in e)
    assert "2 şekle uyuyor" in message
    assert "Main / Settings / Rectangle 12 (Main/id:" in message
    assert "Main / Other / Rectangle 12 (Main/id:" in message
    assert "[p2fx.yaml:2]" in message
    assert "Sayfa/id:<şekil kimliği>" in message


def test_override_by_page_and_id_when_a_page_was_copied(tmp_path: Path) -> None:
    """A duplicated page keeps the shape ids: 'id:' matches both, 'Page/id:' one."""
    b = DesignBuilder()
    f = b.file("Copied")
    shared = b.new_id()
    for name in ("Light", "Dark"):
        page = b.page(f, name)
        board = b.add(page, "frame", f"screen:{name}", w=200, h=100)
        b.add(page, "rect", "Box", board, x=10, y=10, w=50, h=30, id=shared)
    both = _analyze(b, tmp_path, f'overrides:\n  "id:{shared}": {{ role: button, id: go }}\n')
    assert any("2 şekle uyuyor" in e for e in _errors(both))
    one = _analyze(b, tmp_path, f'overrides:\n  "Dark/id:{shared}": {{ role: button, id: go }}\n')
    assert not _errors(one)


def test_override_by_id_and_unknown_override(tmp_path: Path) -> None:
    builder = _plain_design()
    package = read_package(builder.write_v1(tmp_path / "d.penpot"))
    other_rect = [
        s for s in package.main_file().pages[0].shapes.values() if s.name == "Rectangle 12"
    ][1]
    yaml_text = f"""\
overrides:
  "Main/Other": {{ role: screen, id: Other }}
  "id:{other_rect.id}": {{ role: button, id: refresh }}
  "Missing/Thing": {{ role: button, id: x }}
"""
    analysis = analyze(package, parse_config(yaml_text))
    assert [a.java_name for a in _screen(analysis, "Other").actions] == ["refresh"]
    errors = _errors(analysis)
    assert len(errors) == 1
    assert "'Missing/Thing' tasarımda bulunamadı" in errors[0]
    assert "p2fx.yaml:4" in errors[0]


def test_no_screens_is_an_error_with_board_list(tmp_path: Path) -> None:
    analysis = _analyze(_plain_design(), tmp_path)
    error = next(d for d in analysis.diagnostics if d.code == "no-screens")
    assert "Main/Settings" in error.hint
    assert analysis.design.screens == ()


def test_duplicate_ids_and_member_collisions(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Dup")
    page = b.page(f, "P")
    screen = b.add(page, "frame", "screen:Form", x=0, y=0, w=300, h=300)
    b.add(page, "frame", "input:name", screen, x=0, y=0, w=100, h=30)
    b.add(page, "frame", "input:name", screen, x=0, y=40, w=100, h=30)
    b.add(page, "frame", "button:save", screen, x=0, y=80, w=100, h=30)
    b.add(page, "frame", "input:saveRunning", screen, x=0, y=120, w=100, h=30)
    analysis = _analyze(b, tmp_path)
    codes = _codes(analysis)
    assert codes.count("id-duplicate") == 1
    assert "member-collision" in codes
    dup = next(d for d in analysis.diagnostics if d.code == "id-duplicate")
    assert "'name' kimliği 2 kez" in dup.message


def test_duplicate_screens_are_errors(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Dup")
    for name in ("One", "Two"):
        page = b.page(f, name)
        b.add(page, "frame", "screen:Form", x=0, y=0, w=100, h=100)
    analysis = _analyze(b, tmp_path)
    error = next(d for d in analysis.diagnostics if d.code == "screen-duplicate")
    assert "One / screen:Form" in error.message
    assert "Two / screen:Form" in error.message
    assert analysis.design.screens == ()


def test_nested_screen_and_auto_named_text(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("N")
    page = b.page(f, "P")
    screen = b.add(page, "frame", "screen:Outer", x=0, y=0, w=300, h=300)
    b.add(page, "frame", "screen:Inner", screen, x=0, y=0, w=100, h=100)
    # Penpot names text after its content; such a name is not a role
    b.add(
        page,
        "text",
        "label:price",
        screen,
        x=0,
        y=150,
        w=100,
        h=20,
        content=text_content("label:price"),
    )
    analysis = _analyze(b, tmp_path)
    assert [s.name for s in analysis.design.screens] == ["Outer"]
    assert "screen-not-top-level" in _codes(analysis)
    assert _screen(analysis, "Outer").fields == ()


def test_radio_group_and_collections(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("R")
    page = b.page(f, "P")
    screen = b.add(page, "frame", "screen:Order", x=0, y=0, w=300, h=300)
    b.add(page, "frame", "radio:small {group=size}", screen, x=0, y=0, w=50, h=20)
    b.add(page, "frame", "radio:large {group=size}", screen, x=60, y=0, w=50, h=20)
    b.add(page, "frame", "table:orders", screen, x=0, y=40, w=200, h=100)
    b.add(page, "frame", "checkbox:urgent", screen, x=0, y=150, w=20, h=20)
    yaml_text = """\
types:
  Order: { id: long, total: BigDecimal }
screens:
  Order:
    collections:
      orders: { item: Order }
"""
    analysis = _analyze(b, tmp_path, yaml_text)
    assert _errors(analysis) == []
    fields = {f.java_name: f for f in _screen(analysis, "Order").fields}
    assert fields["size"].kind is ir.FieldKind.SELECTION
    assert fields["size"].options == ("small", "large")
    assert fields["orders"].type is not None
    assert fields["orders"].type.render() == "Order"
    assert fields["urgent"].kind is ir.FieldKind.BOOLEAN
    assert analysis.design.types[0].name == "Order"
    assert [f.type.render() for f in analysis.design.types[0].fields] == ["long", "BigDecimal"]


# --- actions and navigation ------------------------------------------------------------


def _nav_design(interaction: dict[str, Any] | None) -> DesignBuilder:
    b = DesignBuilder()
    f = b.file("Nav")
    page = b.page(f, "P")
    home = b.add(page, "frame", "screen:Home", x=0, y=0, w=300, h=300)
    detail = b.add(page, "frame", "screen:Detail", x=400, y=0, w=300, h=300)
    other = b.add(page, "frame", "Decoration", x=800, y=0, w=100, h=100)
    targets = {"detail": detail, "other": other}
    extra: dict[str, Any] = {}
    if interaction is not None:
        dest = interaction.get("destination")
        interaction = {**interaction, "destination": targets.get(str(dest), dest)}
        extra["interactions"] = [interaction]
    b.add(page, "frame", "button:open", home, x=0, y=0, w=100, h=30, **extra)
    return b


@pytest.mark.parametrize(
    ("interaction", "kind", "nav", "target"),
    [
        (None, ir.ActionKind.BACKEND, None, None),
        (
            {"eventType": "click", "actionType": "navigate", "destination": "detail"},
            ir.ActionKind.NAVIGATION,
            ir.NavigationKind.GO_TO,
            "Detail",
        ),
        (
            {"eventType": "click", "actionType": "open-overlay", "destination": "detail"},
            ir.ActionKind.NAVIGATION,
            ir.NavigationKind.OPEN_DIALOG,
            "Detail",
        ),
        (
            {"eventType": "click", "actionType": "prev-screen"},
            ir.ActionKind.NAVIGATION,
            ir.NavigationKind.BACK,
            None,
        ),
        (
            {"eventType": "click", "actionType": "navigate", "destination": "other"},
            ir.ActionKind.BACKEND,
            None,
            None,
        ),
    ],
)
def test_action_kinds(
    tmp_path: Path,
    interaction: dict[str, Any] | None,
    kind: ir.ActionKind,
    nav: ir.NavigationKind | None,
    target: str | None,
) -> None:
    builder = _nav_design(interaction)
    analysis = _analyze(builder, tmp_path)
    action = _screen(analysis, "Home").actions[0]
    assert action.kind is kind
    if nav is None:
        assert action.navigation is None
    else:
        assert action.navigation is not None
        assert (action.navigation.kind, action.navigation.target) == (nav, target)
    if interaction and interaction.get("destination") == "other":
        assert "navigation-target" in _codes(analysis)


def test_yaml_kind_overrides_design(tmp_path: Path) -> None:
    builder = _nav_design(None)
    analysis = _analyze(
        builder, tmp_path, "screens:\n  Home:\n    actions:\n      open: { kind: local }\n"
    )
    assert _screen(analysis, "Home").actions[0].kind is ir.ActionKind.LOCAL
    analysis = _analyze(
        builder, tmp_path, "screens:\n  Home:\n    actions:\n      open: { kind: navigation }\n"
    )
    assert _screen(analysis, "Home").actions[0].kind is ir.ActionKind.BACKEND
    assert any("prototip bağı yok" in e for e in _errors(analysis))


@pytest.mark.parametrize(
    ("yaml_text", "fragment", "line"),
    [
        ("screens:\n  Nowhere: {}\n", "'Nowhere' adlı ekran tasarımda yok", 2),
        ("screens:\n  Login:\n    actions:\n      logout: {}\n", "logout: ekranda bu kimlikle", 4),
        (
            "screens:\n  Login:\n    actions:\n      login:\n        request: [username, email]\n",
            "'email' ekranda bir giriş alanı değil",
            5,
        ),
        (
            "screens:\n  Login:\n    actions:\n      login: { onSuccess: Home }\n",
            "'Home' adlı ekran yok",
            4,
        ),
        (
            "screens:\n  Login:\n    actions:\n      login: { response: { user: User } }\n",
            "bilinmeyen tip 'User'",
            4,
        ),
        ("project:\n  startScreen: Home\n", "startScreen: 'Home' adlı ekran yok", 2),
        (
            "screens:\n  Login:\n    collections:\n      rows: { item: String }\n",
            "rows: ekranda",
            4,
        ),
        (
            "screens:\n  Login:\n    state:\n      x: { type: 'Set<A>' }\n",
            "bilinmeyen genel tip",
            4,
        ),
    ],
)
def test_yaml_references_are_checked(
    tmp_path: Path, yaml_text: str, fragment: str, line: int
) -> None:
    analysis = _analyze(build_login(), tmp_path, yaml_text)
    errors = _errors(analysis)
    assert any(fragment in e and f"p2fx.yaml:{line}" in e for e in errors), errors


def test_unknown_values_and_unsupported_features_are_reported(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("U")
    page = b.page(f, "P")
    screen = b.add(
        page, "frame", "screen:Odd", x=0, y=0, w=300, h=300, layout="flex", layoutFlexDir="diagonal"
    )
    b.add(page, "rect", "Blend", screen, x=0, y=0, w=10, h=10, blendMode="luminosity")
    b.add(
        page,
        "rect",
        "Glass",
        screen,
        x=0,
        y=0,
        w=10,
        h=10,
        blur={"type": "background-blur", "value": 4},
    )
    shadow = {
        "style": "drop-shadow", "offsetX": 1, "offsetY": 1, "blur": 2, "spread": 0,
        "hidden": False, "color": {"color": "#000000", "opacity": 0.3},
    }  # fmt: skip
    b.add(page, "rect", "Shadows", screen, x=0, y=0, w=10, h=10, shadow=[shadow, shadow])
    content = text_content("Spaced")
    content["children"][0]["children"][0]["children"][0]["letterSpacing"] = "2"
    b.add(page, "text", "Spaced", screen, x=0, y=0, w=60, h=20, content=content)
    b.add(page, "rect", "Hover", screen, x=0, y=0, w=10, h=10,
          interactions=[{"eventType": "mouse-enter", "actionType": "prev-screen"}])  # fmt: skip
    analysis = _analyze(b, tmp_path)
    codes = set(_codes(analysis))
    assert {
        "value-unknown",
        "unsupported-blend",
        "unsupported-background-blur",
        "unsupported-letter-spacing",
        "unsupported-event",
    } <= codes
    assert "unsupported-multi-shadow" not in codes  # an effect chain since Stage 6
    root = _screen(analysis, "Odd").root
    assert isinstance(root.layout, ir.FlexLayout)
    assert root.layout.direction == "row"  # safe default after the warning


# --- sample p2fx.yaml ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("builder", "yaml_text"),
    [(build_login, LOGIN_YAML), (build_login, ""), (build_control_panel, "")],
)
def test_sample_config_parses_back_to_the_same_design(
    tmp_path: Path, builder: Callable[[], DesignBuilder], yaml_text: str
) -> None:
    package = read_package(builder().write_v1(tmp_path / "d.penpot"))
    first = analyze(package, parse_config(yaml_text))
    sample = render_sample_config(first.design)
    assert sample.startswith("# p2fx.yaml")
    second = analyze(package, parse_config(sample))
    assert _errors(second) == []
    assert second.design == first.design


def test_default_config_object(tmp_path: Path) -> None:
    package = read_package(build_login().write_v1(tmp_path / "d.penpot"))
    assert analyze(package).design == analyze(package, ConfigFile(parse_config("").config)).design


def test_outputs_are_not_in_the_default_request(tmp_path: Path) -> None:
    analysis = _analyze(build_control_panel(), tmp_path)
    apply = next(a for a in _screen(analysis, "ControlPanel").actions if a.java_name == "apply")
    assert apply.kind is ir.ActionKind.BACKEND
    assert [f.name for f in apply.request] == ["setpoint"]  # not the pressure label


def _labels_design(labels: list[tuple[str, str]]) -> DesignBuilder:
    b = DesignBuilder()
    f = b.file("Lab")
    page = b.page(f, "Screens")
    root = b.add(page, "frame", "screen:Lab", w=300, h=300, fills=WHITE)
    for i, (name, text) in enumerate(labels):
        b.add(
            page, "text", name, root, x=10, y=10 + 30 * i, w=200, h=20, content=text_content(text)
        )
    return b


def test_label_format_gives_the_field_type(tmp_path: Path) -> None:
    # the maritime HMI sample: formatted labels without p2fx.yaml state crashed as Strings
    analysis = _analyze(
        _labels_design(
            [
                ("label:pressure {format=%.0f bar}", "154 bar"),
                ("label:monitoredCount {format=%d / 8}", "8 / 8"),
                ("label:elevation {format=%+.1f°}", "+18.0°"),
                ("label:mode {format=%s}", "MANUAL"),
                ("label:summary {format=%d OK / %d FAULTS}", "4 OK / 0 FAULTS"),
            ]
        ),
        tmp_path,
    )
    fields = {f.java_name: f for f in _screen(analysis, "Lab").fields}
    assert (fields["pressure"].kind, fields["pressure"].default) == (ir.FieldKind.DOUBLE, "154.0")
    assert (fields["monitoredCount"].kind, fields["monitoredCount"].default) == (
        ir.FieldKind.INTEGER,
        "8",
    )
    assert fields["elevation"].default == "18.0"
    assert fields["mode"].kind is ir.FieldKind.STRING
    assert fields["summary"].kind is ir.FieldKind.STRING
    problems = [d for d in analysis.diagnostics if d.code == "label-format"]
    assert len(problems) == 1
    assert "tek bir değer" in problems[0].message
    assert problems[0].penpot


def test_label_format_must_match_the_state_type(tmp_path: Path) -> None:
    yaml_text = CONTROL_PANEL_YAML.replace("type: double", "type: String")
    analysis = _analyze(build_control_panel(), tmp_path, yaml_text)
    assert any("pressure" in e and "double bekliyor" in e for e in _errors(analysis))
    # without p2fx.yaml the format alone makes it a double
    fields = {
        f.java_name: f
        for f in _screen(_analyze(build_control_panel(), tmp_path), "ControlPanel").fields
    }
    assert fields["pressure"].kind is ir.FieldKind.DOUBLE


def test_a_control_inside_a_control_is_reported(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Lab")
    page = b.page(f, "Screens")
    root = b.add(page, "frame", "screen:Lab", w=300, h=200, fills=WHITE)
    row = b.add(page, "frame", "checkbox:monitorPump", root, x=10, y=10, w=280, h=40)
    b.add(page, "text", "Caption", row, x=40, y=20, w=100, h=20, content=text_content("PUMP"))
    status = b.add(page, "frame", "status:pump", row, x=200, y=15, w=80, h=30)
    b.add(page, "text", "CLEAR", status, x=210, y=20, w=60, h=20, content=text_content("CLEAR"))
    analysis = _analyze(b, tmp_path)
    nested = [d for d in analysis.diagnostics if d.code == "control-in-control"]
    assert len(nested) == 1
    assert "'checkbox:monitorPump' içinde 'status:pump'" in nested[0].message


def test_a_flow_from_a_dialog_is_not_the_start_screen(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Flows")
    dialog, first, second = b.new_id(), b.new_id(), b.new_id()
    flows = [{"id": b.new_id(), "name": "Flow", "startingFrame": s} for s in (dialog, second)]
    page = b.page(f, "Screens", flows=flows)
    names = {dialog: "dialog:Ask", first: "screen:First", second: "screen:Second"}
    for sid, name in names.items():
        b.add(page, "frame", name, w=300, h=300, fills=WHITE, id=sid)
    analysis = _analyze(b, tmp_path)
    assert analysis.design.project.start_screen == "Second"
    page.extra["flows"] = flows[:1]  # only the dialog: the first screen wins
    analysis = _analyze(b, tmp_path)
    assert analysis.design.project.start_screen == "First"


def test_text_that_changes_with_the_state_is_reported_once(tmp_path: Path) -> None:
    b = build_control_panel()
    assert "state-content" not in {d.code for d in _analyze(b, tmp_path).diagnostics}
    components = b.files[0].pages[0]
    for shape in list(components.shapes.values()):
        if shape["name"].startswith("Pump, "):
            word = shape["name"].removeprefix("Pump, ")
            b.add(components, "text", word, shape["id"], content=text_content(word))
    found = [d for d in _analyze(b, tmp_path).diagnostics if d.code == "state-content"]
    assert len(found) == 1
    assert "'Pump' bileşeninin yazısı" in found[0].message
