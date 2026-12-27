"""Stage 8: prototype links (navigate, back, overlays, URL) in the generated application.

Overlay positions follow Penpot's calc-overlay-position: a manual position is an offset
from the frame of the link's shape (the shape itself when it is a board); the other
positions align the overlay inside `positionRelativeTo`, or inside the window.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from penpot2fx import ir
from penpot2fx.analyzer import analyze
from penpot2fx.analyzer.core import Analysis
from penpot2fx.cli import main
from penpot2fx.config import ConfigError, parse_config
from penpot2fx.errors import ExitCode
from penpot2fx.generators.javamodel import anchor_class
from penpot2fx.reader import read_package
from penpot_factory import (
    BLUE,
    NAVIGATION_YAML,
    PARTS_YAML,
    DesignBuilder,
    _link,
    build_navigation,
    build_parts,
    text_content,
)
from test_java_build import _run, jdk  # noqa: F401
from test_layout import _generate_and_build


def _analysis(builder: DesignBuilder, tmp_path: Path, yaml: str = NAVIGATION_YAML) -> Analysis:
    return analyze(read_package(builder.write_v1(tmp_path / "d.penpot")), parse_config(yaml))


def _actions(analysis: Analysis, screen: str) -> dict[str, ir.ActionSpec]:
    found = analysis.design.screen(screen)
    assert found is not None
    return {a.java_name: a for a in found.actions}


def _nav(action: ir.ActionSpec) -> ir.Navigation:
    assert action.navigation is not None
    return action.navigation


def test_overlay_links_keep_their_placement(tmp_path: Path) -> None:
    builder, ids = build_navigation()
    analysis = _analysis(builder, tmp_path)
    home = _actions(analysis, "Home")
    menu = _nav(home["openMenu"])
    assert (menu.kind, menu.target) == (ir.NavigationKind.OPEN_DIALOG, "Menu")
    # manual: from the button itself (a board), closes on a click outside, not dimmed
    assert menu.overlay == ir.OverlayPlacement(
        "manual", ids["openMenu"], -60, 40, dimmed=False, close_outside=True
    )
    filters = _nav(home["filters"])
    # relative to the screen: the window
    assert filters.overlay == ir.OverlayPlacement("center", None, dimmed=True)
    tip = _nav(home["help"])
    assert tip.kind is ir.NavigationKind.TOGGLE_DIALOG
    assert tip.overlay == ir.OverlayPlacement("top-right", ids["panel"])
    assert _nav(home["details"]) == ir.Navigation(ir.NavigationKind.GO_TO, "Details")
    assert _nav(home["site"]).url == "https://example.com/"
    # close-overlay without a destination closes the overlay the link is in
    assert _nav(_actions(analysis, "Menu")["close"]) == ir.Navigation(
        ir.NavigationKind.CLOSE_DIALOG, "Menu"
    )
    assert _nav(_actions(analysis, "Filters")["apply"]).target == "Filters"


def test_transitions_are_reported(tmp_path: Path) -> None:
    builder, _ = build_navigation()
    analysis = _analysis(builder, tmp_path)
    found = [d for d in analysis.diagnostics.items if d.code == "animation-ignored"]
    assert len(found) == 2
    assert all(d.severity.name == "INFO" for d in found)


def test_manual_position_starts_at_the_frame_around_the_link(tmp_path: Path) -> None:
    """A link on a non-board shape inside a nested board: offset from that board. A link on
    a part of a control: the control is the drawn node."""
    b = DesignBuilder()
    f = b.file("Nested")
    page = b.page(f, "P")
    home = b.add(page, "frame", "screen:Home", w=400, h=300)
    card = b.add(page, "frame", "card", home, x=100, y=100, w=200, h=150)
    popup = b.add(page, "frame", "dialog:Popup", x=500, w=100, h=80)
    manual = {"overlayPosType": "manual", "overlayPosition": {"x": 10, "y": 20}}
    b.add(page, "rect", "button:more", card, x=120, y=110, w=40, h=20,
          interactions=[_link("open-overlay", popup, **manual)])  # fmt: skip
    button = b.add(page, "frame", "button:other", home, x=10, y=10, w=80, h=30, fills=BLUE)
    b.add(page, "rect", "part", button, x=12, y=12, w=10, h=10,
          interactions=[_link("open-overlay", popup, **manual)])  # fmt: skip
    b.add(page, "text", "Diğer", button, x=30, y=14, w=50, h=20, content=text_content("Diğer"))
    actions = _actions(_analysis(b, tmp_path, ""), "Home")
    assert _nav(actions["more"]).overlay == ir.OverlayPlacement("manual", card, 10, 20)
    assert _nav(actions["other"]).overlay == ir.OverlayPlacement("manual", button, 10, 20)


@pytest.fixture
def generated(tmp_path: Path) -> Path:
    builder, _ = build_navigation()
    design = builder.write_v1(tmp_path / "nav.penpot")
    out = tmp_path / "nav"
    out.mkdir()
    (out / "p2fx.yaml").write_text(NAVIGATION_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    return out


def test_view_models_call_the_navigator(generated: Path) -> None:
    base = generated / "frontend/src/main/generated/com/example/nav/frontend/home"
    code = (base / "HomeViewModelBase.java").read_text(encoding="utf-8")
    _, ids = build_navigation()
    assert (
        "navigator.openDialog(Screen.MENU, Overlay.at(Overlay.Position.MANUAL, "
        f'"{anchor_class(ids["openMenu"])}", -60, 40).closeOnClickOutside());'
    ) in code
    assert (
        "navigator.openDialog(Screen.FILTERS, Overlay.at(Overlay.Position.CENTER, null, 0, 0)"
        ".dimmed());"
    ) in code
    assert "navigator.toggleDialog(Screen.TIP, Overlay.at(Overlay.Position.TOP_RIGHT" in code
    assert "import com.example.nav.frontend.Overlay;" in code
    assert "javafx.scene" not in code
    fxml = (
        generated / "frontend/src/main/generated-resources/com/example/nav/frontend/home"
    ) / "HomeView.fxml"
    text = fxml.read_text(encoding="utf-8")
    assert f",{anchor_class(ids['panel'])}" in text
    assert f",{anchor_class(ids['openMenu'])}" in text


@pytest.mark.slow
def test_sales_overlays_sit_where_penpot_puts_them(
    public_sample: Callable[[str], Path],
) -> None:
    """The notifications panel opens at the right edge (1726 - 366.7 = 1359 of 1800)."""
    page = "Dashboard light mode"
    yaml = f"""\
overrides:
  "{page}/Sales Dashboard light mode": {{ role: screen, id: SalesLight }}
  "{page}/id:ad03169f-c56c-8064-8004-8e0365a6d99e": {{ role: dialog, id: Notifications }}
  "{page}/id:d5357673-c18f-80c3-8004-754b4e202c6f": {{ role: dialog, id: ExpandedMenu }}
  "{page}/id:4d2e83b3-f32c-80ca-8004-8625fdf20891": {{ role: button, id: notifications }}
  "{page}/id:d5357673-c18f-80c3-8004-755f30e6a8ad": {{ role: button, id: menu }}
  "{page}/id:d5357673-c18f-80c3-8004-756b6cea8a6a": {{ role: button, id: closeMenu }}
"""
    sample = public_sample("sales-dashboard-example-template.penpot")
    analysis = analyze(read_package(sample), parse_config(yaml))
    actions = _actions(analysis, "SalesLight")
    notifications = _nav(actions["notifications"]).overlay
    assert notifications is not None
    assert notifications.position == "manual"
    assert (round(notifications.x, 2), round(notifications.y, 2)) == (-366.66, -21.95)
    assert notifications.dimmed
    assert notifications.close_outside
    menu = _nav(actions["menu"]).overlay
    assert menu is not None
    assert (round(menu.x), round(menu.y)) == (0, -1)
    # the logo in the expanded menu closes it (close-overlay without destination)
    close = _nav(_actions(analysis, "ExpandedMenu")["closeMenu"])
    assert close == ir.Navigation(ir.NavigationKind.CLOSE_DIALOG, "ExpandedMenu")


# -- running the generated application ---------------------------------------------------


@pytest.mark.java
@pytest.mark.slow
def test_prototype_links_work_in_the_application(
    tmp_path: Path,
    jdk: Path,  # noqa: F811
) -> None:
    builder, ids = build_navigation()
    design = builder.write_v1(tmp_path / "nav.penpot")
    classpath = _generate_and_build(
        jdk, design, tmp_path / "nav", NAVIGATION_YAML, extra=("NavigationCheck.java",)
    )
    out = _run(jdk, classpath, "NavigationCheck", anchor_class(ids["panel"]))
    lines = [line for line in out.splitlines() if line.split(" ")[0].isupper()]
    panel = f".{anchor_class(ids['panel'])}"
    assert lines == [
        "SCREEN HOME DIALOGS ",
        # manual: 60 left of and 40 below the button's corner; Tab stays in the menu
        "SCREEN HOME DIALOGS MENU",
        "BOX MENU 300.0 56.0 160.0 120.0",
        "ANCHOR #openMenu 360.0 16.0 100.0 32.0",
        "FOCUS close goDetails close goDetails close",
        "SCREEN HOME DIALOGS ",  # closed by a click outside
        # the button keeps to the right edge of a wider window, the menu follows it
        "BOX MENU 620.0 56.0 160.0 120.0",
        "ANCHOR #openMenu 680.0 16.0 100.0 32.0",
        # centred in the window, Penpot's dimming, a click outside does not close
        "BOX FILTERS 140.0 110.0 200.0 140.0",
        "DIM FILTERS 0,0,0,0.20",
        "SCREEN HOME DIALOGS FILTERS",
        "SCREEN HOME DIALOGS ",
        # top right corner of the panel; not modal, so the same button toggles it closed
        "BOX TIP 200.0 120.0 120.0 60.0",
        f"ANCHOR {panel} 20.0 120.0 300.0 200.0",
        "BACKDROPS 0",
        "SCREEN HOME DIALOGS ",
        "SCREEN DETAILS DIALOGS ",
        "SCREEN HOME DIALOGS ",
        "URL https://example.com/",
        "SCREEN HOME DIALOGS ",  # close-overlay without destination
        "SCREEN DETAILS DIALOGS ",  # navigating closes the overlays
    ]


# -- include parts -----------------------------------------------------------------------


def test_include_becomes_one_shared_part(tmp_path: Path) -> None:
    builder, ids = build_parts()
    analysis = _analysis(builder, tmp_path, PARTS_YAML)
    names = [(s.name, s.part) for s in analysis.design.screens]
    assert names == [("Home", False), ("Settings", False), ("Sidebar", True)]
    home = analysis.design.screen("Home")
    assert home is not None
    bar = next(n for n in home.root.walk() if n.id == ids["homeBar"])
    assert bar.include == "Sidebar"
    assert bar.children == ()  # drawn by the part
    assert not home.fields  # the toggle belongs to the part
    sidebar = _actions(analysis, "Sidebar")
    assert _nav(sidebar["toSettings"]) == ir.Navigation(ir.NavigationKind.GO_TO, "Settings")
    part = analysis.design.screen("Sidebar")
    assert part is not None
    assert [f.java_name for f in part.fields] == ["compact"]
    assert analysis.design.project.start_screen == "Home"
    assert "include-differs" not in {d.code for d in analysis.diagnostics.items}


def test_a_different_copy_of_a_part_is_reported(tmp_path: Path) -> None:
    builder, _ = build_parts(differ=True)
    analysis = _analysis(builder, tmp_path, PARTS_YAML)
    found = [d for d in analysis.diagnostics.items if d.code == "include-differs"]
    assert len(found) == 1
    assert "Settings" in found[0].message


def test_a_part_cannot_share_a_screen_name(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Clash")
    page = b.page(f, "P")
    home = b.add(page, "frame", "screen:Home", w=200, h=100)
    b.add(page, "frame", "include:Home", home, x=0, y=0, w=50, h=50)
    analysis = _analysis(b, tmp_path, "")
    assert "include-name" in {d.code for d in analysis.diagnostics.items}


def test_screens_include_the_part_fxml(tmp_path: Path) -> None:
    builder, _ = build_parts()
    design = builder.write_v1(tmp_path / "parts.penpot")
    out = tmp_path / "parts"
    out.mkdir()
    (out / "p2fx.yaml").write_text(PARTS_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    resources = out / "frontend/src/main/generated-resources/com/example/parts/frontend"
    home = (resources / "home/HomeView.fxml").read_text(encoding="utf-8")
    assert '<fx:include source="/com/example/parts/frontend/sidebar/SidebarView.fxml"' in home
    assert "toSettings" not in home
    part = (resources / "sidebar/SidebarView.fxml").read_text(encoding="utf-8")
    assert 'stylesheets="@sidebar.css"' in part
    assert "p2fx-part" in part
    code = out / "frontend/src/main/generated/com/example/parts/frontend"
    enum = (code / "Screen.java").read_text(encoding="utf-8")
    assert "SIDEBAR" not in enum
    factory = (code / "ViewFactory.java").read_text(encoding="utf-8")
    assert "private SidebarViewModel sidebarPart;" in factory
    report = (out / "p2fx-report.md").read_text(encoding="utf-8")
    assert "| Sidebar | parça (include) |" in report
    # regeneration is stable
    assert main(["diff", str(design), "--out", str(out)]) == ExitCode.OK


@pytest.mark.java
@pytest.mark.slow
def test_parts_work_in_the_application(tmp_path: Path, jdk: Path) -> None:  # noqa: F811
    builder, _ = build_parts()
    design = builder.write_v1(tmp_path / "parts.penpot")
    classpath = _generate_and_build(
        jdk, design, tmp_path / "parts", PARTS_YAML, extra=("PartsCheck.java",)
    )
    out = _run(jdk, classpath, "PartsCheck")
    lines = [line for line in out.splitlines() if line.split(" ")[0].isupper()]
    assert lines == [
        "SCREEN HOME",
        "BAR HOME 0.0 0.0 120.0 400.0",  # fills the height of the flex row
        "COMPACT HOME false",
        "SCREEN HOME",
        "BAR HOME 0.0 0.0 120.0 400.0",
        "COMPACT HOME true",
        "SCREEN SETTINGS",  # a button of the part
        "BAR SETTINGS 0.0 0.0 120.0 400.0",  # top-bottom constraint
        "COMPACT SETTINGS true",  # one ViewModel for both screens
        "SCREEN HOME",
        "BAR HOME 0.0 0.0 120.0 400.0",
        "COMPACT HOME true",
    ]


# -- dialogs in their own window ---------------------------------------------------------

WINDOW_YAML = """\
project:
  package: com.example.nav
screens:
  Filters: { window: modal }
  Tip: { window: modeless }
"""


def test_a_dialog_can_open_in_its_own_window(tmp_path: Path) -> None:
    builder, _ = build_navigation()
    analysis = _analysis(builder, tmp_path, WINDOW_YAML)
    windows = {s.name: s.window for s in analysis.design.screens}
    assert windows == {"Home": None, "Details": None, "Menu": None, "Filters": "modal",
                       "Tip": "modeless"}  # fmt: skip
    home = _actions(analysis, "Home")
    # a window has no place over the screen: the link's overlay settings are reported
    assert _nav(home["filters"]) == ir.Navigation(ir.NavigationKind.OPEN_DIALOG, "Filters")
    assert _nav(home["help"]) == ir.Navigation(ir.NavigationKind.TOGGLE_DIALOG, "Tip")
    assert _nav(home["openMenu"]).overlay is not None
    reported = [d.message for d in analysis.diagnostics.items if d.code == "overlay-window"]
    assert len(reported) == 2
    assert "'Filters' ayrı pencerede" in reported[0]

    out = tmp_path / "out"
    out.mkdir()
    (out / "p2fx.yaml").write_text(WINDOW_YAML, encoding="utf-8")
    assert main(["generate", str(tmp_path / "d.penpot"), "--out", str(out)]) == ExitCode.OK
    frontend = out / "frontend/src/main/generated/com/example/nav/frontend"
    screen = (frontend / "Screen.java").read_text(encoding="utf-8")
    assert 'FILTERS("Filters", 200, 140, true, Window.MODAL)' in screen
    assert 'TIP("Tip", 120, 60, true, Window.MODELESS)' in screen
    assert 'HOME("Home", 480, 360, false, Window.NONE)' in screen
    vm = (frontend / "home/HomeViewModelBase.java").read_text(encoding="utf-8")
    assert "navigator.openDialog(Screen.FILTERS);" in vm
    assert "navigator.toggleDialog(Screen.TIP);" in vm
    report = (out / "p2fx-report.md").read_text(encoding="utf-8")
    assert "| Filters | dialog (ayrı pencere, modal) |" in report
    assert "| Tip | dialog (ayrı pencere) |" in report


def test_only_dialogs_open_in_a_window(tmp_path: Path) -> None:
    builder, _ = build_navigation()
    yaml = NAVIGATION_YAML + "screens:\n  Home: { window: modal }\n"
    analysis = _analysis(builder, tmp_path, yaml)
    errors = [d.message for d in analysis.diagnostics.items if d.code == "config-reference"]
    assert errors == [
        "screens.Home.window: 'Home' bir dialog değil; ayrı pencerede yalnızca dialog'lar açılır"
    ]


def test_window_takes_modal_or_modeless() -> None:
    with pytest.raises(ConfigError, match="window"):
        parse_config(NAVIGATION_YAML + "screens:\n  Filters: { window: popup }\n")


@pytest.mark.java
@pytest.mark.slow
def test_dialog_windows_work_in_the_application(tmp_path: Path, jdk: Path) -> None:  # noqa: F811
    builder, _ = build_navigation()
    design = builder.write_v1(tmp_path / "nav.penpot")
    classpath = _generate_and_build(
        jdk, design, tmp_path / "nav", WINDOW_YAML, extra=("WindowCheck.java",)
    )
    out = _run(jdk, classpath, "WindowCheck")
    lines = [line for line in out.splitlines() if line.split(" ")[0].isupper()]
    assert lines == [
        "SCREEN HOME DIALOGS  OVERLAYS 0",
        # its own window: owned by the main window, modal, sized as the board
        "WINDOW FILTERS Filters WINDOW_MODAL owner 200x140",
        "SCREEN HOME DIALOGS FILTERS OVERLAYS 0",
        "ACTIVE FILTERS true",
        "BOX apply 16.0 80.0 100.0 32.0",  # the board's layout inside the window
        "HIDDEN FILTERS",  # apply (close-overlay naming Filters)
        "SCREEN HOME DIALOGS  OVERLAYS 0",
        "ACTIVE FILTERS false",
        # modeless, toggled by the same button
        "WINDOW TIP Tip NONE owner 120x60",
        "SCREEN HOME DIALOGS TIP OVERLAYS 0",
        "HIDDEN TIP",
        "SCREEN HOME DIALOGS  OVERLAYS 0",
        # a modeless window stays open when the screen changes; a modal one closes
        "WINDOW TIP Tip NONE owner 120x60",
        "WINDOW FILTERS Filters WINDOW_MODAL owner 200x140",
        "SCREEN DETAILS DIALOGS TIP OVERLAYS 0",  # Filters closed
        "HIDDEN TIP",  # closed with the window's own close button
        "SCREEN DETAILS DIALOGS  OVERLAYS 0",
        # overlays still open over the screen
        "SCREEN HOME DIALOGS MENU OVERLAYS 1",
    ]
