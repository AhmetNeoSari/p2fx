"""Token sets, themes, references and cycles (SPEC 2.4)."""

from __future__ import annotations

from typing import Any

from penpot2fx.diagnostics import Diagnostics
from penpot2fx.tokens import TokenLibrary, evaluate_arithmetic


def _lib(raw: dict[str, Any]) -> tuple[TokenLibrary, Diagnostics]:
    d = Diagnostics()
    return TokenLibrary.parse(raw, d), d


def _t(value: Any, kind: str = "color") -> dict[str, Any]:
    return {"$value": value, "$type": kind, "$description": ""}


def test_sets_order_and_override() -> None:
    lib, _ = _lib(
        {
            "Light": {"color": {"bg": _t("#fff")}},
            "Base": {"color": {"bg": _t("#000"), "fg": _t("#111")}},
            "$metadata": {"tokenSetOrder": ["Base", "Light"], "activeSets": ["Light", "Base"]},
        }
    )
    assert lib.set_order == ["Base", "Light"]
    assert lib.active_sets == ["Base", "Light"]
    active = lib.active_tokens()
    assert active["color.bg"].value == "#fff"
    assert active["color.fg"].set_name == "Base"
    assert lib.token_count == 3


def test_references_math_and_composites() -> None:
    lib, _ = _lib(
        {
            "S": {
                "linear": {"300": _t("12", "sizing")},
                "size": {
                    "md": _t("{linear.300}", "sizing"),
                    "lg": _t("{linear.300} * 2", "sizing"),
                    "css": _t("{linear.300}px", "sizing"),
                },
                "typo": {
                    "body": _t(
                        {"fontSizes": "{linear.300}", "fontFamilies": ["Inter"]}, "typography"
                    )
                },
            }
        }
    )
    d = Diagnostics()
    resolved = lib.resolve_active(d)
    assert not d.items
    assert resolved["size.md"] == "12"
    assert resolved["size.lg"] == 24
    assert resolved["size.css"] == "12px"
    assert resolved["typo.body"] == {"fontSizes": "12", "fontFamilies": ["Inter"]}


def test_cycle_and_missing_reference_are_reported() -> None:
    lib, _ = _lib({"S": {"a": _t("{b}"), "b": _t("{a}"), "c": _t("{nowhere}"), "ok": _t("#abc")}})
    d = Diagnostics()
    resolved = lib.resolve_active(d)
    assert resolved == {"ok": "#abc"}
    codes = d.codes()
    assert codes["token-cycle"] == 2
    assert codes["token-missing"] == 1
    assert any("a -> b -> a" in item.message or "b -> a -> b" in item.message for item in d)


def test_inactive_sets_are_not_used_for_resolution() -> None:
    lib, _ = _lib(
        {
            "A": {"x": _t("{y}")},
            "B": {"y": _t("#fff")},
            "$metadata": {"tokenSetOrder": ["A", "B"], "activeSets": ["A"]},
        }
    )
    d = Diagnostics()
    assert lib.resolve_active(d) == {}
    assert d.codes()["token-missing"] == 1


def test_unknown_active_set_warns() -> None:
    _, d = _lib({"A": {}, "$metadata": {"activeSets": ["A", "Ghost"]}})
    assert d.codes()["token-set-unknown"] == 1


def test_arithmetic_is_safe() -> None:
    assert evaluate_arithmetic("2 * (3 + 1)") == 8
    assert evaluate_arithmetic("1 / 0") is None
    assert evaluate_arithmetic("__import__('os')") is None
    assert evaluate_arithmetic("12px") is None
