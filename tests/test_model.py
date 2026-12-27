"""Model helpers: main file selection, traversal, inspect output."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from penpot2fx.cli import main
from penpot2fx.errors import ExitCode, P2fxError
from penpot2fx.inspect import summarize_file
from penpot2fx.reader import read_package
from penpot_factory import DesignBuilder, build_kitchen_sink


def _two_files(tmp_path: Path, *, related: bool) -> Path:
    b = DesignBuilder()
    app = b.file("App")
    b.page(app, "Main")
    lib = b.file("Library")
    b.page(lib, "Lib")
    if related:
        b.relations.append([app.id, lib.id])
    return b.write_v1(tmp_path / "multi.penpot")


def test_main_file_is_the_one_not_used_as_library(tmp_path: Path) -> None:
    package = read_package(_two_files(tmp_path, related=True))
    assert package.main_file().name == "App"
    assert package.main_file("Library").name == "Library"


def test_component_is_found_in_its_component_file(tmp_path: Path) -> None:
    b = DesignBuilder()
    app = b.file("App")
    lib = b.file("Library")
    b.relations.append([app.id, lib.id])
    comp_id = b.new_id()
    lib.components[comp_id] = {"id": comp_id, "name": "Button"}
    page = b.page(app, "Main")
    b.add(page, "frame", "instance", componentId=comp_id, componentFile=lib.id)
    b.add(page, "frame", "dangling", componentId=b.new_id(), componentFile=lib.id)
    package = read_package(b.write_v1(tmp_path / "libs.penpot"))
    main_file = package.main_file()
    shapes = {s.name: s for s in main_file.pages[0].shapes.values()}
    assert package.find_component(shapes["instance"], main_file) == {
        "id": comp_id,
        "name": "Button",
    }
    assert package.find_component(shapes["dangling"], main_file) is None
    assert package.find_component(shapes["Root Frame"], main_file) is None


def test_ambiguous_main_file_requires_selector(tmp_path: Path) -> None:
    package = read_package(_two_files(tmp_path, related=False))
    with pytest.raises(P2fxError, match="--file"):
        package.main_file()
    with pytest.raises(P2fxError, match="pakette yok"):
        package.main_file("Nope")


def test_tree_traversal_and_descriptions(tmp_path: Path) -> None:
    package = read_package(build_kitchen_sink().write_v1(tmp_path / "k.penpot"))
    page = package.main_file().pages[0]
    names = [s.name for s in page.walk()]
    # walk() keeps Penpot's `shapes` order; flex row/column store children reversed
    assert names[:2] == ["Root Frame", "screen:Login"]
    assert names.index("form:credentials") < names.index("Hoş geldiniz")
    assert [b.name for b in page.top_level_boards()] == ["screen:Login"]
    label = next(s for s in page.shapes.values() if s.name == "Giriş yap")
    assert (
        page.describe(label)
        == "Login page / screen:Login / form:credentials / button:login / Giriş yap"
    )
    assert page.flows
    assert page.flows[0]["name"] == "Main"
    assert package.main_file().pages[1].background == "#E2E8F0"


def test_inspect_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_kitchen_sink().write_v1(tmp_path / "k.penpot")
    assert main(["inspect", str(path)]) == ExitCode.OK
    out = capsys.readouterr().out
    assert "Düzen: sürüm 1" in out
    assert "[ana dosya]" in out
    assert "screen:Login (360.5x640.25)" in out
    assert "Token: 4 token, 2 set, 1 tema" in out
    assert "Etkin token: 4 çözüldü, 0 çözülemedi" in out
    assert "Poppins: 500" in out


def test_inspect_is_deterministic(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_kitchen_sink().write_v1(tmp_path / "k.penpot")
    main(["inspect", str(path)])
    first = capsys.readouterr().out
    main(["inspect", str(path)])
    assert capsys.readouterr().out == first


def test_inspect_user_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["inspect", str(tmp_path / "missing.penpot")]) == ExitCode.USER_ERROR
    assert "bulunamadı" in capsys.readouterr().err
    multi = _two_files(tmp_path, related=False)
    assert main(["inspect", str(multi)]) == ExitCode.OK  # inspect lists all files
    assert main(["inspect", str(multi), "--file", "Nope"]) == ExitCode.USER_ERROR


@pytest.mark.slow
@pytest.mark.parametrize(
    ("name", "shapes", "pages"),
    [
        ("sales-dashboard-example-template.penpot", 3211, 5),
        ("Prototype examples v1.2.penpot", 657, 7),
        ("Variant examples v1.penpot", 1484, 8),
        ("Yeni_Dosya.penpot", 4098, 2),
    ],
)
def test_public_samples_read_cleanly(
    public_sample: Callable[[str], Path], name: str, shapes: int, pages: int
) -> None:
    package = read_package(public_sample(name))
    assert package.layout_version == 1
    penpot_file = package.main_file()
    assert penpot_file.shape_count == shapes
    assert len(penpot_file.pages) == pages
    assert not package.diagnostics.items, [d.render() for d in package.diagnostics]
    for page in penpot_file.pages:
        assert sum(1 for _ in page.walk()) == len(page.shapes)  # every shape reachable


def test_sales_dashboard_matches_spec_table(public_sample: Callable[[str], Path]) -> None:
    penpot_file = read_package(public_sample("sales-dashboard-example-template.penpot")).main_file()
    summary = summarize_file(penpot_file)
    assert summary.layouts["flex"] == 528
    assert summary.layouts["grid"] == 48
    assert len(penpot_file.components) == 129
