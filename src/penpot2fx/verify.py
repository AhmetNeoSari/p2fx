"""`p2fx verify` (SPEC 7, 10.1, ADR-015).

Builds the generated project with Maven (which also runs its tests), opens every screen with
the mock backend, writes a picture of it and compares it with `reference/<Screen>.png`.
Everything lands in `verify/`: pictures, difference pictures, the build log and
`verify-report.md`. Nothing outside `verify/` and `.p2fx/tmp/` is written.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from penpot2fx import writer
from penpot2fx.errors import ExitCode, P2fxError
from penpot2fx.generators.javamodel import JProject
from penpot2fx.model import Package
from penpot2fx.reader import read_objects

VERIFY_DIR = "verify"
REFERENCE_DIR = "reference"
DEFAULT_THRESHOLD = 3.0
"""Percent of differing pixels a screen may have (text is drawn differently; SPEC 10.1)."""
DEFAULT_TOLERANCE = 48
"""A pixel differs when one colour channel is off by more than this (0-255)."""
SETTLE_MS = 600
"""How long a screen may take to show its mock data before the picture is taken."""

_BUILD_TIMEOUT = 1800
_CHECK_TIMEOUT = 600
_CSS_WARNING = re.compile(r"css|stylesheet", re.IGNORECASE)


def verify_info(java: JProject) -> dict[str, Any]:
    """What verify needs from a generation, kept in the lock (no design file needed later)."""
    return {
        "package": java.package,
        "artifact": java.design.project.artifact_id,
        "screens": [
            {
                "name": s.name,
                "constant": s.constant,
                "board": s.screen.board,
                "page": s.screen.page,
                "page_id": s.screen.page_id,
                "board_id": s.screen.penpot_id,
            }
            for s in java.navigable
        ],
    }


@dataclass(frozen=True, slots=True)
class Options:
    out: Path
    design: Package | None = None  # board pictures Penpot keeps, used when reference/ has none
    threshold: float = DEFAULT_THRESHOLD
    tolerance: int = DEFAULT_TOLERANCE
    mvn: str | None = None
    skip_build: bool = False


@dataclass(slots=True)
class ScreenResult:
    name: str
    board: str
    reference: str | None = None  # path relative to the project
    width: int = 0
    height: int = 0
    pixels: int = 0
    differing: int = 0
    error: str | None = None

    @property
    def percent(self) -> float:
        return 100.0 * self.differing / self.pixels if self.pixels else 0.0


@dataclass(slots=True)
class Result:
    build_ok: bool | None = None  # None: not built (--skip-build)
    build_seconds: float = 0.0
    tests: int = 0
    failures: list[str] = field(default_factory=list)  # "Class.method: message"
    skipped: int = 0
    screens: list[ScreenResult] = field(default_factory=list)
    visual_skipped: str | None = None  # why the pictures were not taken
    css_warnings: list[str] = field(default_factory=list)
    threshold: float = DEFAULT_THRESHOLD

    @property
    def over(self) -> list[ScreenResult]:
        return [s for s in self.screens if s.pixels and s.percent > self.threshold]

    @property
    def failed(self) -> bool:
        """Build, test or screen failures: exit code 1."""
        return self.build_ok is False or bool(self.failures) or any(s.error for s in self.screens)

    @property
    def warnings(self) -> int:
        """Differences over the threshold, CSS warnings, no pictures: 2 with --strict."""
        return len(self.over) + len(self.css_warnings) + (1 if self.visual_skipped else 0)

    def exit_code(self, strict: bool) -> int:
        if self.failed:
            return int(ExitCode.USER_ERROR)
        return int(ExitCode.WARNINGS) if strict and self.warnings else int(ExitCode.OK)


class VerifyError(P2fxError):
    """The project cannot be verified; the message says why."""


def run(options: Options) -> Result:
    out = options.out
    lock = writer.read_lock(out) if out.is_dir() else None
    if lock is None:
        raise VerifyError(f"{out}: p2fx ile üretilmiş bir proje değil (.p2fx/lock.json yok)")
    info = lock.get("verify")
    if not isinstance(info, dict):
        raise VerifyError(
            f"{out}: lock dosyasında doğrulama bilgisi yok; projeyi bu sürümle yeniden üretin"
            " (p2fx generate)"
        )
    target = out / VERIFY_DIR
    target.mkdir(exist_ok=True)
    for old in target.glob("*.png"):
        old.unlink()
    result = Result(threshold=options.threshold)
    java, javac = _jdk()
    if not options.skip_build:
        _build(options, result, target)
        _tests(out, result)
    if result.build_ok is False:
        result.visual_skipped = "derleme başarısız"
    else:
        _screens(options, info, result, target, java, javac)
    (target / "verify-report.md").write_text(render_report(result, out), encoding="utf-8")
    return result


def _jdk() -> tuple[str, str]:
    home = os.environ.get("JAVA_HOME")
    if home:
        java, javac = Path(home) / "bin" / "java", Path(home) / "bin" / "javac"
        if java.is_file() and javac.is_file():
            return str(java), str(javac)
    java_path, javac_path = shutil.which("java"), shutil.which("javac")
    if java_path and javac_path:
        return java_path, javac_path
    raise VerifyError(
        "JDK bulunamadı: JAVA_HOME'u bir JDK 11'e ayarlayın ya da javac'ı PATH'e ekleyin"
    )


def _build(options: Options, result: Result, target: Path) -> None:
    mvn = options.mvn or shutil.which("mvn")
    if not mvn:
        raise VerifyError("Maven bulunamadı: mvn'i PATH'e ekleyin ya da --mvn ile yolunu verin")
    started = time.monotonic()
    try:
        done = subprocess.run(
            [mvn, "-B", "package"],
            cwd=options.out,
            capture_output=True,
            text=True,
            timeout=_BUILD_TIMEOUT,
            check=False,
        )
    except OSError as exc:
        raise VerifyError(f"Maven çalıştırılamadı ({mvn}): {exc}") from None
    except subprocess.TimeoutExpired:
        raise VerifyError(f"Maven {_BUILD_TIMEOUT} saniyede bitmedi") from None
    result.build_seconds = time.monotonic() - started
    (target / "build.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    result.build_ok = done.returncode == 0


def _tests(out: Path, result: Result) -> None:
    """Counts the surefire reports of every module."""
    for report in sorted(out.glob("*/target/surefire-reports/TEST-*.xml")):
        try:
            suite = ET.parse(report).getroot()  # written by Maven on this machine
        except ET.ParseError:
            continue
        for case in suite.iter("testcase"):
            result.tests += 1
            problem = case.find("failure")
            if problem is None:
                problem = case.find("error")
            if problem is not None:
                message = (problem.get("message") or problem.get("type") or "").splitlines()
                short = case.get("classname", "").rsplit(".", 1)[-1]
                result.failures.append(
                    f"{short}.{case.get('name')}: {message[0] if message else ''}".rstrip(": ")
                )
            elif case.find("skipped") is not None:
                result.skipped += 1


def _screens(
    options: Options,
    info: dict[str, Any],
    result: Result,
    target: Path,
    java: str,
    javac: str,
) -> None:
    out = options.out
    screens = [s for s in info.get("screens", []) if isinstance(s, dict)]
    for s in screens:
        reference = _reference(out, s)
        if reference is None and options.design is not None:
            reference = _penpot_picture(options.design, s, target)
        result.screens.append(
            ScreenResult(
                name=str(s["name"]),
                board=str(s.get("board", "")),
                reference=reference.relative_to(out).as_posix() if reference else None,
            )
        )
    if not screens:
        result.visual_skipped = "projede ekran yok"
        return
    if os.name == "posix" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        result.visual_skipped = "görüntü yok (DISPLAY ayarlı değil); JavaFX ekranları çizemez"
        return
    app = out / "app" / "target"
    jar = app / f"{info.get('artifact')}.jar"
    if not jar.is_file():
        raise VerifyError(f"{jar.relative_to(out)} yok: önce derleyin (--skip-build olmadan)")
    classpath = os.pathsep.join([str(jar), *(str(p) for p in sorted((app / "lib").glob("*.jar")))])
    classes = out / ".p2fx" / "tmp" / "verify-classes"
    classes.mkdir(parents=True, exist_ok=True)
    source = resources.files("penpot2fx") / "java" / "ScreenCheck.java"
    with resources.as_file(source) as path:
        compiled = subprocess.run(
            [javac, "-d", str(classes), "-cp", classpath, str(path)],
            capture_output=True,
            text=True,
            timeout=_CHECK_TIMEOUT,
            check=False,
        )
    if compiled.returncode != 0:
        raise VerifyError(f"ekran denetim programı derlenemedi:\n{compiled.stderr.strip()}")
    args = [
        java,
        "-Dapp.backend=mock",
        "-Dapp.mock.delay=0",
        "-cp",
        os.pathsep.join([str(classes), classpath]),
        "ScreenCheck",
        str(info.get("package")),
        str(target),
        str(options.tolerance),
        str(SETTLE_MS),
    ]
    for s, screen in zip(screens, result.screens, strict=True):
        args.append(
            f"{s['constant']}={screen.name}={out / screen.reference if screen.reference else '-'}"
        )
    try:
        done = subprocess.run(
            args, capture_output=True, text=True, timeout=_CHECK_TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        raise VerifyError(f"ekran denetimi {_CHECK_TIMEOUT} saniyede bitmedi") from None
    _read_check(done.stdout, result)
    missing = [s for s in result.screens if not s.width and not s.error]
    for screen in missing:
        screen.error = "ekran açılamadı (ayrıntı: verify/screens.log)"
    result.css_warnings = _css_warnings(done.stderr)
    (target / "screens.log").write_text(done.stdout + done.stderr, encoding="utf-8")


def _read_check(stdout: str, result: Result) -> None:
    by_name = {s.name: s for s in result.screens}
    for line in stdout.splitlines():
        parts = line.split(" ", 2)
        if len(parts) < 3 or parts[1] not in by_name:
            continue
        screen = by_name[parts[1]]
        if parts[0] == "FAILED":
            screen.error = parts[2]
        elif parts[0] == "SCREEN":
            numbers = parts[2].split(" ")
            screen.width, screen.height = int(numbers[0]), int(numbers[1])
            if numbers[2] != "-":
                screen.pixels, screen.differing = int(numbers[2]), int(numbers[3])


def _css_warnings(stderr: str) -> list[str]:
    """JavaFX reports CSS problems on stderr as a logger line and a WARNING line."""
    lines = stderr.splitlines()
    found: list[str] = []
    for index, line in enumerate(lines):
        if line.startswith("WARNING:") and (
            _CSS_WARNING.search(line) or (index and _CSS_WARNING.search(lines[index - 1]))
        ):
            if "Unsupported JavaFX configuration" in line:
                continue
            found.append(line.removeprefix("WARNING:").strip())
    return found


def _reference(out: Path, screen: dict[str, Any]) -> Path | None:
    """`reference/<Screen>.png`, or the board's name as Penpot names its exports."""
    folder = out / REFERENCE_DIR
    board = str(screen.get("board", ""))
    for name in (str(screen["name"]), board, board.replace("/", "_")):
        if not name:
            continue
        candidate = folder / f"{name}.png"
        if candidate.is_file():
            return candidate
    return None


def _penpot_picture(design: Package, screen: dict[str, Any], target: Path) -> Path | None:
    """The full-size picture Penpot keeps of a board, when the export carries one."""
    for penpot_file in design.files:
        for record in penpot_file.thumbnails.values():
            if (
                isinstance(record, dict)
                and record.get("frameId") == screen.get("board_id")
                and record.get("pageId") == screen.get("page_id")
            ):
                media = str(record.get("mediaId"))
                data = read_objects(design, [media]).get(media)
                if data:
                    path = target / f"{screen['name']}-penpot.png"
                    path.write_bytes(data)
                    return path
    return None


def render_report(result: Result, out: Path) -> str:
    lines = ["# p2fx verify", ""]
    if result.build_ok is None:
        lines.append("- Derleme: atlandı (`--skip-build`).")
    elif result.build_ok:
        lines.append(f"- Derleme: başarılı ({result.build_seconds:.0f} sn, `verify/build.log`).")
    else:
        lines.append("- Derleme: **başarısız**. Ayrıntı: `verify/build.log`.")
    if result.build_ok is not None:
        passed = result.tests - len(result.failures) - result.skipped
        lines.append(
            f"- Testler: {result.tests} test, {passed} geçti, {len(result.failures)} başarısız,"
            f" {result.skipped} atlandı."
        )
        lines += [f"  - **{f}**" for f in result.failures]
    if result.visual_skipped:
        lines.append(f"- Görsel karşılaştırma: atlandı: {result.visual_skipped}.")
    else:
        compared = [s for s in result.screens if s.pixels]
        lines.append(
            f"- Görsel karşılaştırma: {len(result.screens)} ekran, {len(compared)} tanesi"
            f" referansla karşılaştırıldı; eşik %{result.threshold:g}."
        )
    if result.css_warnings:
        lines.append(f"- JavaFX CSS uyarısı: {len(result.css_warnings)}")
        lines += [f"  - `{w}`" for w in result.css_warnings]
    if result.screens and not result.visual_skipped:
        lines += ["", "## Ekranlar", ""]
        lines += ["| Ekran | Board | Referans | Fark | Sonuç |", "|---|---|---|---|---|"]
        for s in result.screens:
            if s.error:
                verdict, diff = f"**hata**: {s.error}", "-"
            elif not s.pixels:
                verdict, diff = "referans yok", "-"
            else:
                diff = f"%{s.percent:.2f}"
                verdict = "**eşiğin üstünde**" if s.percent > result.threshold else "geçti"
            reference = f"`{s.reference}`" if s.reference else "-"
            lines.append(f"| {s.name} | {s.board} | {reference} | {diff} | {verdict} |")
        for s in result.screens:
            if s.error or not s.width:
                continue
            lines += ["", f"### {s.name}", "", f"![{s.name}]({s.name}.png)"]
            if s.pixels and s.reference:
                lines += [
                    "",
                    f"Referans: ![{s.name} referans](../{s.reference})",
                    "",
                    f"Fark (kırmızı): ![{s.name} fark]({s.name}-diff.png)",
                ]
        if any(not s.pixels for s in result.screens):
            lines += [
                "",
                "Referans resmi olmayan ekranlar yalnızca çizildi. Penpot'ta board'u PNG olarak"
                f" dışa aktarıp `{REFERENCE_DIR}/<Ekran>.png` ya da"
                f" `{REFERENCE_DIR}/<Board adı>.png` olarak koyun. Tasarım dosyasını vermek de"
                " yeter (`p2fx verify tasarim.penpot --out ...`), ama Penpot her dosyada board"
                " resmi saklamıyor.",
            ]
    return "\n".join(lines) + "\n"
