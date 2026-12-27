"""Stage 10: `p2fx verify` and the generated example tests (ADR-015)."""

from __future__ import annotations

import json
import os
import shutil
import struct
import zlib
from collections.abc import Callable
from pathlib import Path

import pytest

from penpot2fx import verify
from penpot2fx.cli import main
from penpot2fx.errors import ExitCode
from penpot_factory import LOGIN_YAML, build_login
from test_java_build import jdk  # noqa: F401

PKG = "com/example/login"
LOGIN_TEST = f"frontend/src/test/java/{PKG}/frontend/login/LoginViewModelTest.java"


def _project(tmp_path: Path, yaml: str = LOGIN_YAML) -> Path:
    design = build_login().write_v1(tmp_path / "login.penpot")
    out = tmp_path / "login"
    out.mkdir()
    (out / "p2fx.yaml").write_text(yaml, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    return out


def test_every_screen_gets_an_example_test(tmp_path: Path) -> None:
    out = _project(tmp_path)
    test = (out / LOGIN_TEST).read_text(encoding="utf-8")
    assert test.startswith("// Example written once by penpot2fx")
    assert "new LoginViewModel(new LoginApi() { }, navigator, Runnable::run)" in test
    # the request's inputs get values first, so a canLogin() hook lets the call through
    assert 'viewModel.usernameProperty().set("username");' in test
    assert "viewModel.login();" in test
    assert 'return CompletableFuture.completedFuture(new LoginResponse("displayName"));' in test
    assert "javafx" not in test  # runs without JavaFX started (SPEC 10.1)
    pom = (out / "pom.xml").read_text(encoding="utf-8")
    assert "<artifactId>junit-jupiter</artifactId>" in pom
    assert "<scope>test</scope>" in pom
    dashboard = out / f"frontend/src/test/java/{PKG}/frontend/dashboard/DashboardViewModelTest.java"
    assert dashboard.is_file()


def test_an_example_test_is_written_once(tmp_path: Path) -> None:
    out = _project(tmp_path)
    design = tmp_path / "login.penpot"
    (out / LOGIN_TEST).write_text("// mine\n", encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    assert (out / LOGIN_TEST).read_text(encoding="utf-8") == "// mine\n"
    (out / LOGIN_TEST).unlink()  # deleted by the user: not written again
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    assert not (out / LOGIN_TEST).exists()


def test_the_lock_keeps_what_verify_needs(tmp_path: Path) -> None:
    out = _project(tmp_path)
    lock = json.loads((out / ".p2fx/lock.json").read_text(encoding="utf-8"))
    info = lock["verify"]
    assert info["package"] == "com.example.login"
    assert info["artifact"] == "myapp"
    assert [(s["name"], s["constant"], s["board"]) for s in info["screens"]] == [
        ("Login", "LOGIN", "screen:Login"),
        ("Dashboard", "DASHBOARD", "screen:Dashboard"),
    ]


def test_verify_refuses_an_old_project(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = _project(tmp_path)
    lock_path = out / ".p2fx/lock.json"
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    del lock["verify"]
    lock_path.write_text(json.dumps(lock), encoding="utf-8")
    assert main(["verify", "--out", str(out)]) == ExitCode.USER_ERROR
    assert "yeniden üretin" in capsys.readouterr().err


def test_references_are_found_by_screen_or_board_name(tmp_path: Path) -> None:
    (tmp_path / "reference").mkdir()
    screen = {"name": "MainPanel", "board": "01 — Main Control Panel"}
    assert verify._reference(tmp_path, screen) is None
    by_board = tmp_path / "reference/01 — Main Control Panel.png"
    by_board.write_bytes(b"png")
    assert verify._reference(tmp_path, screen) == by_board
    by_name = tmp_path / "reference/MainPanel.png"
    by_name.write_bytes(b"png")
    assert verify._reference(tmp_path, screen) == by_name  # the screen name comes first


def test_surefire_reports_are_counted(tmp_path: Path) -> None:
    reports = tmp_path / "frontend/target/surefire-reports"
    reports.mkdir(parents=True)
    (reports / "TEST-a.LoginViewModelTest.xml").write_text(
        """<testsuite name="a.LoginViewModelTest" tests="3">
  <testcase classname="a.LoginViewModelTest" name="opensWithoutABackend"/>
  <testcase classname="a.LoginViewModelTest" name="loginCallsTheBackend">
    <failure message="expected: &lt;[login]&gt; but was: &lt;[]&gt;" type="AssertionFailedError"/>
  </testcase>
  <testcase classname="a.LoginViewModelTest" name="later"><skipped/></testcase>
</testsuite>""",
        encoding="utf-8",
    )
    result = verify.Result()
    verify._tests(tmp_path, result)
    assert (result.tests, result.skipped) == (3, 1)
    assert result.failures == [
        "LoginViewModelTest.loginCallsTheBackend: expected: <[login]> but was: <[]>"
    ]
    assert result.exit_code(strict=False) == ExitCode.USER_ERROR


def test_css_warnings_and_exit_codes() -> None:
    stderr = "\n".join(
        [
            "Dec 27, 2026 4:35:43 PM com.sun.javafx.application.PlatformImpl startup",
            "WARNING: Unsupported JavaFX configuration: classes were loaded from 'unnamed module'",
            "Dec 27, 2026 4:35:44 PM javafx.css.CssParser term",
            "WARNING: CSS Error parsing file:/x/login.css: Expected '<number>' while parsing",
        ]
    )
    warnings = verify._css_warnings(stderr)
    assert warnings == ["CSS Error parsing file:/x/login.css: Expected '<number>' while parsing"]
    result = verify.Result(build_ok=True, css_warnings=warnings)
    result.screens = [verify.ScreenResult("Login", "screen:Login", "reference/Login.png")]
    result.screens[0].pixels, result.screens[0].differing = 100, 2
    assert (result.exit_code(strict=False), result.exit_code(strict=True)) == (0, 2)
    result.screens[0].differing = 4  # 4% > 3%
    assert result.over == result.screens
    assert result.warnings == 2
    result.screens[0].error = "boom"
    assert result.exit_code(strict=False) == ExitCode.USER_ERROR


def _png(path: Path, width: int, height: int, rgb: tuple[int, int, int]) -> None:
    """A plain PNG without Pillow."""
    row = b"\x00" + bytes(rgb) * width
    raw = zlib.compress(row * height)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    )


@pytest.mark.java
@pytest.mark.slow
def test_verify_builds_tests_and_compares_in_one_command(
    tmp_path: Path,
    jdk: Path,  # noqa: F811
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("JAVA_HOME", str(jdk))
    monkeypatch.delenv("PYTHONPATH", raising=False)
    if not os.environ.get("DISPLAY"):
        pytest.skip("DISPLAY yok")
    design = build_login().write_v1(tmp_path / "app.penpot")
    out = tmp_path / "app"
    out.mkdir()
    (out / "p2fx.yaml").write_text(LOGIN_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    capsys.readouterr()

    # 1. no reference yet: built, the example tests pass, every screen is drawn
    assert main(["verify", "--out", str(out)]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert "Derleme: başarılı. Testler: 3 test, 0 başarısız." in printed
    assert "Login: çizildi, referans yok" in printed
    pictures = out / "verify"
    assert {p.name for p in pictures.glob("*.png")} == {
        "Login.png",
        "Dashboard.png",
    }
    report = (pictures / "verify-report.md").read_text(encoding="utf-8")
    assert "| Login | screen:Login | - | - | referans yok |" in report

    # 2. the drawn screen as its own reference: no difference
    (out / "reference").mkdir()
    shutil.copy(pictures / "Login.png", out / "reference/Login.png")
    _png(out / "reference/screen:Dashboard.png", 400, 300, (255, 0, 255))  # by board name
    assert main(["verify", "--out", str(out), "--skip-build"]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert "Derleme" not in printed
    assert "Login: fark %0.00 (geçti)" in printed
    assert "Dashboard: fark %100.00 (EŞİĞİN ÜSTÜNDE)" in printed
    assert (pictures / "Login-diff.png").is_file()
    report = (pictures / "verify-report.md").read_text(encoding="utf-8")
    assert "| Dashboard | screen:Dashboard | `reference/screen:Dashboard.png` | %100.00 |" in report
    assert "![Login fark](Login-diff.png)" in report
    # a difference over the threshold is a warning: exit 2 only with --strict
    assert main(["verify", "--out", str(out), "--skip-build", "--strict"]) == ExitCode.WARNINGS
    assert (
        main(["verify", "--out", str(out), "--skip-build", "--strict", "--threshold", "100"])
        == ExitCode.OK
    )
    capsys.readouterr()

    # 3. a failing test fails verify, with its name
    test = out / LOGIN_TEST
    test.write_text(
        test.read_text(encoding="utf-8").replace(
            "assertFalse(viewModel.loginRunningProperty().get());",
            'assertEquals("x", "y", "broken on purpose");',
        ),
        encoding="utf-8",
    )
    assert main(["verify", "--out", str(out)]) == ExitCode.USER_ERROR
    printed = capsys.readouterr().out
    assert "Derleme: BAŞARISIZ. Testler: 3 test, 1 başarısız." in printed
    assert "başarısız: LoginViewModelTest.loginCallsTheBackend: broken on purpose" in printed


HMI_PAGE = "Maritime HMI — Operator Console"
HMI_YAML = f"""\
project:
  package: com.example.hmi
overrides:
  "{HMI_PAGE}/01 — Main Control Panel": {{ role: screen, id: MainPanel }}
  "{HMI_PAGE}/02 — Manual Input": {{ role: screen, id: ManualInput }}
  "{HMI_PAGE}/03 — Warning State": {{ role: screen, id: WarningState }}
"""


@pytest.mark.java
@pytest.mark.slow
def test_the_hmi_sample_verifies(
    tmp_path: Path,
    jdk: Path,  # noqa: F811
    public_sample: Callable[[str], Path],
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The user's maritime HMI: Penpot keeps no board pictures in it, so screens are drawn
    without a reference; they must build, pass their tests and draw without CSS warnings."""
    design = public_sample("Yeni_Dosya.penpot")
    monkeypatch.setenv("JAVA_HOME", str(jdk))
    monkeypatch.delenv("PYTHONPATH", raising=False)
    if not os.environ.get("DISPLAY"):
        pytest.skip("DISPLAY yok")
    out = tmp_path / "hmi"
    out.mkdir()
    (out / "p2fx.yaml").write_text(HMI_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    capsys.readouterr()
    assert main(["verify", str(design), "--out", str(out), "--strict"]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert "Derleme: başarılı. Testler: 3 test, 0 başarısız." in printed
    for name in ("MainPanel", "ManualInput", "WarningState"):
        assert f"{name}: çizildi, referans yok" in printed
    assert "CSS" not in printed
    # a screen without a reference is drawn and reported, not a warning
    report = (out / "verify/verify-report.md").read_text(encoding="utf-8")
    assert "Referans resmi olmayan ekranlar yalnızca çizildi" in report


def test_the_report_says_what_to_do_next(tmp_path: Path) -> None:
    out = _project(tmp_path)
    report = (out / "p2fx-report.md").read_text(encoding="utf-8")
    steps = report.split("## Sıradaki işler", 1)[1]
    assert "p2fx verify --out ." in report.split("## Ekranlar", 1)[0]  # in Çalıştırma
    assert "`reference/` klasörüne koyun (`Login.png` ya da board adıyla" in steps
    assert "`frontend/src/test/java/.../LoginViewModelTest.java`" in steps
    assert "rolü yok" not in steps  # nothing of the kind in this design


@pytest.mark.slow
def test_the_report_names_missing_fonts_and_roleless_clicks(
    tmp_path: Path, public_sample: Callable[[str], Path]
) -> None:
    design = public_sample("Yeni_Dosya.penpot")
    out = tmp_path / "hmi"
    out.mkdir()
    (out / "p2fx.yaml").write_text(HMI_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    steps = (out / "p2fx-report.md").read_text(encoding="utf-8").split("## Sıradaki işler", 1)[1]
    assert "tıklanabilir öğenin rolü yok" in steps
    assert "`fonts/` klasörüne koyun: IBM Plex Mono, IBM Plex Sans." in steps
    assert "board adıyla `01 — Main Control Panel.png`" in steps
