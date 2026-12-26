"""Diagnostics collected while reading and converting (SPEC G9: nothing is skipped silently)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum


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

    def render(self) -> str:
        where = f" [{self.location}]" if self.location else ""
        return f"{self.severity.value}: {self.message}{where} ({self.code})"


@dataclass
class Diagnostics:
    items: list[Diagnostic] = field(default_factory=list)

    def add(self, severity: Severity, code: str, message: str, location: str = "") -> None:
        self.items.append(Diagnostic(severity, code, message, location))

    def warn(self, code: str, message: str, location: str = "") -> None:
        self.add(Severity.WARNING, code, message, location)

    def info(self, code: str, message: str, location: str = "") -> None:
        self.add(Severity.INFO, code, message, location)

    def error(self, code: str, message: str, location: str = "") -> None:
        self.add(Severity.ERROR, code, message, location)

    def __iter__(self) -> Iterator[Diagnostic]:
        return iter(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def of(self, severity: Severity) -> list[Diagnostic]:
        return [d for d in self.items if d.severity is severity]

    def codes(self) -> Counter[str]:
        return Counter(d.code for d in self.items)
