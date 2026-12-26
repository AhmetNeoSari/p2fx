"""Pinned target versions of the generated project (SPEC 4.5).

Single source of truth: the p2fx.yaml sample and the pom templates read from here.
The JavaFX version was verified against Maven Central in Stage 0
(vault note: Bulgular/Geliştirme ortamı).
"""

from typing import Final

JAVA_RELEASE: Final = 11
"""Value of `maven.compiler.release`."""

JAVAFX_DEFAULT: Final = "17.0.21"
"""Latest GA patch of the JavaFX 17 LTS line as of 2026-12-26."""

JAVAFX_11_FALLBACK: Final = "11.0.2"
"""JavaFX 11 version selectable through p2fx.yaml when 17 is not allowed."""

JAVAFX_PLATFORM: Final = "linux"
"""Classifier of the JavaFX jars shipped to the target machine (SPEC 9.3)."""
