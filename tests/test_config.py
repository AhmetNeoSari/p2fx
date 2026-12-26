"""p2fx.yaml schema and line-numbered errors (SPEC 3.3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from penpot2fx.config import ConfigError, load_config, parse_config
from penpot2fx.naming import Role
from penpot2fx.versions import JAVAFX_DEFAULT

SPEC_EXAMPLE = """\
project:
  groupId: com.example
  artifactId: myapp
  package: com.example.myapp
  javafxVersion: "17.0.21"
  startScreen: Login

fonts:
  Inter: fonts/

types:
  Order: { id: long, customer: String, total: BigDecimal }

screens:
  Login:
    actions:
      login:
        kind: backend
        request: [username, password]
        response: { displayName: String }
        onSuccess: Dashboard
  Dashboard:
    load:
      response: { orders: "List<Order>" }
    collections:
      ordersTable: { item: Order, source: orders }
  ControlPanel:
    state:
      pumpState: { type: "enum[ON, OFF, FAULT]", update: event }
      pressure:  { type: double, update: stream, maxRate: 20 }
    actions:
      setPump: { kind: command, request: [target] }

overrides:
  "Dashboard/Rectangle 12": { role: button, id: refresh }
  "id:54ca7e5f-0000": { role: screen, id: SalesDashboard }
"""


def test_spec_example_parses() -> None:
    cfg = parse_config(SPEC_EXAMPLE).config
    assert cfg.project.startScreen == "Login"
    assert cfg.types["Order"]["total"] == "BigDecimal"
    login = cfg.screens["Login"].actions["login"]
    assert (login.kind, login.request, login.onSuccess) == (
        "backend",
        ["username", "password"],
        "Dashboard",
    )
    assert cfg.screens["Dashboard"].collections["ordersTable"].item == "Order"
    state = cfg.screens["ControlPanel"].state
    assert (state["pressure"].update, state["pressure"].maxRate) == ("stream", 20)
    assert state["pumpState"].maxRate == 30  # ADR-005 default: 30 Hz
    assert cfg.overrides["Dashboard/Rectangle 12"].role is Role.BUTTON


def test_defaults_without_file(tmp_path: Path) -> None:
    for file in (load_config(None), load_config(tmp_path / "missing.yaml"), parse_config("")):
        assert file.config.project.package == "com.example.myapp"
        assert file.config.project.javafxVersion == JAVAFX_DEFAULT


def test_line_numbers_of_keys() -> None:
    file = parse_config(SPEC_EXAMPLE)
    assert file.line_of("screens", "Login", "actions", "login", "onSuccess") == 21
    assert file.where("overrides", "Dashboard/Rectangle 12") == "p2fx.yaml:35"
    # unknown deeper path falls back to the deepest known key
    assert file.line_of("screens", "Login", "actions", "nope") == 16


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("project:\n  packge: a.b\n", r"p2fx.yaml:2: project.packge: bilinmeyen anahtar 'packge'"),
        (
            "screens:\n  A:\n    actions:\n      x: { kind: remote }\n",
            r"p2fx.yaml:4: .*geçersiz değer 'remote'",
        ),
        ("overrides:\n  a: { role: buton, id: x }\n", r"p2fx.yaml:2: .*bilinmeyen rol 'buton'"),
        ("overrides:\n  a: { role: button }\n", r"zorunlu alan eksik: 'id'"),
        (
            "project:\n  package: com.Example.1app\n",
            r"p2fx.yaml:2: .*geçerli bir Java paket adı değil",
        ),
        ("project:\n  artifactId: 'my app'\n", r"geçerli bir Maven artifactId değil"),
        ("screens:\n  A:\n    state:\n      p: { type: double, maxRate: 0 }\n", r"p2fx.yaml:4"),
        ("screens:\n  A: {}\n  A: {}\n", r"p2fx.yaml:3: 'A' anahtarı iki kez yazılmış"),
        ("project: [1, 2\n", r"YAML okunamadı"),
        ("- a\n- b\n", r"en üst düzey bir eşleme"),
    ],
)
def test_errors_carry_line_numbers(text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse_config(text)


def test_error_names_the_real_file(tmp_path: Path) -> None:
    path = tmp_path / "my.yaml"
    path.write_text("project:\n  nope: 1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"my\.yaml:2"):
        load_config(path)
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(ConfigError, match="UTF-8"):
        load_config(path)


def test_yaml_tags_and_anchors_are_plain_data() -> None:
    # safe loader: no Python objects, anchors resolve to plain values
    with pytest.raises(ConfigError, match=r"p2fx.yaml:1: desteklenmeyen YAML etiketi"):
        parse_config("project: !!python/object:os.system {}\n")
    with pytest.raises(ConfigError, match="etiket"):
        parse_config("fonts:\n  A: !custom x\n")
    cfg = parse_config("fonts:\n  A: &d fonts/\n  B: *d\n").config
    assert cfg.fonts == {"A": "fonts/", "B": "fonts/"}
