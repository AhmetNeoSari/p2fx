"""Layer naming convention `role:id {key=value, ...}` (SPEC 3.1, ADR-005).

Only names that match the whole pattern with a known role count. Penpot names text
layers after their content, so `Colophon: Font: Poppins` is normal text, not a role.

Accepted spellings:
- `button:login`, `Button:login` (role is case-insensitive in the colon form),
- `button/login` and `button / login`: Penpot may rewrite `/`; in this form the role
  must be lower case, so component paths such as `Button / Primary` stay plain names.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final


class Role(StrEnum):
    SCREEN = "screen"
    DIALOG = "dialog"
    BUTTON = "button"
    LINK = "link"
    INPUT = "input"
    TEXTAREA = "textarea"
    PASSWORD = "password"
    CHECKBOX = "checkbox"
    TOGGLE = "toggle"
    RADIO = "radio"
    COMBO = "combo"
    LIST = "list"
    TABLE = "table"
    DATE = "date"
    SLIDER = "slider"
    PROGRESS = "progress"
    LABEL = "label"
    IMAGE = "image"
    FORM = "form"
    INCLUDE = "include"
    STATUS = "status"  # ADR-005
    SWITCH = "switch"  # ADR-005


SCREEN_ROLES: Final = frozenset({Role.SCREEN, Role.DIALOG})
CLICKABLE_ROLES: Final = frozenset({Role.BUTTON, Role.LINK})
TEXT_INPUT_ROLES: Final = frozenset({Role.INPUT, Role.TEXTAREA, Role.PASSWORD})
CONTAINER_ROLES: Final = frozenset({Role.SCREEN, Role.DIALOG, Role.FORM, Role.INCLUDE})

# Flags each role understands; anything else is reported by lint.
ROLE_FLAGS: Final[dict[Role, frozenset[str]]] = {
    Role.RADIO: frozenset({"group"}),
    Role.LABEL: frozenset({"format"}),
    Role.STATUS: frozenset({"clickable"}),
    Role.INCLUDE: frozenset({"name"}),
}

RESERVED_IDS: Final[dict[str, Role]] = {"errorMessage": Role.LABEL}

# java.util.Formatter conversion -> the value type a label's {format=...} binds to
_FORMAT_SPEC: Final = re.compile(r"%(?:\d+\$)?[-#+ 0,(<]*\d*(?:\.\d+)?([tT]?[a-zA-Z%])")
FORMAT_VALUE_TYPES: Final = {
    **dict.fromkeys("feEgGaA", "double"),
    **dict.fromkeys("doxX", "int"),
    **dict.fromkeys("bB", "boolean"),
    **dict.fromkeys("sS", "String"),
}
# configured state types each conversion accepts
FORMAT_COMPATIBLE: Final = {
    "double": frozenset({"double", "float"}),
    "int": frozenset({"int", "long"}),
    "boolean": frozenset({"boolean"}),
}


def format_value_type(pattern: str) -> tuple[str | None, str | None]:
    """The value type a label format binds to, or a Turkish problem: (type, problem)."""
    conversions = [c for c in _FORMAT_SPEC.findall(pattern) if c not in ("%", "n")]
    if not conversions:
        return None, "biçimde değerin yeri yok (%s, %d ya da %.1f gibi)"
    if len(conversions) > 1:
        return None, "biçimde tek bir değer olmalı; etiket yalnızca bir değer gösterir"
    value_type = FORMAT_VALUE_TYPES.get(conversions[0])
    if value_type is None:
        return None, f"'%{conversions[0]}' biçimi desteklenmiyor (%s, %d, %f, %b kullanın)"
    return value_type, None


_ROLE_VALUES: Final = {r.value for r in Role}
_ID: Final = r"[^\W\d][\w-]*"
_FLAGS: Final = r"(?:\s*\{(?P<flags>[^{}]*)\})?"
_COLON_RE: Final = re.compile(rf"^\s*(?P<role>[A-Za-z]+):(?P<id>{_ID}){_FLAGS}\s*$")
_SLASH_RE: Final = re.compile(rf"^\s*(?P<role>[a-z]+)\s*/\s*(?P<id>{_ID}){_FLAGS}\s*$")
_LOOSE_RE: Final = re.compile(r"^\s*(?P<role>[A-Za-zÇĞİÖŞÜçğıöşü]+)\s*[:/]\s*(?P<rest>.+?)\s*$")
_FLAG_RE: Final = re.compile(r"^\s*(?P<key>[A-Za-z][\w-]*)\s*(?:=\s*(?P<value>.*?))?\s*$")


@dataclass(frozen=True, slots=True)
class ParsedName:
    role: Role
    ident: str
    flags: dict[str, str] = field(default_factory=dict)
    slash_form: bool = False


class FlagError(ValueError):
    pass


def parse_flags(text: str) -> dict[str, str]:
    flags: dict[str, str] = {}
    if not text.strip():
        return flags
    for part in text.split(","):
        match = _FLAG_RE.match(part)
        if not match:
            raise FlagError(f"bayrak anlaşılamadı: {part.strip()!r}")
        value = match["value"]
        if value is None:
            value = "true"
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        flags[match["key"]] = value
    return flags


def parse_name(name: str) -> ParsedName | None:
    """Return the role, id and flags of a layer name, or None if it is a plain name."""
    slash = False
    match = _COLON_RE.match(name)
    if match is None:
        match = _SLASH_RE.match(name)
        slash = match is not None
    if match is None:
        return None
    role = match["role"].lower()
    if role not in _ROLE_VALUES:
        return None
    try:
        flags = parse_flags(match["flags"] or "")
    except FlagError:
        return None
    return ParsedName(Role(role), match["id"], flags, slash)


@dataclass(frozen=True, slots=True)
class NearMiss:
    message: str
    suggestion: str


def near_miss(name: str) -> NearMiss | None:
    """A name that looks like `role:id` but does not parse; used by lint."""
    if parse_name(name) is not None:
        return None
    match = _LOOSE_RE.match(name)
    if match is None:
        return None
    role, rest = match["role"], match["rest"]
    lowered = role.lower()
    if lowered in _ROLE_VALUES:
        ident = re.sub(r"\s+(\w)", lambda m: m[1].upper(), rest.strip())
        if re.fullmatch(_ID, ident):
            return NearMiss(
                f"'{name}' rol adına benziyor ama kalıba uymuyor (boşluk ya da işaret)",
                f"{lowered}:{ident}",
            )
        return None
    close = difflib.get_close_matches(lowered, sorted(_ROLE_VALUES), n=1, cutoff=0.75)
    if close and re.fullmatch(_ID, rest.strip()):
        return NearMiss(f"'{role}' tanınan bir rol değil", f"{close[0]}:{rest.strip()}")
    return None
