"""Layer name convention (SPEC 3.1), Java names and type expressions."""

from __future__ import annotations

import pytest

from penpot2fx.identifiers import (
    ascii_fold,
    camel_case,
    constant_case,
    is_java_identifier,
    kebab_case,
    pascal_case,
)
from penpot2fx.javatypes import TypeError_, parse_type
from penpot2fx.naming import Role, format_value_type, near_miss, parse_flags, parse_name


@pytest.mark.parametrize(
    ("name", "role", "ident", "slash"),
    [
        ("button:login", Role.BUTTON, "login", False),
        ("Button:login", Role.BUTTON, "login", False),
        ("  input:userName ", Role.INPUT, "userName", False),
        ("button/login", Role.BUTTON, "login", True),
        ("button / login", Role.BUTTON, "login", True),
        ("screen:Login", Role.SCREEN, "Login", False),
        ("status:pump", Role.STATUS, "pump", False),
        ("switch:valve", Role.SWITCH, "valve", False),
        ("label:sifre-2", Role.LABEL, "sifre-2", False),
        ("label:şifre", Role.LABEL, "şifre", False),
    ],
)
def test_parse_name_accepts_the_convention(name: str, role: Role, ident: str, slash: bool) -> None:
    parsed = parse_name(name)
    assert parsed is not None
    assert (parsed.role, parsed.ident, parsed.slash_form) == (role, ident, slash)


@pytest.mark.parametrize(
    "name",
    [
        "Rectangle 12",
        "Colophon: Font: Poppins",  # Penpot names text after its content
        "button: login",  # space after ':' does not parse; lint suggests the fix
        "buton:login",  # unknown role
        "button:2fast",  # id cannot start with a digit
        "Button/login",  # slash form is lower case only (Penpot component paths)
        "button:login extra",
        "button:login {broken",
        "",
    ],
)
def test_parse_name_rejects_other_names(name: str) -> None:
    assert parse_name(name) is None


def test_flags() -> None:
    parsed = parse_name("label:pressure {format=%.1f bar, live}")
    assert parsed is not None
    assert parsed.flags == {"format": "%.1f bar", "live": "true"}
    assert parse_flags("group = 'size' , x=\"a b\"") == {"group": "size", "x": "a b"}
    assert parse_name("status:pump {clickable}") is not None


@pytest.mark.parametrize(
    ("name", "suggestion"),
    [
        ("button: login", "button:login"),
        ("button : save order", "button:saveOrder"),
        ("buton:login", "button:login"),
        ("Inputs / search", "input:search"),
    ],
)
def test_near_miss(name: str, suggestion: str) -> None:
    miss = near_miss(name)
    assert miss is not None
    assert miss.suggestion == suggestion


@pytest.mark.parametrize("name", ["button:login", "Rectangle 12", "Colophon: Font: Poppins x"])
def test_no_near_miss(name: str) -> None:
    assert near_miss(name) is None


def test_turkish_letters_use_a_fixed_table() -> None:
    assert ascii_fold("İıŞşĞğÜüÖöÇç") == "IiSsGgUuOoCc"
    # str.lower() would turn 'İ' into two code points; the table keeps one letter
    assert camel_case("İptal Et") == "iptalEt"
    assert pascal_case("giriş ekranı") == "GirisEkrani"
    assert constant_case("ÇalışıyorDurum") == "CALISIYOR_DURUM"
    assert kebab_case("Satış Paneli") == "satis-paneli"


@pytest.mark.parametrize(
    ("text", "camel", "pascal"),
    [
        ("login", "login", "Login"),
        ("userName", "userName", "UserName"),
        ("user-name", "userName", "UserName"),
        ("user_name", "userName", "UserName"),
        ("SalesDashboard", "salesDashboard", "SalesDashboard"),
        ("URL", "url", "URL"),
        ("class", "class_", "Class"),
        ("2fa code", "n2faCode", "N2faCode"),
        ("", "item", "Item"),
    ],
)
def test_java_names(text: str, camel: str, pascal: str) -> None:
    assert camel_case(text) == camel
    assert pascal_case(text) == pascal
    assert is_java_identifier(camel)


def test_java_keywords_are_not_identifiers() -> None:
    assert not is_java_identifier("var")
    assert not is_java_identifier("_")
    assert camel_case("record") == "record_"
    assert camel_case("yield") == "yield_"


@pytest.mark.parametrize(
    ("expr", "rendered", "imports"),
    [
        ("String", "String", set()),
        ("long", "long", set()),
        ("BigDecimal", "BigDecimal", {"java.math.BigDecimal"}),
        ("List<Order>", "List<Order>", {"java.util.List"}),
        ("List<long>", "List<Long>", {"java.util.List"}),
        (
            "Map<String, List<Order>>",
            "Map<String, List<Order>>",
            {"java.util.List", "java.util.Map"},
        ),
    ],
)
def test_type_expressions(expr: str, rendered: str, imports: set[str]) -> None:
    jtype = parse_type(expr, {"Order"})
    assert jtype.render() == rendered
    assert jtype.imports() == imports


def test_enum_type_only_for_state() -> None:
    jtype = parse_type("enum[On, off, Fault]", allow_enum=True)
    assert jtype.enum_values == ("ON", "OFF", "FAULT")
    with pytest.raises(TypeError_, match="state"):
        parse_type("enum[ON]")
    with pytest.raises(TypeError_, match="tekrar"):
        parse_type("enum[on, ON]", allow_enum=True)


@pytest.mark.parametrize(
    ("expr", "message"),
    [
        ("Order", "bilinmeyen tip 'Order'"),
        ("Set<String>", "bilinmeyen genel tip"),
        ("List<String, String>", "1 tip parametresi"),
        ("List<String", "anlaşılamadı"),
        ("a b", "anlaşılamadı"),
    ],
)
def test_bad_type_expressions(expr: str, message: str) -> None:
    with pytest.raises(TypeError_, match=message):
        parse_type(expr)


@pytest.mark.parametrize(
    ("pattern", "value_type", "problem"),
    [
        ("%.1f bar", "double", None),
        ("%05.1f°", "double", None),
        ("%,.2f", "double", None),
        ("%d / 8", "int", None),
        ("100%% %d", "int", None),
        ("%b", "boolean", None),
        ("%s", "String", None),
        ("%d OK / %d FAULTS", None, "tek bir değer"),
        ("bar", None, "değerin yeri yok"),
        ("%tY", None, "desteklenmiyor"),
    ],
)
def test_label_format_value_type(pattern: str, value_type: str | None, problem: str | None) -> None:
    found, message = format_value_type(pattern)
    assert found == value_type
    assert (message is None) if problem is None else (message is not None and problem in message)
