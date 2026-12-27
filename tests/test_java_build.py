"""Builds generated projects with Maven and JDK 11 and drives them headless (SPEC Ek B, ADR-005).

Needs JDK 11 (P2FX_JAVA_HOME, JAVA_HOME or ~/.local/opt/jdk-11*) and `mvn` on PATH; skipped
otherwise. Maven may download JavaFX on the first run.
"""

from __future__ import annotations

import itertools
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from penpot2fx.cli import main
from penpot2fx.errors import ExitCode
from penpot_factory import CONTROL_PANEL_YAML, LOGIN_YAML, build_control_panel, build_login

pytestmark = [pytest.mark.java, pytest.mark.slow]

HARNESS = Path(__file__).parent / "java"

CAN_LOGIN = """\
package com.example.login.frontend.login;

import com.example.login.contract.login.LoginApi;
import com.example.login.frontend.Navigator;
import java.util.concurrent.Executor;

public class LoginViewModel extends LoginViewModelBase {
    public LoginViewModel(LoginApi api, Navigator navigator, Executor ui) {
        super(api, navigator, ui);
    }

    @Override
    protected boolean canLogin() {
        return !usernameProperty().get().trim().isEmpty();
    }
}
"""


def _java_home() -> Path:
    candidates = [os.environ.get("P2FX_JAVA_HOME"), os.environ.get("JAVA_HOME")]
    candidates += [str(p) for p in sorted(Path.home().glob(".local/opt/jdk-11*"))]
    for candidate in candidates:
        if not candidate:
            continue
        release = Path(candidate) / "release"
        if release.is_file() and 'JAVA_VERSION="11' in release.read_text():
            return Path(candidate)
    pytest.skip("JDK 11 bulunamadı (P2FX_JAVA_HOME)")


@pytest.fixture(scope="module")
def jdk() -> Path:
    if shutil.which("mvn") is None:
        pytest.skip("mvn bulunamadı")
    return _java_home()


def _env(jdk: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["JAVA_HOME"] = str(jdk)
    return env


def _mvn(jdk: Path, project: Path, *goals: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["mvn", "-q", "-B", *goals],
        cwd=project,
        env=_env(jdk),
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def _classpath(project: Path) -> str:
    jars = [next((project / "app/target").glob("*.jar"))]
    jars += sorted((project / "app/target/lib").glob("*.jar"))
    return os.pathsep.join(str(j) for j in jars)


def _build(tmp: Path, jdk: Path, name: str, design: Path, yaml: str) -> tuple[Path, str]:
    out = tmp / name
    out.mkdir()
    (out / "p2fx.yaml").write_text(yaml, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    if name == "login":
        vm = next(out.rglob("LoginViewModel.java"))
        vm.write_text(CAN_LOGIN, encoding="utf-8")  # SPEC Ek B 1: hand-written hook
    result = _mvn(jdk, out, "package")
    assert result.returncode == 0, result.stdout + result.stderr
    classes = tmp / f"{name}-harness"
    cp = _classpath(out)
    check = {"login": "LoginCheck.java", "panel": "ControlPanelCheck.java"}[name]
    sources = [str(HARNESS / "Fx.java"), str(HARNESS / check)]
    subprocess.run(
        [str(jdk / "bin/javac"), "-d", str(classes), "-cp", cp, *sources], check=True, timeout=120
    )
    return out, os.pathsep.join([str(classes), cp])


def _run(jdk: Path, cp: str, main_class: str, *args: str, props: tuple[str, ...] = ()) -> str:
    """Runs a harness program; JavaFX needs a display, so skip when there is none."""
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [str(jdk / "bin/java"), *props, "-cp", cp, main_class, *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if "Unable to open DISPLAY" in result.stderr:
        pytest.skip("JavaFX için ekran yok")
    assert result.returncode == 0, result.stdout + result.stderr
    css = css_warnings(result.stderr)
    assert not css, "JavaFX CSS uyarıları:\n" + "\n".join(css)
    return result.stdout


# JavaFX reports stylesheet problems through java.util.logging on stderr: a source line
# naming the class, then the message (SPEC Stage 6: no CSS warnings)
CSS_SOURCES = ("javafx.css.", "javafx.scene.CssStyleHelper", "com.sun.javafx.css.")


def css_warnings(stderr: str) -> list[str]:
    lines = stderr.splitlines()
    return [
        f"{source.strip()}: {message.strip()}"
        for source, message in itertools.pairwise(lines)
        if any(name in source for name in CSS_SOURCES)
    ]


@pytest.fixture(scope="module")
def login_app(tmp_path_factory: pytest.TempPathFactory, jdk: Path) -> tuple[Path, str]:
    tmp = tmp_path_factory.mktemp("java")
    design = build_login().write_v1(tmp / "login.penpot")
    return _build(tmp, jdk, "login", design, LOGIN_YAML)


@pytest.mark.parametrize(
    ("scenario", "props"),
    [
        ("empty", ()),  # Ek B 1
        ("ok", ()),  # Ek B 2
        ("fail", ("-Dapp.mock.fail=login",)),  # Ek B 3
        ("real", ("-Dapp.backend=real",)),  # Ek B 4
    ],
)
def test_login_behaviour(
    login_app: tuple[Path, str], jdk: Path, tmp_path: Path, scenario: str, props: tuple[str, ...]
) -> None:
    _, cp = login_app
    out = _run(jdk, cp, "LoginCheck", scenario, str(tmp_path), props=props)
    assert f"OK {scenario}" in out
    if scenario == "real":
        assert "Henüz uygulanmadı: LoginApi.login" in out


def test_regeneration_with_new_button_still_builds(
    login_app: tuple[Path, str], jdk: Path, tmp_path: Path
) -> None:
    """Ek B 5: the hand-written ViewModel survives and every module still compiles."""
    project, _ = login_app
    vm = next(project.rglob("LoginViewModel.java"))
    design = build_login(forgot=True).write_v1(tmp_path / "login2.penpot")
    assert main(["generate", str(design), "--out", str(project)]) == ExitCode.OK
    assert vm.read_text(encoding="utf-8") == CAN_LOGIN
    result = _mvn(jdk, project, "package")
    assert result.returncode == 0, result.stdout + result.stderr


def test_javafx_import_in_backend_does_not_compile(login_app: tuple[Path, str], jdk: Path) -> None:
    project, _ = login_app
    bad = project / "backend/src/main/java/com/example/login/backend/Bad.java"
    bad.write_text(
        "package com.example.login.backend;\n\n"
        "final class Bad {\n"
        "    javafx.beans.property.SimpleStringProperty name;\n"
        "}\n",
        encoding="utf-8",
    )
    try:
        result = _mvn(jdk, project, "-pl", "backend", "-am", "compile")
    finally:
        bad.unlink()
    assert result.returncode != 0
    assert "package javafx.beans.property does not exist" in result.stdout + result.stderr


def test_control_panel_live_state(
    tmp_path_factory: pytest.TempPathFactory, jdk: Path, tmp_path: Path
) -> None:
    tmp = tmp_path_factory.mktemp("panel")
    design = build_control_panel().write_v1(tmp / "panel.penpot")
    _, cp = _build(tmp, jdk, "panel", design, CONTROL_PANEL_YAML)
    out = _run(jdk, cp, "ControlPanelCheck", "live")
    assert "OK live" in out
    out = _run(jdk, cp, "ControlPanelCheck", "fail", props=("-Dapp.mock.fail=requestValve",))
    assert "Mock failure: ControlPanel.requestValve" in out


def test_accepted_rename_breaks_only_the_reported_line(
    tmp_path_factory: pytest.TempPathFactory, jdk: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """SPEC 6: the user's @Override fails to compile where the report says; fixing it builds."""
    tmp = tmp_path_factory.mktemp("rename")
    project, _ = _build(tmp, jdk, "login", build_login().write_v1(tmp / "v1.penpot"), LOGIN_YAML)
    renamed = build_login(login_id="signIn").write_v1(tmp / "v2.penpot")
    capsys.readouterr()
    assert main(["generate", str(renamed), "--out", str(project), "--accept-renames"]) == 0
    printed = capsys.readouterr().out
    vm = next(project.rglob("LoginViewModel.java"))
    relative = vm.relative_to(project).as_posix()
    line = next(n for n, text in enumerate(CAN_LOGIN.splitlines(), 1) if "canLogin()" in text)
    assert f"{relative}:{line}: canLogin → canSignIn" in printed
    result = _mvn(jdk, project, "package")
    assert result.returncode != 0
    assert f"LoginViewModel.java:[{line - 1},5] method does not override" in result.stdout
    vm.write_text(CAN_LOGIN.replace("canLogin()", "canSignIn()"), encoding="utf-8")
    example = next(project.rglob("LoginViewModelTest.java"))
    assert f"{example.relative_to(project).as_posix()}:" in printed  # reported as well
    example.unlink()  # the user drops the example test instead of renaming in it
    result = _mvn(jdk, project, "package")
    assert result.returncode == 0, result.stdout + result.stderr


def test_css_warnings_are_found() -> None:
    stderr = (
        "Dec 27, 2026 11:36:40 AM javafx.css.CssParser declaration\n"
        "WARNING: CSS Error parsing '*{-fx-background-size: wrong}'\n"
        "Dec 27, 2026 11:36:40 AM com.sun.javafx.application.PlatformImpl startup\n"
        "WARNING: Unsupported JavaFX configuration\n"
    )
    assert css_warnings(stderr) == [
        "Dec 27, 2026 11:36:40 AM javafx.css.CssParser declaration: "
        "WARNING: CSS Error parsing '*{-fx-background-size: wrong}'"
    ]
