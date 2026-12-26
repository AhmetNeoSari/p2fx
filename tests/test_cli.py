"""CLI skeleton (Stage 0): help, version, exit codes, stub commands."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from penpot2fx import __version__
from penpot2fx.cli import main
from penpot2fx.errors import ExitCode

COMMANDS = ["inspect", "lint", "generate", "diff", "verify", "rules"]


def _clean_env() -> dict[str, str]:
    # A foreign PYTHONPATH (e.g. ROS on the dev machine) must not leak into the tool.
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def test_help_lists_every_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for command in COMMANDS:
        assert command in out


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"p2fx {__version__}"


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["unknown-command"],
        ["generate", "design.penpot"],  # --out missing
        ["lint", "design.penpot", "--format", "html"],
    ],
)
def test_usage_errors_exit_with_user_error(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == ExitCode.USER_ERROR
    assert "p2fx" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("argv", "stage"),
    [
        (["inspect", "x.penpot"], 1),
        (["lint", "x.penpot"], 2),
        (["generate", "x.penpot", "--out", "out"], 3),
        (["diff", "x.penpot", "--out", "out"], 4),
        (["verify", "--out", "out"], 10),
        (["rules"], 2),
    ],
)
def test_stub_commands_report_their_stage(
    argv: list[str], stage: int, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(argv) == ExitCode.INTERNAL_ERROR
    err = capsys.readouterr().err
    assert "henüz uygulanmadı" in err
    assert f"Stage {stage}" in err


def test_module_entry_point_runs() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "penpot2fx", "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_clean_env(),
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Penpot" in result.stdout


def test_console_script_installed() -> None:
    script = Path(sys.executable).parent / "p2fx"
    if not script.exists():
        pytest.skip("p2fx betiği kurulu değil (pip install -e . yapılmamış)")
    result = subprocess.run(
        [str(script), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=_clean_env(),
        check=False,
    )
    assert result.returncode == 0, result.stderr
