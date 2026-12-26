"""Stage 0 sanity checks: interpreter, pinned versions, public samples."""

from __future__ import annotations

import hashlib
import re
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from conftest import REPO_ROOT, SAMPLE_SHA_PREFIXES
from penpot2fx import versions


def test_python_is_312() -> None:
    assert sys.version_info[:2] == (3, 12)


def test_running_inside_project_venv() -> None:
    assert sys.prefix != sys.base_prefix, "testler .venv içinde çalışmalı"


def test_javafx_version_is_pinned_patch() -> None:
    assert versions.JAVA_RELEASE == 11
    assert re.fullmatch(r"17\.0\.\d+", versions.JAVAFX_DEFAULT)
    assert versions.JAVAFX_11_FALLBACK == "11.0.2"


@pytest.mark.parametrize("name", ["requirements.txt", "requirements-dev.txt"])
def test_requirements_are_exact_pins(name: str) -> None:
    for raw in (REPO_ROOT / name).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-r "):
            continue
        assert re.fullmatch(r"[A-Za-z0-9_.\-]+==[A-Za-z0-9_.]+", line), f"{name}: {line}"


@pytest.mark.parametrize("name", sorted(SAMPLE_SHA_PREFIXES))
def test_public_sample_checksum(name: str, public_sample: Callable[[str], Path]) -> None:
    path = public_sample(name)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest.startswith(SAMPLE_SHA_PREFIXES[name])
