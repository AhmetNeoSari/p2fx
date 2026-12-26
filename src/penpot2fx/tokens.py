"""Design tokens from `files/<fileId>/tokens.json` (SPEC 2.4).

The file is DTCG-like: top-level keys are token set names (they may contain `/`),
leaves carry `$value`, `$type` and `$description`. `$themes` and `$metadata` describe
themes, the set order and the active sets. A value may reference other tokens with
`{dotted.name}`; references are resolved against the active sets, cycles are reported.
"""

from __future__ import annotations

import ast
import operator
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final

from penpot2fx.diagnostics import Diagnostics

REFERENCE_RE: Final = re.compile(r"\{([^{}]+)\}")
_WHOLE_REFERENCE_RE: Final = re.compile(r"^\s*\{([^{}]+)\}\s*$")
_RESERVED_PREFIX: Final = "$"

_BIN_OPS: Final[dict[type[ast.operator], Callable[[float, float], float]]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


@dataclass(frozen=True, slots=True)
class Token:
    set_name: str
    name: str
    type: str
    value: Any
    description: str = ""


@dataclass
class TokenLibrary:
    sets: dict[str, dict[str, Token]] = field(default_factory=dict)
    set_order: list[str] = field(default_factory=list)
    themes: list[dict[str, Any]] = field(default_factory=list)
    active_sets: list[str] = field(default_factory=list)
    active_themes: list[str] = field(default_factory=list)

    @property
    def token_count(self) -> int:
        return sum(len(tokens) for tokens in self.sets.values())

    @classmethod
    def parse(cls, raw: Any, diagnostics: Diagnostics, location: str = "") -> TokenLibrary:
        lib = cls()
        if not isinstance(raw, dict):
            diagnostics.warn(
                "tokens-not-object", "tokens.json bir nesne değil; yok sayıldı", location
            )
            return lib
        for set_name, body in raw.items():
            if set_name.startswith(_RESERVED_PREFIX):
                continue
            tokens: dict[str, Token] = {}
            _collect(set_name, body, [], tokens, diagnostics, location)
            lib.sets[set_name] = tokens
        meta = raw.get("$metadata")
        meta = meta if isinstance(meta, dict) else {}
        order = [s for s in meta.get("tokenSetOrder", []) if s in lib.sets]
        lib.set_order = order + [s for s in lib.sets if s not in order]
        if "activeSets" in meta:
            active = set(meta.get("activeSets") or [])
            unknown = sorted(active - set(lib.sets))
            for name in unknown:
                diagnostics.warn(
                    "token-set-unknown", f"Etkin token seti bulunamadı: {name}", location
                )
            lib.active_sets = [s for s in lib.set_order if s in active]
        else:
            lib.active_sets = list(lib.set_order)
        lib.active_themes = [str(t) for t in meta.get("activeThemes", [])]
        themes = raw.get("$themes")
        lib.themes = [t for t in themes if isinstance(t, dict)] if isinstance(themes, list) else []
        return lib

    def active_tokens(self) -> dict[str, Token]:
        """Tokens of the active sets; a later set in the order overrides an earlier one."""
        merged: dict[str, Token] = {}
        for set_name in self.active_sets:
            merged.update(self.sets[set_name])
        return merged

    def resolve_active(self, diagnostics: Diagnostics, location: str = "") -> dict[str, Any]:
        """Resolve every active token. Unresolvable ones are reported and left out."""
        tokens = self.active_tokens()
        resolver = _Resolver(tokens)
        resolved: dict[str, Any] = {}
        for name in sorted(tokens):
            try:
                resolved[name] = resolver.resolve(name)
            except TokenResolutionError as exc:
                diagnostics.warn(exc.code, str(exc), location)
        return resolved


class TokenResolutionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _collect(
    set_name: str,
    node: Any,
    path: list[str],
    out: dict[str, Token],
    diagnostics: Diagnostics,
    location: str,
) -> None:
    if isinstance(node, dict) and "$value" in node:
        name = ".".join(path)
        out[name] = Token(
            set_name=set_name,
            name=name,
            type=str(node.get("$type", "")),
            value=node["$value"],
            description=str(node.get("$description", "")),
        )
        return
    if not isinstance(node, dict):
        diagnostics.warn(
            "token-malformed",
            f"Token seti '{set_name}' içinde tanınmayan değer: {'.'.join(path) or '(kök)'}",
            location,
        )
        return
    for key, child in node.items():
        if key.startswith(_RESERVED_PREFIX):
            continue
        _collect(set_name, child, [*path, key], out, diagnostics, location)


class _Resolver:
    def __init__(self, tokens: Mapping[str, Token]) -> None:
        self.tokens = tokens
        self.cache: dict[str, Any] = {}

    def resolve(self, name: str, stack: tuple[str, ...] = ()) -> Any:
        if name in self.cache:
            return self.cache[name]
        if name in stack:
            cycle = " -> ".join([*stack[stack.index(name) :], name])
            raise TokenResolutionError("token-cycle", f"Token göndermesinde döngü: {cycle}")
        token = self.tokens.get(name)
        if token is None:
            raise TokenResolutionError(
                "token-missing", f"Gönderilen token etkin setlerde yok: {name}"
            )
        value = self._value(token.value, (*stack, name))
        self.cache[name] = value
        return value

    def _value(self, value: Any, stack: tuple[str, ...]) -> Any:
        if isinstance(value, dict):
            return {k: self._value(v, stack) for k, v in value.items()}
        if isinstance(value, list):
            return [self._value(v, stack) for v in value]
        if not isinstance(value, str):
            return value
        whole = _WHOLE_REFERENCE_RE.match(value)
        if whole:
            return self.resolve(whole.group(1).strip(), stack)
        if not REFERENCE_RE.search(value):
            return value
        substituted = REFERENCE_RE.sub(
            lambda m: _format_number(self.resolve(m.group(1).strip(), stack)), value
        )
        evaluated = evaluate_arithmetic(substituted)
        return substituted if evaluated is None else evaluated


def _format_number(value: Any) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def evaluate_arithmetic(expression: str) -> float | int | None:
    """Evaluate `+ - * /` over plain numbers; `None` when it is anything else."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        return None

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            if isinstance(node.value, bool):
                raise ValueError(node)
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            operand = ev(node.operand)
            return -operand if isinstance(node.op, ast.USub) else operand
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            return _BIN_OPS[type(node.op)](ev(node.left), ev(node.right))
        raise ValueError(node)

    try:
        result = ev(tree)
    except (ValueError, ZeroDivisionError):
        return None
    return int(result) if result.is_integer() else result
