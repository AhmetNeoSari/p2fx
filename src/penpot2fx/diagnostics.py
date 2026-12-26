"""Diagnostics collected while reading and converting (SPEC G9: nothing is skipped silently)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Severity(StrEnum):
    ERROR = "hata"
    WARNING = "uyarı"
    INFO = "bilgi"


@dataclass(frozen=True, slots=True)
class Diagnostic:
    severity: Severity
    code: str
    message: str
    location: str = ""
    hint: str = ""  # what to do about it
    shape_id: str = ""
    penpot: bool = False  # fixable in the Penpot design (goes into `lint --format prompt`)

    def render(self) -> str:
        where = f" [{self.location}]" if self.location else ""
        hint = f" → {self.hint}" if self.hint else ""
        return f"{self.severity.value}: {self.message}{where}{hint} ({self.code})"


@dataclass
class Diagnostics:
    items: list[Diagnostic] = field(default_factory=list)

    def add(
        self,
        severity: Severity,
        code: str,
        message: str,
        location: str = "",
        *,
        hint: str = "",
        shape_id: str = "",
        penpot: bool = False,
    ) -> None:
        self.items.append(Diagnostic(severity, code, message, location, hint, shape_id, penpot))

    def warn(self, code: str, message: str, location: str = "", **extra: Any) -> None:
        self.add(Severity.WARNING, code, message, location, **extra)

    def info(self, code: str, message: str, location: str = "", **extra: Any) -> None:
        self.add(Severity.INFO, code, message, location, **extra)

    def error(self, code: str, message: str, location: str = "", **extra: Any) -> None:
        self.add(Severity.ERROR, code, message, location, **extra)

    def extend(self, other: Diagnostics) -> None:
        self.items.extend(other.items)

    @property
    def has_errors(self) -> bool:
        return any(d.severity is Severity.ERROR for d in self.items)

    def __iter__(self) -> Iterator[Diagnostic]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def of(self, severity: Severity) -> list[Diagnostic]:
        return [d for d in self.items if d.severity is severity]

    def codes(self) -> Counter[str]:
        return Counter(d.code for d in self.items)
