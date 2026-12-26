"""Turn design identifiers into valid, deterministic Java names (SPEC 3.1).

Turkish letters go through a fixed table, never `str.lower()`: Python lowers `İ` to two
code points and the Java side must use `Locale.ROOT`. Other accented letters lose their
accents; anything else separates words.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

TURKISH: Final = str.maketrans(
    {"ı": "i", "İ": "I", "ş": "s", "Ş": "S", "ğ": "g", "Ğ": "G", "ü": "u", "Ü": "U",
     "ö": "o", "Ö": "O", "ç": "c", "Ç": "C"}
)  # fmt: skip

JAVA_KEYWORDS: Final = frozenset(
    [
        "abstract",
        "assert",
        "boolean",
        "break",
        "byte",
        "case",
        "catch",
        "char",
        "class",
        "const",
        "continue",
        "default",
        "do",
        "double",
        "else",
        "enum",
        "extends",
        "final",
        "finally",
        "float",
        "for",
        "goto",
        "if",
        "implements",
        "import",
        "instanceof",
        "int",
        "interface",
        "long",
        "native",
        "new",
        "package",
        "private",
        "protected",
        "public",
        "return",
        "short",
        "static",
        "strictfp",
        "super",
        "switch",
        "synchronized",
        "this",
        "throw",
        "throws",
        "transient",
        "try",
        "void",
        "volatile",
        "while",
        "true",
        "false",
        "null",
        "var",
        "record",
        "yield",
        "sealed",
        "permits",
        "non-sealed",
        "_",
    ]
)

_SPLIT_RE: Final = re.compile(r"[^A-Za-z0-9]+")
_CAMEL_RE: Final = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def ascii_fold(text: str) -> str:
    """Turkish table first, then strip remaining accents; non-ASCII leftovers are dropped."""
    text = text.translate(TURKISH)
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if ord(c) < 128 and not unicodedata.combining(c))


def words(text: str) -> list[str]:
    """Split on separators and camelCase boundaries: 'loginButton 2' -> ['login', 'Button', '2']."""
    out: list[str] = []
    for chunk in _SPLIT_RE.split(ascii_fold(text)):
        if chunk:
            out.extend(p for p in _CAMEL_RE.split(chunk) if p)
    return out


def _upper_first(word: str) -> str:
    return word[:1].upper() + word[1:]


def _lower_word(word: str) -> str:
    # ASCII only after folding, so lower() is locale-safe here.
    return word.lower() if word.isupper() and len(word) > 1 else word[:1].lower() + word[1:]


def _fix_start(name: str, prefix: str) -> str:
    return prefix + name if not name or name[0].isdigit() else name


def camel_case(text: str, *, fallback: str = "item") -> str:
    """Field / method name: 'Giriş Yap' -> 'girisYap'; keywords get a trailing '_'."""
    parts = words(text)
    if not parts:
        return fallback
    name = _lower_word(parts[0]) + "".join(_upper_first(p) for p in parts[1:])
    name = _fix_start(name, "n")
    return name + "_" if name in JAVA_KEYWORDS else name


def pascal_case(text: str, *, fallback: str = "Item") -> str:
    """Class name: 'sales dashboard' -> 'SalesDashboard'."""
    parts = words(text)
    if not parts:
        return fallback
    return _fix_start("".join(_upper_first(p) for p in parts), "N")


def constant_case(text: str, *, fallback: str = "ITEM") -> str:
    """Enum constant: 'SalesDashboard' -> 'SALES_DASHBOARD'."""
    parts = words(text)
    if not parts:
        return fallback
    return _fix_start("_".join(p.upper() for p in parts), "N")


def kebab_case(text: str, *, fallback: str = "item") -> str:
    """CSS class / file stem: 'SalesDashboard' -> 'sales-dashboard'."""
    parts = words(text)
    if not parts:
        return fallback
    return _fix_start("-".join(p.lower() for p in parts), "n")


def is_java_identifier(name: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", name)) and name not in JAVA_KEYWORDS
