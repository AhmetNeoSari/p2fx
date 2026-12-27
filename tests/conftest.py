"""Shared fixtures. Public samples are not in git; tests that need them skip when absent."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_SAMPLES = REPO_ROOT / "samples" / "public"

# SHA-256 prefixes from SPEC 10.1; Yeni_Dosya (a maritime HMI, Penpot 2.20) came later from
# the user, made with Penpot's MCP server (vault: Bulgular/Penpot dosya formatı).
SAMPLE_SHA_PREFIXES: dict[str, str] = {
    "sales-dashboard-example-template.penpot": "437f3564",
    "Prototype examples v1.2.penpot": "0388c201",
    "Variant examples v1.penpot": "2844c5c9",
    "Yeni_Dosya.penpot": "a46566a8",
}


@pytest.fixture(scope="session")
def public_sample() -> Callable[[str], Path]:
    """Return a function that resolves a public sample by name or skips the test."""

    def resolve(name: str) -> Path:
        path = PUBLIC_SAMPLES / name
        if not path.is_file():
            pytest.skip(f"örnek dosya yok: {path}")
        return path

    return resolve
