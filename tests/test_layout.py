"""Stage 5: the generated layout puts every shape where Penpot would, at three window sizes.

The lab design (penpot_factory.build_layout_lab) has no text, so the expected boxes follow
from the layout rules alone. The sales dashboard sample is checked at its designed size.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from layout_check import Box, compare, design_boxes, parse_dump, root_causes
from penpot2fx.analyzer import analyze
from penpot2fx.cli import main
from penpot2fx.config import load_config
from penpot2fx.errors import ExitCode
from penpot2fx.generators.fxml import short_hash
from penpot2fx.reader import read_package
from penpot_factory import LAB_SIZE, LAB_YAML, build_layout_lab
from test_java_build import HARNESS, _classpath, _mvn, _run, jdk  # noqa: F401

pytestmark = [pytest.mark.java, pytest.mark.slow]

SALES_YAML = """\
project:
  package: com.example.sales
overrides:
  "Dashboard light mode/Sales Dashboard light mode": { role: screen, id: SalesLight }
"""

SIZES = [LAB_SIZE, (900.0, 600.0), (450.0, 330.0)]


def lab_expected(width: float, height: float) -> dict[str, Box]:
    """Where Penpot puts each lab shape when the board is width x height."""
    dh = height - LAB_SIZE[1]
    gw, gh = width - 100, 340 + dh
    return {
        "root": Box(0, 0, width, height),
        "bar": Box(0, 0, width, 60),
        "bar1": Box(10, 10, 40, 40),
        "bar2": Box((width - 40) / 2, 10, 40, 40),
        "bar3": Box(width - 50, 10, 40, 40),
        "side": Box(0, 60, 100, 340 + dh),
        "fillbar": Box(10, 70, 80, 30),
        "selfend": Box(50, 110, 40, 40),
        "even": Box(10, 160, 80, 20),
        "even1": Box(22.5, 160, 10, 10),
        "even2": Box(45, 160, 10, 10),
        "even3": Box(67.5, 160, 10, 10),
        "grid": Box(100, 60, gw, gh),
        "cell11": Box(100, 60, gw / 3, 100),
        "cell12": Box(100 + gw / 3, 60, 2 * gw / 3, 100),
        "cell21": Box(100, 160, gw / 3, gh - 100),
        "cell22": Box(100 + gw / 3, 160, 50, 50),
        "corner": Box(width - 50, height - 50, 40, 40),
        "dot": Box((width - 20) / 2, height - 30, 20, 20),
        "stripe": Box(150 * width / 600, height - 15, 300 * width / 600, 10),
    }


def _generate_and_build(jdk: Path, design: Path, out: Path, yaml: str | None) -> str:  # noqa: F811
    """Generates and packages a project; returns the classpath with the LayoutDump harness."""
    out.mkdir()
    if yaml is not None:
        (out / "p2fx.yaml").write_text(yaml, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    result = _mvn(jdk, out, "package")
    assert result.returncode == 0, result.stdout + result.stderr
    classes = out.parent / f"{out.name}-harness"
    cp = _classpath(out)
    sources = [str(HARNESS / "Fx.java"), str(HARNESS / "LayoutDump.java")]
    subprocess.run(
        [str(jdk / "bin/javac"), "-d", str(classes), "-cp", cp, *sources], check=True, timeout=120
    )
    return os.pathsep.join([str(classes), cp])


@pytest.fixture(scope="module")
def lab(
    tmp_path_factory: pytest.TempPathFactory,
    jdk: Path,  # noqa: F811
) -> tuple[str, dict[str, str]]:
    tmp = tmp_path_factory.mktemp("lab")
    builder, ids = build_layout_lab()
    design = builder.write_v1(tmp / "lab.penpot")
    return _generate_and_build(jdk, design, tmp / "lab", LAB_YAML), ids


def _key(ids: dict[str, str], name: str) -> str:
    return f"s-{short_hash(ids[name])}"


def test_lab_at_three_window_sizes(lab: tuple[str, dict[str, str]], jdk: Path) -> None:  # noqa: F811
    cp, ids = lab
    args = [f"{v:g}" for size in SIZES for v in size]
    dumps = parse_dump(_run(jdk, cp, "LayoutDump", "com.example.lab", "LAB", *args))
    assert list(dumps) == SIZES
    problems = []
    for size, actual in dumps.items():
        for name, want in lab_expected(*size).items():
            got = actual.get(_key(ids, name))
            if got is None:
                problems.append(f"{size} {name}: çizilmedi")
                continue
            pairs = ((got.x, want.x), (got.y, want.y), (got.w, want.w), (got.h, want.h))
            if any(abs(a - b) > 1.0 for a, b in pairs):
                problems.append(f"{size} {name}: beklenen {want}, olan {got}")
    assert not problems, "\n".join(problems)


def test_lab_scrolls_below_its_minimum_size(
    lab: tuple[str, dict[str, str]],
    jdk: Path,  # noqa: F811
) -> None:
    """A window smaller than the fixed parts keeps their size and scrolls (ScrollPane)."""
    cp, ids = lab
    dumps = parse_dump(_run(jdk, cp, "LayoutDump", "com.example.lab", "LAB", "100", "100"))
    actual = dumps[(100.0, 100.0)]
    root = actual[_key(ids, "root")]
    assert root.w > 100
    assert root.h > 100
    assert actual[_key(ids, "bar1")] == Box(10, 10, 40, 40)
    assert actual[_key(ids, "fillbar")].w == pytest.approx(80, abs=1)


def test_sales_dashboard_matches_the_design(
    public_sample: Callable[[str], Path],
    tmp_path: Path,
    jdk: Path,  # noqa: F811
) -> None:
    """Non-text shapes of the sample sit within 1 px of the design; the few that do not are
    pushed by text, whose size depends on the installed fonts (Stage 6)."""
    design = public_sample("sales-dashboard-example-template.penpot")
    out = tmp_path / "sales"
    cp = _generate_and_build(jdk, design, out, SALES_YAML)
    analysis = analyze(read_package(design), load_config(out / "p2fx.yaml"))
    screen = analysis.design.screen("SalesLight")
    assert screen is not None
    size = [f"{round(v)}" for v in (screen.root.rect.width, screen.root.rect.height)]
    dumps = parse_dump(_run(jdk, cp, "LayoutDump", "com.example.sales", screen.constant, *size))
    expected = design_boxes(screen)
    checked, mismatches, _ = compare(expected, next(iter(dumps.values())))
    shapes = [m for m in mismatches if m.kind != "text"]
    report = "\n".join(m.render() for m in root_causes(expected, mismatches)[:30])
    assert checked > 450
    assert len(shapes) / checked < 0.05, report
