"""Java type expressions used in p2fx.yaml: `String`, `List<Order>`, `enum[ON, OFF]`."""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Final

from penpot2fx.identifiers import constant_case

PRIMITIVES: Final[dict[str, str]] = {
    "int": "Integer",
    "long": "Long",
    "double": "Double",
    "float": "Float",
    "boolean": "Boolean",
}
BUILTINS: Final[dict[str, str | None]] = {
    "String": None,
    "Integer": None,
    "Long": None,
    "Double": None,
    "Float": None,
    "Boolean": None,
    "BigDecimal": "java.math.BigDecimal",
    "LocalDate": "java.time.LocalDate",
    "LocalDateTime": "java.time.LocalDateTime",
    "LocalTime": "java.time.LocalTime",
    "Instant": "java.time.Instant",
    "URI": "java.net.URI",
}
CONTAINERS: Final[dict[str, tuple[int, str]]] = {
    "List": (1, "java.util.List"),
    "Map": (2, "java.util.Map"),
}
_ENUM_RE: Final = re.compile(r"^enum\s*\[(?P<values>[^\]]*)\]$")
_NAME_RE: Final = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class TypeError_(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class JavaType:
    name: str
    args: tuple[JavaType, ...] = ()
    enum_values: tuple[str, ...] = ()
    user: bool = False

    @property
    def is_enum(self) -> bool:
        return bool(self.enum_values)

    @property
    def is_primitive(self) -> bool:
        return self.name in PRIMITIVES

    @property
    def boxed(self) -> str:
        return PRIMITIVES.get(self.name, self.render())

    def render(self) -> str:
        if not self.args:
            return self.name
        return f"{self.name}<{', '.join(a.boxed for a in self.args)}>"

    def imports(self) -> set[str]:
        out: set[str] = set()
        if BUILTINS.get(self.name):
            out.add(str(BUILTINS[self.name]))
        if self.name in CONTAINERS:
            out.add(CONTAINERS[self.name][1])
        for arg in self.args:
            out |= arg.imports()
        return out


def _split_args(text: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for char in text:
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += char
    parts.append(current)
    return [p.strip() for p in parts]


def parse_type(
    expr: str, user_types: Collection[str] = (), *, allow_enum: bool = False
) -> JavaType:
    """Parse a type expression; raises `TypeError_` with a Turkish message."""
    text = expr.strip()
    enum = _ENUM_RE.match(text)
    if enum:
        if not allow_enum:
            raise TypeError_("enum[...] yalnızca 'state' altında kullanılabilir")
        raw = [v.strip() for v in enum["values"].split(",") if v.strip()]
        if not raw:
            raise TypeError_("enum[...] en az bir değer içermeli")
        values = tuple(constant_case(v) for v in raw)
        if len(set(values)) != len(values):
            raise TypeError_(f"enum değerleri tekrar ediyor: {expr}")
        return JavaType("enum", enum_values=values)
    if "<" in text:
        if not text.endswith(">"):
            raise TypeError_(f"tip ifadesi anlaşılamadı: {expr!r}")
        head, inner = text[: text.index("<")].strip(), text[text.index("<") + 1 : -1]
        if head not in CONTAINERS:
            raise TypeError_(f"bilinmeyen genel tip '{head}'; desteklenenler: List, Map")
        arity = CONTAINERS[head][0]
        args = tuple(parse_type(a, user_types) for a in _split_args(inner))
        if len(args) != arity:
            raise TypeError_(f"{head} {arity} tip parametresi alır: {expr!r}")
        if any(a.is_primitive for a in args):
            args = tuple(JavaType(a.boxed) if a.is_primitive else a for a in args)
        return JavaType(head, args)
    if not _NAME_RE.match(text):
        raise TypeError_(f"tip ifadesi anlaşılamadı: {expr!r}")
    if text in PRIMITIVES or text in BUILTINS:
        return JavaType(text)
    if text in user_types:
        return JavaType(text, user=True)
    known = ", ".join(sorted({*PRIMITIVES, *BUILTINS, *CONTAINERS}))
    raise TypeError_(
        f"bilinmeyen tip '{text}'. 'types' altında tanımlayın ya da şunlardan birini kullanın: "
        f"{known}"
    )
