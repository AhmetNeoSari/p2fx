"""`p2fx lint` and `p2fx rules` (SPEC 7, Ek A)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from penpot2fx import lint
from penpot2fx.analyzer import Analysis, analyze
from penpot2fx.cli import main
from penpot2fx.config import parse_config
from penpot2fx.diagnostics import Diagnostic
from penpot2fx.naming import Role
from penpot2fx.reader import read_package
from penpot2fx.rules import render_rules
from penpot_factory import LOGIN_YAML, WHITE, DesignBuilder, build_login, text_content


def _messy() -> DesignBuilder:
    b = DesignBuilder()
    f = b.file("Messy")
    page = b.page(f, "Main")
    screen = b.add(page, "frame", "screen:Home", x=0, y=0, w=400, h=400, fills=WHITE)
    box = b.add(page, "frame", "Card", screen, x=0, y=0, w=200, h=200)
    b.add(page, "rect", "Rectangle 3", box, x=10, y=10, w=100, h=40)
    b.add(page, "text", "Kaydet", box, x=20, y=20, w=60, h=20, content=text_content("Kaydet"))
    b.add(page, "frame", "button: save", screen, x=0, y=250, w=100, h=30)
    b.add(page, "frame", "input/email", screen, x=0, y=300, w=100, h=30)
    b.add(page, "rect", "Rectangle 7", screen, x=0, y=350, w=50, h=20,
          interactions=[{"eventType": "click", "actionType": "prev-screen"}])  # fmt: skip
    b.add(page, "text", "Colophon: Font: Poppins", screen, x=200, y=0, w=100, h=20,
          content=text_content("Colophon: Font: Poppins"))  # fmt: skip
    return b


def _lint(
    builder: DesignBuilder, tmp_path: Path, yaml_text: str = ""
) -> tuple[Analysis, list[Diagnostic]]:
    package = read_package(builder.write_v1(tmp_path / "d.penpot"))
    analysis = analyze(package, parse_config(yaml_text))
    return analysis, lint.collect(analysis, package.diagnostics)


def test_lint_finds_design_problems(tmp_path: Path) -> None:
    _, items = _lint(_messy(), tmp_path)
    by_code = {d.code: d for d in items}
    assert by_code["name-near-miss"].hint == "adı 'button:save' yapın"
    assert by_code["slash-name"].hint == "'input:email' yazın"
    assert "Rectangle 7" in by_code["default-name"].message
    assert "Rectangle 7" in by_code["interaction-without-role"].message
    assert "'Rectangle 3' ile 'Kaydet'" in by_code["separate-rect-text"].message
    assert "'Card'" in by_code["no-layout"].message
    assert by_code["no-layout"].location == "Main / screen:Home"
    # text named after its content is normal (SPEC 3.1)
    assert not any("Colophon" in d.message for d in items)
    # errors first, then warnings, then information
    order = [d.severity.value for d in items]
    assert order == sorted(order, key=["hata", "uyarı", "bilgi"].index)


def test_lint_exit_codes(tmp_path: Path) -> None:
    _, items = _lint(_messy(), tmp_path)
    assert lint.exit_code(items, strict=False) == 0
    assert lint.exit_code(items, strict=True) == 2
    _, clean = _lint(build_login(), tmp_path, LOGIN_YAML)
    assert [d.render() for d in clean if d.severity.value != "bilgi"] == []
    assert lint.exit_code(clean, strict=True) == 0
    _, broken = _lint(build_login(), tmp_path, "screens:\n  Nope: {}\n")
    assert lint.exit_code(broken, strict=False) == 1


def test_prompt_format_is_for_the_penpot_model(tmp_path: Path) -> None:
    analysis, items = _lint(_messy(), tmp_path, "screens:\n  Nope: {}\n")
    prompt = lint.render_prompt(analysis, items)
    assert prompt.startswith("Penpot'ta açık olan 'Messy' dosyasında")
    assert "Yapılacak: adı 'button:save' yapın" in prompt
    assert "Şekil kimliği: 00000000-0000-4000-8000-" in prompt
    assert "Nope" not in prompt  # p2fx.yaml problems are for the user, not for Penpot
    assert "1. " in prompt
    assert "düzeltilecek bir sorun bulunmadı" in lint.render_prompt(analysis, [])


def test_rules_text_covers_ek_a_and_adr_005() -> None:
    text = render_rules()
    assert text.startswith("Bu tasarım otomatik olarak JavaFX uygulamasına dönüştürülecek.")
    for role in Role:
        assert role.value in text, role
    assert '"status:pump {clickable}"' in text
    assert "State=On" in text
    assert "label:errorMessage" in text
    assert "Rectangle 12" in text
    # lessons of the maritime HMI sample: no screen copies or state boards, combo options
    assert "ekran kopyası" in text
    assert '"combo:mode {options=Otomatik|Manuel}"' in text
    assert "Checked=true" in text


def test_cli_lint_and_rules(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    design = build_login().write_v1(tmp_path / "login.penpot")
    config = tmp_path / "p2fx.yaml"
    config.write_text(LOGIN_YAML, encoding="utf-8")
    assert main(["lint", str(design), "--config", str(config), "--strict"]) == 0
    out = capsys.readouterr().out
    assert "Ekranlar: Login, Dashboard" in out
    assert main(["lint", str(design), "--format", "prompt"]) == 0
    assert "Penpot" in capsys.readouterr().out
    assert main(["rules"]) == 0
    assert capsys.readouterr().out == render_rules()
    assert main(["inspect", str(design), "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "Ekranlar (Login example): 2" in out
    assert "Login (ekran, başlangıç)" in out
    assert "Alanlar: username, password" in out
    assert "Eylemler: login (backend)" in out


def test_cli_config_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    design = build_login().write_v1(tmp_path / "login.penpot")
    assert main(["lint", str(design), "--config", str(tmp_path / "none.yaml")]) == 1
    assert "ayar dosyası bulunamadı" in capsys.readouterr().err
    bad = tmp_path / "bad.yaml"
    bad.write_text("project:\n  packge: x\n", encoding="utf-8")
    assert main(["lint", str(design), "--config", str(bad)]) == 1
    assert "bad.yaml:2" in capsys.readouterr().err
    bad.write_text("screens:\n  Nope: {}\n", encoding="utf-8")
    assert main(["lint", str(design), "--config", str(bad)]) == 1
    assert "bad.yaml:2" in capsys.readouterr().out


@pytest.mark.slow
@pytest.mark.parametrize(
    "name",
    [
        "Variant examples v1.penpot",
        "Prototype examples v1.2.penpot",
        "sales-dashboard-example-template.penpot",
    ],
)
def test_lint_samples_without_crashing(
    name: str, public_sample: Callable[[str], Path], capsys: pytest.CaptureFixture[str]
) -> None:
    # The public samples use no role names: one error (no screens), no internal error.
    assert main(["lint", str(public_sample(name))]) == 1
    out = capsys.readouterr().out
    assert "Tasarımda ekran bulunamadı" in out
    assert main(["lint", str(public_sample(name)), "--format", "prompt"]) == 1


@pytest.mark.slow
def test_prototype_sample_with_overrides(
    public_sample: Callable[[str], Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "p2fx.yaml"
    config.write_text(
        "overrides:\n"
        '  "Example: Navigation/Home": { role: screen, id: Home }\n'
        '  "Example: Navigation/All": { role: screen, id: All }\n'
        '  "Example: Navigation/Trending": { role: screen, id: Trending }\n',
        encoding="utf-8",
    )
    package = read_package(public_sample("Prototype examples v1.2.penpot"))
    analysis = analyze(package, parse_config(config.read_text(encoding="utf-8"), config))
    assert sorted(s.name for s in analysis.design.screens) == ["All", "Home", "Trending"]
    assert not analysis.diagnostics.has_errors
    assert (
        main(
            [
                "inspect",
                str(public_sample("Prototype examples v1.2.penpot")),
                "--config",
                str(config),
            ]
        )
        == 0
    )
    assert "Ekranlar (Prototype examples v1.2): 3" in capsys.readouterr().out
