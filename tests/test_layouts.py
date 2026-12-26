"""Stage 1 acceptance: the same design in layouts 1, 2 and 3 gives the same model."""

from __future__ import annotations

import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from penpot2fx.reader import read_package
from penpot_factory import assert_close, build_kitchen_sink, convert_v1, snapshot


@pytest.fixture
def v1_path(tmp_path: Path) -> Path:
    return build_kitchen_sink().write_v1(tmp_path / "design-v1.penpot")


@pytest.mark.parametrize(
    "options",
    [
        {"version": 2},
        {"version": 3},
        {"version": 2, "budget": 600},  # many page and family chunks
        {"version": 3, "budget": 600},
        {"version": 2, "inline_pages": True, "unchunked_families": True},
        {"version": 3, "inline_pages": True},
    ],
    ids=["v2", "v3", "v2-small-chunks", "v3-small-chunks", "v2-inline", "v3-inline"],
)
def test_layouts_give_same_model(tmp_path: Path, v1_path: Path, options: dict[str, object]) -> None:
    target = tmp_path / "converted.penpot"
    version = options.pop("version")
    assert isinstance(version, int)
    convert_v1(v1_path, target, version, **options)  # type: ignore[arg-type]
    expected = read_package(v1_path)
    actual = read_package(target)
    assert actual.layout_version == version
    assert_close(snapshot(expected), snapshot(actual))
    assert not expected.diagnostics.items, [d.render() for d in expected.diagnostics]
    assert not actual.diagnostics.items, [d.render() for d in actual.diagnostics]


def test_small_budget_really_splits(tmp_path: Path, v1_path: Path) -> None:
    target = tmp_path / "split.penpot"
    convert_v1(v1_path, target, 3, budget=600)
    names = zipfile.ZipFile(target).namelist()
    page_chunks = [n for n in names if "/pages/" in n and n.endswith(".json.zstd")]
    assert len(page_chunks) > 5
    assert any(n.startswith("objects/chunks/") for n in names)


SAMPLES = [
    "sales-dashboard-example-template.penpot",
    "Prototype examples v1.2.penpot",
    "Variant examples v1.penpot",
]


@pytest.mark.slow
@pytest.mark.parametrize("name", SAMPLES)
@pytest.mark.parametrize("version", [2, 3])
def test_public_sample_in_every_layout(
    tmp_path: Path, public_sample: Callable[[str], Path], name: str, version: int
) -> None:
    source = public_sample(name)
    target = tmp_path / f"sample-v{version}.penpot"
    convert_v1(source, target, version)
    assert_close(snapshot(read_package(source)), snapshot(read_package(target)))
