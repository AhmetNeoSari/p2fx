"""IR -> generated JavaFX project (SPEC 4, 5). Generators see only the IR."""

from __future__ import annotations

from dataclasses import dataclass

from penpot2fx import ir
from penpot2fx.diagnostics import Diagnostic, Diagnostics
from penpot2fx.generators.files import OutputFile, Owner
from penpot2fx.generators.fxml import Note
from penpot2fx.generators.javamodel import GenerationError, JProject, exported_names
from penpot2fx.generators.project import generate
from penpot2fx.generators.report import render_report

REPORT = "p2fx-report.md"

__all__ = ["REPORT", "GeneratedProject", "GenerationError", "OutputFile", "Owner", "build_project"]


@dataclass
class GeneratedProject:
    files: list[OutputFile]  # without the report, see with_report
    notes: list[Note]
    java: JProject
    ids: dict[str, str]  # "page id/shape id" -> Screen or Screen.javaName (SPEC 6)
    names: set[str]  # generated identifiers hand-written code may use
    user_files: set[str]  # paths of user-owned files the generator offers

    def with_report(
        self, findings: list[Diagnostic], file_name: str, regeneration: list[str]
    ) -> list[OutputFile]:
        report = render_report(self.java, findings, self.notes, file_name, regeneration)
        return sorted(
            [*self.files, OutputFile(REPORT, report, Owner.GENERATED)], key=lambda f: f.path
        )


def _ids(design: ir.Design) -> dict[str, str]:
    ids: dict[str, str] = {}
    for screen in design.screens:
        # shape ids are unique only within a page; a duplicated page keeps them
        ids[f"{screen.page_id}/{screen.penpot_id}"] = screen.name
        for node in screen.root.walk():
            if node is not screen.root and node.java_name:
                ids[f"{screen.page_id}/{node.id}"] = f"{screen.name}.{node.java_name}"
    return ids


def build_project(design: ir.Design, diagnostics: Diagnostics) -> GeneratedProject:
    """Every project file but the report; raises GenerationError on name clashes."""
    files, notes, java = generate(design, diagnostics)
    names: set[str] = set()
    for screen in java.screens:
        names |= exported_names(screen)
    user_files = {f.path for f in files if f.owner in (Owner.USER, Owner.EXAMPLE)}
    return GeneratedProject(files, notes, java, _ids(design), names, user_files)
