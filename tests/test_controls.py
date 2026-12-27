"""Stage 7: every control role, its variant states and keyboard navigation.

The design (penpot_factory.build_controls) has a board without layout whose layers are in
the reverse of the reading order, button / input / status / switch variants (some with
Turkish state names) and an icon button.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from penpot2fx.analyzer import analyze
from penpot2fx.analyzer.states import interaction, status_pseudo
from penpot2fx.cli import main
from penpot2fx.config import parse_config
from penpot2fx.errors import ExitCode
from penpot2fx.reader import read_package
from penpot_factory import CONTROL_VARIANTS, CONTROLS_YAML, build_controls
from test_java_build import _run, jdk  # noqa: F401
from test_layout import _generate_and_build

VIEW = "frontend/src/main/generated-resources/com/example/controls/frontend/controls"
# reading order of the focusable controls
TAB_ORDER = [
    *("name", "secret", "notes", "agree", "small", "large", "bold", "city"),
    *("items", "day", "level", "valve", "save", "refresh", "help", "orders"),
]
PSEUDO = {"Üzerinde": "hover", "Basılı": "pressed", "Pasif": "disabled", "Odak": "focused"}


@pytest.mark.parametrize(
    ("value", "pseudo"),
    [
        ("Hovered", "hover"),
        ("Üzerinde", "hover"),
        ("BASILI", "pressed"),
        ("Devre dışı", "disabled"),
        ("Odaklı", "focused"),
        ("Seçili", "selected"),
        ("Varsayılan", "default"),
        ("Alarm", None),
    ],
)
def test_state_names_in_english_and_turkish(value: str, pseudo: str | None) -> None:
    assert interaction(value) == pseudo


def test_status_values_match_the_runtime_pseudo_class() -> None:
    """ViewSupport.bindState: enum constant, lower case, '_' -> '-'."""
    assert status_pseudo("In progress") == "in-progress"
    assert status_pseudo("Arıza") == "ariza"


@pytest.fixture
def generated(tmp_path: Path) -> Path:
    builder, _ = build_controls()
    design = builder.write_v1(tmp_path / "controls.penpot")
    out = tmp_path / "controls"
    out.mkdir()
    (out / "p2fx.yaml").write_text(CONTROLS_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    return out


def _rule(css: str, selector: str) -> str:
    found = re.search(re.escape(selector) + r" \{\n(.*?)\n\}", css, re.S)
    assert found, f"{selector} not in the stylesheet"
    return found.group(1)


def test_variants_become_state_rules(generated: Path) -> None:
    css = (generated / VIEW / "controls.css").read_text(encoding="utf-8")
    for value, pseudo in PSEUDO.items():
        paint, _ = CONTROL_VARIANTS["Btn"][value]
        rule = _rule(css, f"#save:{pseudo}")
        assert f"-fx-background-color: {paint.lower()}" in rule
    assert "-fx-opacity: 1" in _rule(css, "#save:disabled")  # replaces Modena's fading
    assert "-fx-text-fill: #e0e7ff" in _rule(css, "#save:pressed")
    assert "-fx-border-color: #4b5563" in _rule(css, "#name:hover")
    assert "-fx-background-color: #dc2626" in _rule(css, "#lamp:alarm")
    assert "-fx-background-color: #e5e7eb" in _rule(css, "#valve:off")
    # nothing designed: a light default; focus always shows
    assert "-fx-opacity: 0.85" in _rule(css, "#refresh:hover")
    assert "-p2fx-focus-color" in _rule(css, "#refresh:focused")
    assert "-fx-border-color: #7c3aed, -p2fx-focus-color" in _rule(css, "#name:focused")


def test_layers_go_in_reading_order_and_keep_their_paint_order(generated: Path) -> None:
    root = ET.fromstring((generated / VIEW / "ControlsView.fxml").read_text(encoding="utf-8"))
    ids = [c.get("{http://javafx.com/fxml/1}id") for c in root.iter() if c.get("viewOrder")]
    focusable = [i for i in ids if i in TAB_ORDER]
    assert focusable == TAB_ORDER
    orders = [int(c.get("viewOrder") or 0) for c in root.iter() if c.get("viewOrder")]
    assert orders == sorted(orders)  # the first in reading order was painted last


def test_icon_beside_the_text_is_the_graphic(generated: Path) -> None:
    root = ET.fromstring((generated / VIEW / "ControlsView.fxml").read_text(encoding="utf-8"))
    ns = "{http://javafx.com/javafx/11}"
    button = next(e for e in root.iter() if e.get("{http://javafx.com/fxml/1}id") == "refresh")
    assert button.get("contentDisplay") == "LEFT"
    assert button.get("graphicTextGap") == "8"
    graphic = button.find(f"{ns}graphic")
    assert graphic is not None
    assert graphic[0].tag == f"{ns}SVGPath"


def test_image_view_is_placed_like_a_shape(generated: Path) -> None:
    """ImageView is not a Region and not in javafx.scene.control: FXML would not load."""
    text = (generated / VIEW / "ControlsView.fxml").read_text(encoding="utf-8")
    assert "javafx.scene.control.ImageView" not in text
    assert "<?import javafx.scene.image.ImageView?>" in text
    view = next(line for line in text.splitlines() if "<ImageView" in line)
    assert 'fitWidth="60"' in view
    assert "prefWidth" not in view
    assert "minWidth" not in view


def test_colour_variables_live_on_the_screen_root(generated: Path) -> None:
    tokens = (generated / VIEW).parent / "tokens.css"
    assert ".p2fx-screen {" in tokens.read_text(encoding="utf-8")


def test_analyzer_finds_the_state_siblings(tmp_path: Path) -> None:
    builder, ids = build_controls()
    design = builder.write_v1(tmp_path / "controls.penpot")
    result = analyze(read_package(design), parse_config(CONTROLS_YAML))
    screen = result.design.screen("Controls")
    assert screen is not None
    nodes = {n.id: n for n in screen.root.walk()}
    assert [s.pseudo for s in nodes[ids["save"]].states] == [
        "disabled",
        "focused",
        "hover",
        "pressed",
    ]
    assert [s.pseudo for s in nodes[ids["lamp"]].states] == ["alarm", "warning"]
    assert [s.pseudo for s in nodes[ids["valve"]].states] == ["off"]


# -- running the generated application ---------------------------------------------------


@pytest.fixture(scope="module")
def controls_app(
    tmp_path_factory: pytest.TempPathFactory,
    jdk: Path,  # noqa: F811
) -> str:
    tmp = tmp_path_factory.mktemp("controls")
    builder, _ = build_controls()
    design = builder.write_v1(tmp / "controls.penpot")
    return _generate_and_build(
        jdk, design, tmp / "controls", CONTROLS_YAML, extra=("ControlsCheck.java",)
    )


@pytest.mark.java
@pytest.mark.slow
def test_keyboard_reaches_every_control_in_reading_order(
    controls_app: str,
    jdk: Path,  # noqa: F811
) -> None:
    out = _run(jdk, controls_app, "ControlsCheck", "keys")
    assert f"ORDER {' '.join(TAB_ORDER)}" in out
    assert "BACK orders" in out  # Shift+Tab from the first goes round to the last


@pytest.mark.java
@pytest.mark.slow
def test_every_state_shows(controls_app: str, jdk: Path) -> None:  # noqa: F811
    """Each pseudo-class gives the designed colours (the generic JavaFX look would not)."""
    expected: dict[str, tuple[str, str]] = {}
    for value, pseudo in PSEUDO.items():
        expected[f"save:{pseudo}"] = CONTROL_VARIANTS["Btn"][value]
    for value in ("Warning", "Alarm"):
        expected[f"lamp:{value.lower()}"] = CONTROL_VARIANTS["Lamp"][value]
    expected["valve:off"] = CONTROL_VARIANTS["Valve"]["Off"]
    out = _run(jdk, controls_app, "ControlsCheck", "states", *expected, "name:focused")
    lines = {line.split()[1]: line for line in out.splitlines() if line.startswith("STATE ")}
    for target, (paint, ink) in expected.items():
        assert f"bg={paint.lower()} text={ink.lower()}" in lines[target], lines[target]
    assert "opacity=1.00" in lines["save:disabled"]
    assert "#2563eb" in lines["save:focused"]  # the focus ring
    assert "border=#7c3aed,#2563eb" in lines["name:focused"]
