"""Writer: generated files are replaced as a unit, user files are never overwritten."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from penpot2fx import writer
from penpot2fx.generators.files import OutputFile, Owner


def _files(version: str = "1") -> list[OutputFile]:
    return [
        OutputFile("pom.xml", f"<project>{version}</project>\n", Owner.GENERATED),
        OutputFile("a/src/main/generated/A.java", f"class A {{}} // {version}\n", Owner.GENERATED),
        OutputFile("a/src/main/java/User.java", f"class User {{}} // {version}\n", Owner.USER),
    ]


def _write(out: Path, files: list[OutputFile], *, force: bool = False) -> writer.WritePlan:
    result = writer.plan(out, files, {"id-1": "Login"}, force=force)
    writer.apply(result)
    return result


def test_first_run_writes_everything_and_lock(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    result = _write(out, _files())
    assert len(result.write) == 3
    lock = json.loads((out / writer.LOCK).read_text())
    assert set(lock["files"]) == {"pom.xml", "a/src/main/generated/A.java"}  # no user files
    assert lock["ids"] == {"id-1": "Login"}
    assert not (out / writer.TMP).exists()


def test_regeneration_keeps_user_files_and_updates_generated(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    _write(out, _files("1"))
    (out / "a/src/main/java/User.java").write_text("my code\n")
    result = _write(out, _files("2"))
    assert (out / "a/src/main/java/User.java").read_text() == "my code\n"
    assert "// 2" in (out / "a/src/main/generated/A.java").read_text()
    assert result.user_kept == ["a/src/main/java/User.java"]


def test_unchanged_regeneration_writes_nothing(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    _write(out, _files())
    result = writer.plan(out, _files(), {"id-1": "Login"})
    assert result.write == []
    assert len(result.unchanged) == 2


def test_hand_edited_generated_file_stops_unless_forced(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    _write(out, _files("1"))
    (out / "pom.xml").write_text("edited\n")
    with pytest.raises(writer.WriteError, match="elle değiştirilmiş"):
        _write(out, _files("2"))
    assert (out / "pom.xml").read_text() == "edited\n"  # nothing written
    assert "// 1" in (out / "a/src/main/generated/A.java").read_text()
    _write(out, _files("2"), force=True)
    assert (out / "pom.xml").read_text() == "<project>2</project>\n"


def test_stale_generated_files_are_removed(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    _write(out, _files())
    result = _write(out, [f for f in _files() if not f.path.endswith("A.java")])
    assert result.delete == ["a/src/main/generated/A.java"]
    assert not (out / "a/src/main/generated").exists()  # empty folders go too
    assert (out / "a/src/main/java/User.java").exists()


def test_foreign_folder_is_refused_but_p2fx_yaml_alone_is_fine(tmp_path: Path) -> None:
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "notes.txt").write_text("x")
    with pytest.raises(writer.WriteError, match="penpot2fx projesi değil"):
        writer.plan(foreign, _files(), {})
    writer.plan(foreign, _files(), {}, force=True)
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    (fresh / "p2fx.yaml").write_text("screens: {}\n")
    (fresh / "fonts").mkdir()  # the default font folder beside p2fx.yaml
    (fresh / "fonts" / "A.ttf").write_bytes(b"font")
    _write(fresh, _files())
    assert (fresh / "p2fx.yaml").read_text() == "screens: {}\n"
    assert (fresh / "fonts" / "A.ttf").read_bytes() == b"font"


def test_paths_may_not_leave_the_project(tmp_path: Path) -> None:
    with pytest.raises(writer.WriteError, match="geçersiz"):
        writer.plan(tmp_path / "p", [OutputFile("../x.java", "", Owner.GENERATED)], {})
    out = tmp_path / "p"
    out.mkdir()
    (tmp_path / "elsewhere").mkdir()
    (out / "link").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(writer.WriteError, match="dışına"):
        writer.plan(out, [OutputFile("link/x.java", "", Owner.GENERATED)], {}, force=True)


def test_failed_move_restores_the_previous_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "proj"
    _write(out, _files("1"))
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    real_replace = os.replace
    calls = {"n": 0}

    def flaky(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        calls["n"] += 1
        if calls["n"] == 4:
            raise OSError("disk full")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(writer.WriteError, match="eski hâline"):
        _write(out, _files("2"))
    monkeypatch.undo()
    after = {p: p.read_bytes() for p in out.rglob("*") if p.is_file() and writer.TMP not in str(p)}
    assert after == before


def test_corrupt_lock_is_reported(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    (out / ".p2fx").mkdir(parents=True)
    (out / writer.LOCK).write_text("{not json")
    with pytest.raises(writer.WriteError, match="okunamadı"):
        writer.plan(out, _files(), {})


def test_nothing_changed_touches_nothing(tmp_path: Path) -> None:
    out = tmp_path / "proj"
    _write(out, _files())
    stamps = {p: p.stat().st_mtime_ns for p in out.rglob("*") if p.is_file()}
    _write(out, _files())
    assert {p: p.stat().st_mtime_ns for p in out.rglob("*") if p.is_file()} == stamps
