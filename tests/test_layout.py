"""Stage 5: the generated layout puts every shape where Penpot would, at three window sizes.

The lab design (penpot_factory.build_layout_lab) has no text, so the expected boxes follow
from the layout rules alone. The sales dashboard sample is checked at its designed size.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from layout_check import Box, board_thumbnail, compare, design_boxes, parse_dump, root_causes
from penpot2fx import ir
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
        "badge": Box(290, 5, 30, 50),  # absolute: JavaFX does not size it (ViewSupport.absolute)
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
        "glow": Box(width - 100, height - 50, 20, 20),
        "wave": Box(100 * width / 600, 300, 100 * width / 600, 20),
    }


def _generate_and_build(
    jdk: Path,  # noqa: F811
    design: Path,
    out: Path,
    yaml: str | None,
    fonts: Path | None = None,
    extra: tuple[str, ...] = (),
) -> str:
    """Generates and packages a project; returns the classpath with the harness programs.
    `fonts`: a folder of font files to bundle (copied to the project's fonts/ folder);
    `extra`: more harness sources (tests/java) for this project."""
    out.mkdir()
    if yaml is not None:
        (out / "p2fx.yaml").write_text(yaml, encoding="utf-8")
    if fonts is not None:
        (out / "fonts").mkdir()
        for font in sorted(fonts.glob("*.[ot]tf")):
            shutil.copyfile(font, out / "fonts" / font.name)
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    result = _mvn(jdk, out, "package")
    assert result.returncode == 0, result.stdout + result.stderr
    classes = out.parent / f"{out.name}-harness"
    cp = _classpath(out)
    names = ("Fx.java", "LayoutDump.java", "ImageDiff.java", *extra)
    sources = [str(HARNESS / n) for n in names]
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


@pytest.fixture(scope="module")
def sales(
    public_sample: Callable[[str], Path],
    tmp_path_factory: pytest.TempPathFactory,
    jdk: Path,  # noqa: F811
) -> tuple[Path, Path, str]:
    """The sales dashboard sample, built. Its font (Poppins) is not in the repository: put
    the files in a folder named by P2FX_TEST_FONTS to bundle them."""
    design = public_sample("sales-dashboard-example-template.penpot")
    out = tmp_path_factory.mktemp("sales") / "sales"
    fonts = Path(os.environ["P2FX_TEST_FONTS"]) if os.environ.get("P2FX_TEST_FONTS") else None
    return design, out, _generate_and_build(jdk, design, out, SALES_YAML, fonts)


def _sales_screen(design: Path, out: Path) -> tuple[ir.Screen, list[str]]:
    analysis = analyze(read_package(design), load_config(out / "p2fx.yaml"))
    screen = analysis.design.screen("SalesLight")
    assert screen is not None
    return screen, [f"{round(v)}" for v in (screen.root.rect.width, screen.root.rect.height)]


def test_sales_dashboard_matches_the_design(sales: tuple[Path, Path, str], jdk: Path) -> None:  # noqa: F811
    """Non-text shapes of the sample sit within 1 px of the design; the few that do not are
    pushed by text, whose size depends on the installed fonts."""
    design, out, cp = sales
    screen, size = _sales_screen(design, out)
    dumps = parse_dump(_run(jdk, cp, "LayoutDump", "com.example.sales", screen.constant, *size))
    expected = design_boxes(screen)
    checked, mismatches, _ = compare(expected, next(iter(dumps.values())))
    shapes = [m for m in mismatches if m.kind != "text"]
    report = "\n".join(m.render() for m in root_causes(expected, mismatches)[:30])
    assert checked > 450
    assert len(shapes) / checked < 0.05, report


def test_sales_dashboard_looks_like_its_thumbnail(
    sales: tuple[Path, Path, str],
    jdk: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    """Stage 6 visual check: the rendered screen against the board picture Penpot keeps in
    the file. Text edges always differ a little (font rendering); paint, images, booleans
    and masks must match. Measured: 1.5 % with Poppins, 2.2 % without."""
    design, out, cp = sales
    screen, size = _sales_screen(design, out)
    reference = board_thumbnail(read_package(design), screen)
    assert reference is not None
    (tmp_path / "reference.png").write_bytes(reference)
    snap = (f"-Dsnap={tmp_path}",)
    _run(jdk, cp, "LayoutDump", "com.example.sales", screen.constant, *size, props=snap)
    actual = tmp_path / f"{screen.constant.lower()}-{size[0]}x{size[1]}.png"
    result = _run(
        jdk,
        cp,
        "ImageDiff",
        str(tmp_path / "reference.png"),
        str(actual),
        str(tmp_path / "diff.png"),
        "48",
    )
    found = re.search(r"pixels (\d+) differing (\d+)", result)
    assert found, result
    share = int(found.group(2)) / int(found.group(1))
    assert share < 0.03, f"{share:.1%} piksel farklı; fark görüntüsü: {tmp_path / 'diff.png'}"
