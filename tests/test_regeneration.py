"""SPEC 6 (yeniden üretim): every case has a test here (Stage 4 acceptance).

Cases: hand-edited generated file, renamed layer (pending / diff / accepted), deleted element,
deleted screen, atomic write, second run gives an empty `git diff`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from penpot2fx import writer
from penpot2fx.cli import main
from penpot2fx.errors import ExitCode
from penpot_factory import LOGIN_YAML, build_login

PKG = "com/example/login"
VM = f"frontend/src/main/java/{PKG}/frontend/login/LoginViewModel.java"
API = f"contract/src/main/generated/{PKG}/contract/login/LoginApi.java"
VM_BASE = f"frontend/src/main/generated/{PKG}/frontend/login/LoginViewModelBase.java"
VM_TEST = f"frontend/src/test/java/{PKG}/frontend/login/LoginViewModelTest.java"
DASHBOARD_VM = f"frontend/src/main/java/{PKG}/frontend/dashboard/DashboardViewModel.java"
DASHBOARD_BASE = f"frontend/src/main/generated/{PKG}/frontend/dashboard/DashboardViewModelBase.java"
YAML_NO_NAV = LOGIN_YAML.replace("        onSuccess: Dashboard\n", "")

CAN_LOGIN = """\
package com.example.login.frontend.login;

import com.example.login.contract.login.LoginApi;
import com.example.login.frontend.Navigator;
import java.util.concurrent.Executor;

public class LoginViewModel extends LoginViewModelBase {
    public LoginViewModel(LoginApi api, Navigator navigator, Executor ui) {
        super(api, navigator, ui);
    }

    // canLogin in a comment is not a use
    @Override
    protected boolean canLogin() {
        return !usernameProperty().get().isEmpty();
    }
}
"""


def _design(tmp_path: Path, name: str, **options: Any) -> Path:
    return build_login(**options).write_v1(tmp_path / f"{name}.penpot")


def _generate(design: Path, out: Path, *extra: str) -> int:
    return main(["generate", str(design), "--out", str(out), *extra])


@pytest.fixture
def project(tmp_path: Path) -> Path:
    out = tmp_path / "login"
    out.mkdir()
    (out / "p2fx.yaml").write_text(LOGIN_YAML, encoding="utf-8")
    assert _generate(_design(tmp_path, "v1"), out) == ExitCode.OK
    (out / VM).write_text(CAN_LOGIN, encoding="utf-8")
    return out


def _snapshot(out: Path) -> dict[str, bytes]:
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def _lock(out: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((out / writer.LOCK).read_text(encoding="utf-8"))
    return data


# -- lock ------------------------------------------------------------------------------


def test_lock_maps_shape_ids_to_java_names(project: Path) -> None:
    lock = _lock(project)
    ids = lock["ids"]
    assert "Login" in ids.values()
    assert {"Login.username", "Login.password", "Login.login"} <= set(ids.values())
    assert all(key.count("/") == 1 for key in ids)  # page id / shape id
    assert {"login", "canLogin", "onLoginSuccess", "LoginApi"} <= set(lock["names"])
    assert VM in lock["user_files"]
    assert VM not in lock["files"]  # user files have no hash: they are never checked
    assert lock["files"][API].startswith("sha256:")


# -- hand-edited generated file --------------------------------------------------------


def test_hand_edited_generated_file(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / API).write_text((project / API).read_text() + "// mine\n")
    design = tmp_path / "v1.penpot"
    assert _generate(design, project) == ExitCode.USER_ERROR
    assert API in capsys.readouterr().err
    assert main(["diff", str(design), "--out", str(project)]) == ExitCode.OK
    assert f"! {API}" in capsys.readouterr().out
    assert _generate(design, project, "--force") == ExitCode.OK
    assert "// mine" not in (project / API).read_text()


# -- renamed layer ---------------------------------------------------------------------


def test_rename_keeps_the_java_name_until_accepted(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(project)
    design = _design(tmp_path, "v2", login_id="signIn")
    assert _generate(design, project) == ExitCode.OK
    out = capsys.readouterr().out
    assert "login → signIn" in out
    assert "bekliyor" in out
    after = _snapshot(project)
    changed = {k for k in after if after[k] != before.get(k)}
    assert changed <= {"p2fx-report.md", writer.LOCK}  # the Java is untouched
    report = (project / "p2fx-report.md").read_text()
    assert "eski hâliyle tutuldu" in report
    assert _lock(project)["ids"]  # pins stay
    assert any(v == "Login.login" for v in _lock(project)["ids"].values())
    assert _generate(design, project, "--strict") == ExitCode.WARNINGS


def test_diff_shows_what_accepting_would_break_and_writes_nothing(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(project)
    design = _design(tmp_path, "v2", login_id="signIn")
    assert main(["diff", str(design), "--out", str(project), "--accept-renames"]) == ExitCode.OK
    out = capsys.readouterr().out
    assert _snapshot(project) == before
    assert "uygulanacak" in out
    assert f"+ contract/src/main/generated/{PKG}/contract/login/SignInRequest.java" in out
    assert f"- contract/src/main/generated/{PKG}/contract/login/LoginRequest.java" in out
    assert f"{VM}:14: canLogin → canSignIn" in out
    assert f"{VM}:12" not in out  # the comment line
    assert "p2fx.yaml:6" in out  # still says `login:` (rename-yaml)


def test_accepted_rename_applies_new_names_and_reports_user_code(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = _design(tmp_path, "v2", login_id="signIn")
    assert _generate(design, project, "--accept-renames") == ExitCode.OK
    capsys.readouterr()
    api = (project / API).read_text()
    assert "signIn(SignInRequest request)" in api
    assert " login(" not in api
    assert (project / VM).read_text() == CAN_LOGIN  # never rewritten
    report = (project / "p2fx-report.md").read_text()
    assert f"`{VM}:14`: `canLogin` → `canSignIn`" in report
    assert f"`{VM_TEST}:" in report  # the example test is hand-written code too
    lock = _lock(project)
    assert "canLogin" in lock["vanished"]  # reported again until fixed
    assert any(item.endswith("=login") for item in lock["aliases"])

    # next plain run: p2fx.yaml still says `login`, which keeps working with a warning
    assert _generate(design, project) == ExitCode.OK
    out = capsys.readouterr().out
    assert "p2fx.yaml:6" in out
    assert f"{VM}:14: canLogin" in out  # still listed until the user fixes it

    # the user fixes both: the warning, the alias and the vanished name disappear
    (project / "p2fx.yaml").write_text(LOGIN_YAML.replace("login:", "signIn:"), encoding="utf-8")
    (project / VM).write_text(CAN_LOGIN.replace("canLogin()", "canSignIn()"), encoding="utf-8")
    (project / VM_TEST).unlink()  # the user drops the example test (written once, never again)
    assert _generate(design, project, "--strict") == ExitCode.OK
    assert not (project / VM_TEST).exists()
    lock = _lock(project)
    assert lock["aliases"] == []
    assert lock["vanished"] == []


def test_renamed_screen_leaves_user_files_as_orphans(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = _design(tmp_path, "v2", screen_id="SignIn")
    assert _generate(design, project, "--accept-renames") == ExitCode.OK
    out = capsys.readouterr().out
    assert "Login → SignIn" in out
    assert "screens: Login" not in out
    assert (project / VM).read_text() == CAN_LOGIN  # kept, never deleted
    assert "Sahipsiz" in out
    assert VM in out
    assert (project / f"frontend/src/main/java/{PKG}/frontend/signin/SignInViewModel.java").exists()
    assert not (project / VM_BASE).exists()  # the generated base moved with the screen


# -- deleted element and screen --------------------------------------------------------


def test_deleted_element_removes_code_and_reports_the_override(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "login"
    out.mkdir()
    (out / "p2fx.yaml").write_text(LOGIN_YAML, encoding="utf-8")
    assert _generate(_design(tmp_path, "with", forgot=True), out) == ExitCode.OK
    (out / VM).write_text(
        CAN_LOGIN.replace(
            "    // canLogin",
            "    @Override\n    protected void onForgotPasswordSuccess("
            "com.example.login.contract.login.ForgotPasswordResponse r) {\n"
            "    }\n\n    // canLogin",
        ),
        encoding="utf-8",
    )
    assert _generate(_design(tmp_path, "without"), out) == ExitCode.OK
    printed = capsys.readouterr().out
    assert "forgotPassword" not in (out / API).read_text()
    assert not (out / API).with_name("ForgotPasswordRequest.java").exists()
    assert "Login.forgotPassword" in printed
    assert f"{VM}:13: ForgotPasswordResponse" in printed
    assert f"{VM}:13: onForgotPasswordSuccess" in printed
    report = (out / "p2fx-report.md").read_text()
    assert "`Login.forgotPassword`" in report
    assert "derleme hatası verir" in report


def test_deleted_screen_keeps_user_files_as_orphans(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "login"
    out.mkdir()
    (out / "p2fx.yaml").write_text(YAML_NO_NAV, encoding="utf-8")
    assert _generate(_design(tmp_path, "v1"), out) == ExitCode.OK
    assert (out / DASHBOARD_BASE).exists()
    assert _generate(_design(tmp_path, "v2", dashboard=False), out) == ExitCode.OK
    printed = capsys.readouterr().out
    assert not (out / DASHBOARD_BASE).exists()
    assert (out / DASHBOARD_VM).exists()  # the user's file is never deleted
    assert "Sahipsiz" in printed
    assert DASHBOARD_VM in printed
    assert "Dashboard" in printed.split("Tasarımdan çıkanlar", 1)[1].splitlines()[0]
    assert (
        "DASHBOARD"
        not in (out / f"frontend/src/main/generated/{PKG}/frontend/Screen.java").read_text()
    )


# -- atomic write and determinism ------------------------------------------------------


def test_errors_write_nothing(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = _snapshot(project)
    (project / "p2fx.yaml").write_text(LOGIN_YAML + "  Nowhere: {}\n", encoding="utf-8")
    assert _generate(_design(tmp_path, "v2", login_id="signIn"), project) == ExitCode.USER_ERROR
    capsys.readouterr()
    after = _snapshot(project)
    after.pop("p2fx.yaml")
    before.pop("p2fx.yaml")
    assert after == before


@pytest.mark.skipif(shutil.which("git") is None, reason="git yok")
def test_second_run_leaves_git_diff_empty(project: Path, tmp_path: Path) -> None:
    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            cwd=project,
            capture_output=True,
            text=True,
            check=True,
        )
        return result.stdout

    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    assert _generate(tmp_path / "v1.penpot", project) == ExitCode.OK
    assert git("status", "--porcelain") == ""


def test_diff_without_changes_and_with_patch(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    design = tmp_path / "v1.penpot"
    capsys.readouterr()
    assert main(["diff", str(design), "--out", str(project)]) == ExitCode.OK
    assert "değişiklik yok" in capsys.readouterr().out
    other = _design(tmp_path, "v3", forgot=True)
    assert main(["diff", str(other), "--out", str(project), "--patch"]) == ExitCode.OK
    printed = capsys.readouterr().out
    assert f"+++ b/{API}" in printed
    assert "+    default CompletionStage<ForgotPasswordResponse> forgotPassword(" in printed


def test_names_from_overrides_are_not_pinned(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A name given in p2fx.yaml overrides is the user's explicit choice: applied at once."""
    design = tmp_path / "v1.penpot"
    base = LOGIN_YAML + 'overrides:\n  "Login/Hoş geldiniz": { role: label, id: %s }\n'
    (project / "p2fx.yaml").write_text(base % "title", encoding="utf-8")
    assert _generate(design, project) == ExitCode.OK
    (project / "p2fx.yaml").write_text(base % "heading", encoding="utf-8")
    assert _generate(design, project, "--strict") == ExitCode.OK
    assert "bekliyor" not in capsys.readouterr().out
    assert "Login.heading" in _lock(project)["ids"].values()
