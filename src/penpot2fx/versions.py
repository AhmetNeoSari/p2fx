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

PROJECT_VERSION: Final = "1.0.0-SNAPSHOT"
"""Version of the generated Maven project."""

MAVEN_MIN: Final = "3.5.4"
"""Oldest Maven the generated project is tested with (unknown at work; ADR-002)."""

JUNIT: Final = "5.10.2"
"""JUnit Jupiter of the generated example tests (test scope; Java 8+, surefire 3.2.5)."""

MAVEN_PLUGINS: Final[dict[str, tuple[str, str]]] = {
    # artifactId -> (groupId, version). Every version requires Maven <= 3.2.5 (checked in
    # the plugin poms, Stage 3); newer lines (compiler 3.13, jar 3.4, install 3.1.2,
    # dependency 3.8) require Maven 3.6.3 and are avoided on purpose.
    "maven-clean-plugin": ("org.apache.maven.plugins", "3.3.2"),
    "maven-resources-plugin": ("org.apache.maven.plugins", "3.3.1"),
    "maven-compiler-plugin": ("org.apache.maven.plugins", "3.11.0"),
    "maven-surefire-plugin": ("org.apache.maven.plugins", "3.2.5"),
    "maven-jar-plugin": ("org.apache.maven.plugins", "3.3.0"),
    "maven-install-plugin": ("org.apache.maven.plugins", "3.1.1"),
    "maven-deploy-plugin": ("org.apache.maven.plugins", "3.1.1"),
    "maven-dependency-plugin": ("org.apache.maven.plugins", "3.6.1"),
    "build-helper-maven-plugin": ("org.codehaus.mojo", "3.4.0"),
}
