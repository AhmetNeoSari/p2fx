"""IR -> every file of the generated Maven project (SPEC 4)."""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Final
from xml.sax.saxutils import escape

import jinja2

from penpot2fx import ir
from penpot2fx.analyzer.convert import fmt
from penpot2fx.diagnostics import Diagnostics
from penpot2fx.generators import fxml, javamodel
from penpot2fx.generators.files import (
    EXAMPLE_NOTE,
    GENERATED_NOTE,
    USER_NOTE,
    OutputFile,
    Owner,
)
from penpot2fx.generators.javamodel import (
    JAction,
    JControl,
    JDataClass,
    JProject,
    JProperty,
    JScreen,
    JType,
    java_string,
)
from penpot2fx.naming import Role
from penpot2fx.versions import JAVA_RELEASE, JUNIT, MAVEN_PLUGINS, PROJECT_VERSION

TEMPLATES: Final = Path(__file__).resolve().parent.parent / "templates"
FOCUS_COLOR: Final = "#2563eb"
TEXT_INPUTS: Final = frozenset({Role.INPUT, Role.PASSWORD, Role.TEXTAREA})
MOCK_TICK_RATE: Final = 60
MODULE_PURPOSE: Final = {
    "contract": "Pure Java 11: API interfaces and data classes. No JavaFX, no other module.",
    "frontend": "JavaFX views and ViewModels. Depends on the contract only, never on a backend.",
    "mock-backend": "Mock implementation of the contract. No JavaFX.",
    "backend": "Your real backend. It only knows the contract: JavaFX imports do not compile here.",
    "app": "Starter: puts the modules together.",
}


def _environment() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(TEMPLATES)),
        undefined=jinja2.StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        autoescape=False,
    )
    env.filters["jstr"] = java_string
    env.filters["num"] = lambda v: fmt(float(v))
    env.filters["xml"] = escape
    env.filters["field_type"] = _field_type
    env.filters["initializer"] = _initializer
    env.filters["list_getter"] = lambda p: f"get{javamodel.upper_first(p.name)}"
    return env


def _field_type(prop: JProperty) -> str:
    if prop.collection or not prop.readonly:
        return prop.declared
    return prop.impl.replace("<>", f"<{prop.value_type.boxed}>")


def _initializer(prop: JProperty) -> str:
    if prop.collection:
        return prop.initial
    return f'new {prop.impl}(this, "{prop.name}", {prop.initial})'


def _java_path(package: str, name: str, module: str) -> str:
    return f"{module}/src/main/generated/{package.replace('.', '/')}/{name}.java"


def _user_java_path(package: str, name: str, module: str) -> str:
    return f"{module}/src/main/java/{package.replace('.', '/')}/{name}.java"


def _resource_path(package: str, name: str, module: str) -> str:
    return f"{module}/src/main/generated-resources/{package.replace('.', '/')}/{name}"


def _simple(qualified: str) -> str:
    return qualified.rsplit(".", 1)[1]


_NUMBER: Final = re.compile(r"-?\d[\d.,]*")


def _number(text: str) -> str | None:
    """The number in a design text ('€6,200' -> '6200', '1.234,5' -> '1234.5')."""
    found = _NUMBER.search(text.replace(" ", ""))
    if found is None:
        return None
    raw = found.group().rstrip(".,")
    if "," in raw and "." in raw:
        decimal = "," if raw.rfind(",") > raw.rfind(".") else "."
        raw = raw.replace("." if decimal == "," else ",", "").replace(",", ".")
    elif "," in raw:
        head, _, tail = raw.rpartition(",")
        raw = raw.replace(",", "") if len(tail) == 3 else f"{head.replace(',', '')}.{tail}"
    elif raw.count(".") > 1 or (raw.count(".") == 1 and len(raw.rpartition(".")[2]) == 3):
        raw = raw.replace(".", "") if raw.count(".") > 1 else raw
    return raw


def _literal(text: str, jtype: JType, imports: set[str]) -> str:
    """A design text as a Java value of `jtype`; a zero value when it does not fit."""
    name = jtype.text
    if name == "String":
        return java_string(text)
    if name in ("boolean", "Boolean"):
        return "true" if text.strip().casefold() in ("true", "yes", "evet", "on", "1") else "false"
    if name == "LocalDate":
        return _date_literal(text, imports)
    return _number_literal(name, _number(text), imports)


def _number_literal(name: str, number: str | None, imports: set[str]) -> str:
    if name == "BigDecimal":
        imports.add("java.math.BigDecimal")
        return f'new BigDecimal("{number}")' if number else "BigDecimal.ZERO"
    integral = number.split(".")[0] if number else "0"
    real = repr(float(number)) if number else "0.0"
    forms = {
        "int": integral,
        "Integer": integral,
        "long": f"{integral}L",
        "Long": f"{integral}L",
        "double": real,
        "Double": real,
        "float": f"{real}f",
        "Float": f"{real}f",
    }
    return forms.get(name, "null")


def _date_literal(text: str, imports: set[str]) -> str:
    imports.add("java.time.LocalDate")
    found = re.search(r"(\d{4})-(\d{2})-(\d{2})", text) or re.search(
        r"(\d{2})[./](\d{2})[./](\d{4})", text
    )
    if found is None:
        return "LocalDate.of(2024, 1, 1)"
    a, b, c = (int(g) for g in found.groups())
    year, month, day = (a, b, c) if a > 31 else (c, b, a)
    try:
        datetime.date(year, month, day)
    except ValueError:
        return "LocalDate.of(2024, 1, 1)"
    return f"LocalDate.of({year}, {month}, {day})"


def _imports(names: Iterable[str], package: str) -> list[str]:
    """Sorted imports without java.lang and same-package classes."""
    out = set()
    for name in names:
        owner = name.rsplit(".", 1)[0]
        if owner in ("java.lang", package):
            continue
        out.add(name)
    return sorted(out)


class _Generator:
    def __init__(self, project: JProject, diagnostics: Diagnostics) -> None:
        self.p = project
        self.diagnostics = diagnostics
        self.env = _environment()
        self.files: list[OutputFile] = []
        self.messages: dict[str, str] = {}
        self.notes: list[fxml.Note] = []
        self.types = {t.name: t for t in project.types}

    def render(self, template: str, owner: Owner, **context: Any) -> str:
        notes = {Owner.GENERATED: GENERATED_NOTE, Owner.EXAMPLE: EXAMPLE_NOTE}
        note = notes.get(owner, USER_NOTE)
        return self.env.get_template(template).render(note=note, p=self.p, **context)

    def add(self, path: str, template: str, owner: Owner = Owner.GENERATED, **context: Any) -> None:
        self.files.append(OutputFile(path, self.render(template, owner, **context), owner))

    def add_text(self, path: str, content: str, owner: Owner = Owner.GENERATED) -> None:
        self.files.append(OutputFile(path, content, owner))

    def add_bytes(self, path: str, data: bytes) -> None:
        self.files.append(OutputFile(path, data, Owner.GENERATED))

    # -- project -------------------------------------------------------------------------

    def run(self) -> list[OutputFile]:
        p = self.p
        project = p.design.project
        self.add(
            "pom.xml",
            "maven/root-pom.xml.j2",
            project=project,
            version=PROJECT_VERSION,
            java_release=JAVA_RELEASE,
            junit_version=JUNIT,
            plugins=sorted(MAVEN_PLUGINS.items()),
        )
        g, a = project.group_id, project.artifact_id
        fx = [("org.openjfx", "javafx-controls"), ("org.openjfx", "javafx-fxml")]
        deps: dict[str, list[tuple[str, str]]] = {
            "contract": [],
            "frontend": [(g, f"{a}-contract"), *fx],
            "mock-backend": [(g, f"{a}-contract")],
            "backend": [(g, f"{a}-contract")],
            "app": [
                (g, f"{a}-contract"),
                (g, f"{a}-frontend"),
                (g, f"{a}-mock-backend"),
                (g, f"{a}-backend"),
                *fx,
            ],
        }
        for module, dependencies in deps.items():
            self.add(
                f"{module}/pom.xml",
                "maven/module-pom.xml.j2",
                Owner.USER,
                project=project,
                version=PROJECT_VERSION,
                module=module,
                dependencies=dependencies,
                purpose=MODULE_PURPOSE[module],
                main_class=f"{p.app}.Launcher",
            )
        self.add_text(".gitignore", "target/\n.p2fx/tmp/\n*.iml\n.idea/\n.vscode/\n", Owner.USER)
        self.contract()
        self.frontend()
        self.mock()
        self.backend()
        self.app()
        return self.files

    # -- contract ------------------------------------------------------------------------

    def data_class(self, cls: JDataClass) -> None:
        imports = _imports([*cls.imports, "java.util.Objects"], cls.package)
        self.add(
            _java_path(cls.package, cls.name, "contract"),
            "contract/DataClass.java.j2",
            cls=cls,
            imports=imports,
        )

    def contract(self) -> None:
        p = self.p
        for name in (
            "Backend",
            "Backends",
            "NotImplemented",
            "NotImplementedException",
            "Subscription",
            "ListChange",
        ):
            self.add(_java_path(p.contract, name, "contract"), f"contract/{name}.java.j2")
        for cls in p.types:
            self.data_class(cls)
        for s in p.screens:
            actions = [a for a in s.actions if a.calls_backend]
            names = ["java.util.concurrent.CompletionStage", f"{p.contract}.NotImplemented"]
            names += [f"{s.contract_package}.{c.name}" for c in s.data_classes]
            if s.listener:
                names.append(f"{p.contract}.Subscription")
            if not actions and not s.load:
                names = [
                    n for n in names if not n.endswith((".CompletionStage", ".NotImplemented"))
                ]
            self.add(
                _java_path(s.contract_package, s.api, "contract"),
                "contract/Api.java.j2",
                s=s,
                actions=actions,
                imports=_imports(names, s.contract_package),
            )
            if s.listener:
                listener_imports: set[str] = set()
                for prop in s.live_properties:
                    listener_imports.add(f"{p.contract}.ListChange")
                    listener_imports.update(prop.value_type.imports)
                self.add(
                    _java_path(s.contract_package, s.listener, "contract"),
                    "contract/Listener.java.j2",
                    s=s,
                    imports=_imports(listener_imports, s.contract_package),
                )
            for enum in s.enums:
                field = next(pr.name for pr in s.properties if pr.value_type.enum == enum.name)
                self.add(
                    _java_path(s.contract_package, enum.name, "contract"),
                    "contract/Enum.java.j2",
                    enum=enum,
                    field=field,
                    screen=s.name,
                )
            for cls in s.data_classes:
                self.data_class(cls)
            if s.load:
                self.data_class(s.load)

    # -- frontend ------------------------------------------------------------------------

    def frontend(self) -> None:
        p = self.p
        for name in (
            "Screen",
            "Navigator",
            "Overlay",
            "ScreenViewModel",
            "Scheduler",
            "SystemScheduler",
            "Coalescer",
            "ListFeed",
            "ViewSupport",
            "ConstraintPane",
            "BoolShape",
            "Fonts",
            "LoadedView",
            "ViewFactory",
            "FxNavigator",
        ):
            self.add(_java_path(p.frontend, name, "frontend"), f"frontend/{name}.java.j2")
        for s in p.screens:
            self.screen(s)
        self.add_text(_resource_path(p.frontend, "tokens.css", "frontend"), self.tokens_css())
        for image in p.design.images:
            name = f"images/{image.object_id}.{image.extension}"
            self.add_bytes(_resource_path(p.frontend, name, "frontend"), image.data)
        for font in p.design.font_files:
            self.add_bytes(
                _resource_path(p.frontend, f"fonts/{font.file_name}", "frontend"), font.data
            )
        self.add_text(
            _resource_path(p.frontend, "messages.properties", "frontend"), self.messages_file()
        )
        self.add_text(
            "frontend/src/main/resources/overrides.css",
            f"/* {USER_NOTE}\n"
            "   Loaded after the generated styles: rules here win over the design. */\n",
            Owner.USER,
        )

    def screen(self, s: JScreen) -> None:
        parts = {
            part.name: f"/{part.frontend_package.replace('.', '/')}/{part.fxml}"
            for part in self.p.screens
            if part.screen.part
        }
        output = fxml.render_screen(s, f"{s.frontend_package}.{s.view}", self.p.design, parts)
        self.add_text(_resource_path(s.frontend_package, s.fxml, "frontend"), output.fxml)
        self.add_text(
            _resource_path(s.frontend_package, f"{s.css_name}.css", "frontend"), output.css
        )
        for collection, cell in sorted(output.cells.items()):
            self.add_text(
                _resource_path(s.frontend_package, fxml.cell_fxml_name(s, collection), "frontend"),
                cell,
            )
        self.messages.update(output.messages)
        self.notes.extend(output.notes)
        self.add(
            _java_path(s.frontend_package, f"{s.name}ViewModelBase", "frontend"),
            "frontend/ViewModelBase.java.j2",
            s=s,
            imports=self.view_model_imports(s),
        )
        hooks = [f"{a.can_hook}()" for a in s.actions][:1] + [
            f"{a.success_hook}()" for a in s.actions if a.calls_backend
        ][:1]
        self.add(
            _user_java_path(s.frontend_package, s.view_model, "frontend"),
            "frontend/ViewModel.java.j2",
            Owner.USER,
            s=s,
            hooks=" and ".join(hooks),
        )
        self.view_model_test(s)
        bindings, handlers, imports = self.view_code(s)
        controls = [c for c in s.controls if c.control_class]
        columns = self.table_columns(s, imports)
        resources = any("resources" in line for line in bindings)
        if resources:
            imports.add("java.util.ResourceBundle")
        self.add(
            _java_path(s.frontend_package, f"{s.name}ViewBase", "frontend"),
            "frontend/ViewBase.java.j2",
            s=s,
            controls=controls,
            columns=columns,
            resources=resources,
            bindings=bindings,
            handlers=handlers,
            imports=_imports(imports, s.frontend_package),
        )
        self.add(
            _user_java_path(s.frontend_package, s.view, "frontend"),
            "frontend/View.java.j2",
            Owner.USER,
            s=s,
        )

    def view_model_imports(self, s: JScreen) -> list[str]:
        p = self.p
        names = {
            "java.util.Objects",
            "java.util.concurrent.Executor",
            f"{p.frontend}.Navigator",
            f"{p.frontend}.ScreenViewModel",
            f"{p.frontend}.Scheduler",
            f"{s.contract_package}.{s.api}",
        }
        names.update(s.contract_imports())
        if any(
            (a.navigation or "").startswith("navigator.goTo(Screen")
            or "Screen." in (a.navigation or "")
            or a.on_success
            for a in s.actions
        ):
            names.add(f"{p.frontend}.Screen")
        if any("Overlay." in (a.navigation or "") for a in s.actions):
            names.add(f"{p.frontend}.Overlay")
        if s.stream_properties:
            names.add(f"{p.frontend}.Coalescer")
        if s.live_properties:
            names.update({f"{p.frontend}.ListFeed", f"{p.contract}.ListChange"})
        if s.listener:
            names.add(f"{p.contract}.Subscription")
        if any(a.calls_backend for a in s.actions) or s.load:
            names.update(
                {
                    "javafx.beans.property.ReadOnlyBooleanProperty",
                    "javafx.beans.property.ReadOnlyBooleanWrapper",
                }
            )
        if s.load:
            names.update(
                {
                    "javafx.beans.property.ReadOnlyStringProperty",
                    "javafx.beans.property.ReadOnlyStringWrapper",
                }
            )
        for prop in s.properties:
            names.update(prop.value_type.imports)
            if prop.collection:
                names.update(
                    {"javafx.collections.ObservableList", "javafx.collections.FXCollections"}
                )
                continue
            for simple in (prop.declared, _field_type(prop), prop.impl):
                base = simple.split("<", 1)[0]
                names.add(f"javafx.beans.property.{base}")
            if prop.value_type.enum:
                names.add(f"{s.contract_package}.{prop.value_type.enum}")
        return _imports(names, s.frontend_package)

    def view_code(self, s: JScreen) -> tuple[list[str], list[tuple[str, list[str]]], set[str]]:
        p = self.p
        imports = {"javafx.fxml.FXML", "java.util.Objects"}
        bindings: list[str] = []
        handlers: list[tuple[str, list[str]]] = []
        actions = {a.node_java_name: a for a in s.actions}
        for c in s.controls:
            if not c.control_class:
                continue
            package = (
                "javafx.scene.image" if c.control_class == "ImageView" else "javafx.scene.control"
            )
            imports.add(f"{package}.{c.control_class}")
            n = c.java_name
            prop = s.property(n)
            vm = f"viewModel.{n}Property()"
            role = c.role
            if role is Role.TEXTAREA:
                imports.add(f"{p.frontend}.ViewSupport")
                bindings.append(f"ViewSupport.tabMovesFocus({n});")
            if role in TEXT_INPUTS and prop:
                bindings.append(f"{n}.textProperty().bindBidirectional({vm});")
            elif role in (Role.CHECKBOX, Role.TOGGLE) and prop:
                bindings.append(f"{n}.selectedProperty().bindBidirectional({vm});")
            elif role in (Role.SLIDER, Role.DATE) and prop:
                bindings.append(f"{n}.valueProperty().bindBidirectional({vm});")
            elif role is Role.PROGRESS and prop:
                bindings.append(f"{n}.progressProperty().bind({vm});")
            elif role in (Role.COMBO, Role.LIST, Role.TABLE) and prop:
                bindings += self.collection_binding(s, c, prop, imports)
            elif role is Role.IMAGE and prop:
                imports.add(f"{p.frontend}.ViewSupport")
                bindings.append(f"{n}.imageProperty().bind(ViewSupport.image({vm}));")
            elif role is Role.LABEL:
                bindings += self.label_binding(c.node, n, prop, imports)
            elif role is Role.STATUS and prop:
                imports.add(f"{p.frontend}.ViewSupport")
                bindings.append(f"ViewSupport.bindState({n}, {vm});")
            elif role is Role.SWITCH and prop:
                imports.add(f"{p.frontend}.ViewSupport")
                bindings += [
                    f"{n}.setSelected({vm}.get());",
                    f"{vm}.addListener((observable, before, now) -> {n}.setSelected(now));",
                    f"ViewSupport.bindState({n}, {vm});",
                ]
            action = actions.get(n)
            if action is None:
                continue
            if action.calls_backend:
                if role is Role.SWITCH or role is Role.STATUS:
                    imports.add(f"{p.frontend}.ViewSupport")
                    bindings.append(
                        f'ViewSupport.bindFlag({n}, "pending", '
                        f"viewModel.{action.running}Property());"
                    )
                else:
                    bindings.append(
                        f"{n}.disableProperty().bind(viewModel.{action.running}Property());"
                    )
            if role is Role.SWITCH:
                body = [
                    f"boolean wanted = {n}.isSelected();",
                    f"{n}.setSelected(viewModel.{n}Property().get());",
                    f"viewModel.{action.method}(wanted);",
                ]
            else:
                body = [f"viewModel.{action.method}();"]
            handlers.append((action.handler, body))
        for group, members in sorted(s.radio_groups.items()):
            imports.update({"javafx.scene.control.ToggleGroup", f"{p.frontend}.ViewSupport"})
            local = f"{group}Toggles"
            bindings.append(f"ToggleGroup {local} = new ToggleGroup();")
            for member in members:
                bindings += [
                    f"{member.java_name}.setToggleGroup({local});",
                    f"{member.java_name}.setUserData({java_string(member.java_name)});",
                ]
            bindings += [
                f"{local}.selectedToggleProperty().addListener((observable, before, now) ->",
                f"        viewModel.{group}Property()"
                '.set(now == null ? "" : (String) now.getUserData()));',
                f"viewModel.{group}Property().addListener((observable, before, now) -> "
                f"ViewSupport.selectByUserData({local}, now));",
                f"ViewSupport.selectByUserData({local}, viewModel.{group}Property().get());",
            ]
        return bindings, handlers, imports

    def table_columns(self, s: JScreen, imports: set[str]) -> list[tuple[str, str]]:
        """@FXML table columns of the ViewBase: (declared type, fx:id)."""
        out = []
        for c in s.controls:
            prop = s.property(c.java_name)
            spec = prop.field if prop else None
            if c.role is not Role.TABLE or prop is None or spec is None or spec.collection is None:
                continue
            imports.add("javafx.scene.control.TableColumn")
            imports.update(prop.value_type.imports)
            columns = spec.collection.columns or (ir.Column("", "", c.node.id),)
            for column in columns:
                out.append(
                    (
                        f"TableColumn<{prop.value_type.boxed}, Object>",
                        javamodel.column_field(c.java_name, column),
                    )
                )
        return out

    def collection_binding(
        self, s: JScreen, c: JControl, prop: JProperty, imports: set[str]
    ) -> list[str]:
        """Items, selection, columns and row template of a combo, list or table."""
        p = self.p
        n = c.java_name
        upper = javamodel.upper_first(n)
        selection = f"viewModel.{javamodel.selection_name(n)}Property()"
        lines = [f"{n}.setItems(viewModel.get{upper}());"]
        if c.role is Role.COMBO:
            lines.append(f"{n}.valueProperty().bindBidirectional({selection});")
            return lines
        imports.add(f"{p.frontend}.ViewSupport")
        lines.append(f"ViewSupport.bindSelection({n}.getSelectionModel(), {selection});")
        spec = prop.field
        collection = spec.collection
        if collection is None:
            return lines
        if s.load and collection.source:
            states = "viewModel.loadRunningProperty(), viewModel.loadErrorProperty()"
        else:
            states = "null, null"
        lines.append(f"ViewSupport.placeholder({n}, {states}, resources);")
        item = prop.value_type
        imports.update(item.imports)

        getters = {f.name: f.getter for t in self.p.types if t.name == item.text for f in t.fields}

        def value(column: ir.Column, row: str) -> str:
            if not column.field:
                return row
            return (
                f"{row}.{getters.get(column.field, 'get' + javamodel.upper_first(column.field))}()"
            )

        if c.role is Role.TABLE:
            lines.append(f"ViewSupport.fitColumns({n});")
            for column in collection.columns or (ir.Column("", "", c.node.id),):
                fx_id = javamodel.column_field(n, column)
                lines.append(
                    f"{fx_id}.setCellValueFactory(ViewSupport.cell(row -> {value(column, 'row')}));"
                )
        elif collection.template_id is not None and collection.columns:
            cell = fxml.cell_fxml_name(s, n)
            lines.append(
                f"ViewSupport.rowCells({n}, {s.name}ViewBase.class.getResource("
                f"{java_string(cell)}), resources, (row, item) -> {{"
            )
            for column in collection.columns:
                lines.append(
                    f"    ViewSupport.setText(row.get({java_string(fxml.cell_id(column))}), "
                    f"{value(column, 'item')});"
                )
            lines.append("});")
        return lines

    def label_binding(
        self, node: ir.Node, n: str, prop: JProperty | None, imports: set[str]
    ) -> list[str]:
        if n == "errorMessage":
            return [f"{n}.textProperty().bind(viewModel.errorMessageProperty());"]
        if prop is None:
            return []
        vm = f"viewModel.{n}Property()"
        pattern = dict(node.flags).get("format")
        if pattern:
            imports.update({"javafx.beans.binding.Bindings", "java.util.Locale"})
            return [
                f"{n}.textProperty().bind("
                f"Bindings.format(Locale.ROOT, {java_string(pattern)}, {vm}));"
            ]
        if prop.value_type.text == "String":
            return [f"{n}.textProperty().bind({vm});"]
        if prop.value_type.primitive:
            return [f"{n}.textProperty().bind({vm}.asString());"]
        imports.add("javafx.beans.binding.Bindings")
        return [f"{n}.textProperty().bind(Bindings.convert({vm}));"]

    def tokens_css(self) -> str:
        lines = [
            f"/* {GENERATED_NOTE} */",
            "/* Colors of the design library and tokens, on every screen root. */",
            ".p2fx-screen {",
            f"    -p2fx-focus-color: {FOCUS_COLOR};",
        ]
        lines += [
            f"    -color-{name}: {fxml.color_css(color)};" for name, color in self.p.design.colors
        ]
        lines.append("}")
        return "\n".join(lines) + "\n"

    def messages_file(self) -> str:
        entries = {
            "error.notImplemented": "Henüz uygulanmadı: {0}",
            # what an empty list or table shows (ViewSupport.placeholder)
            "rows.loading": "Yükleniyor…",
            "rows.empty": "Kayıt yok",
            "rows.failed": "Yüklenemedi: {0}",
            **{f"screen.{s.css_name}.title": s.screen.name for s in self.p.navigable},
            **self.messages,
        }
        lines = [
            f"# {GENERATED_NOTE}",
            "# UTF-8. Texts of the design; translate with messages_<lang>.properties.",
        ]
        lines += [
            f"{fxml.properties_escape(k, key=True)}={fxml.properties_escape(v)}"
            for k, v in sorted(entries.items())
        ]
        return "\n".join(lines) + "\n"

    # -- mock and backend ----------------------------------------------------------------

    def sample(self, jtype: JType, name: str, imports: set[str], depth: int = 0) -> str:
        """A deterministic sample value for mock answers."""
        imports.update(jtype.imports)
        text = jtype.text
        simple = {
            "String": java_string(name),
            "boolean": "false",
            "Boolean": "false",
            "double": "0.0",
            "Double": "0.0",
            "float": "0.0f",
            "Float": "0.0f",
            "int": "0",
            "Integer": "0",
            "long": "0L",
            "Long": "0L",
            "BigDecimal": "BigDecimal.ZERO",
            "LocalDate": "LocalDate.of(2024, 1, 1)",
            "LocalDateTime": "LocalDateTime.of(2024, 1, 1, 0, 0)",
            "LocalTime": "LocalTime.NOON",
            "Instant": "Instant.EPOCH",
            "URI": 'URI.create("https://example.com")',
        }
        if text in simple:
            return simple[text]
        if jtype.enum:
            return "null"
        if text.startswith("List<"):
            imports.add("java.util.Collections")
            return "Collections.emptyList()"
        if text.startswith("Map<"):
            imports.add("java.util.Collections")
            return "Collections.emptyMap()"
        cls = self.types.get(text)
        if cls is None or depth > 2:
            return "null"
        args = ", ".join(self.sample(f.type, f.name, imports, depth + 1) for f in cls.fields)
        return f"new {cls.name}({args})"

    def sample_rows(
        self, screen: str, spec: ir.FieldSpec, list_type: JType, imports: set[str]
    ) -> str:
        """The rows a mock load answers for a collection (ADR-014)."""
        listed = self.sample_list(spec, list_type, imports)
        return f'MockSupport.rows({java_string(screen)}, "load", {listed})'

    def sample_list(
        self, spec: ir.FieldSpec, list_type: JType, imports: set[str], indent: int = 20
    ) -> str:
        """The design's sample rows, or three made-up ones when the design shows none."""
        collection = spec.collection
        imports.update(list_type.imports)
        item_text = list_type.text[len("List<") : -1] if list_type.text.startswith("List<") else ""
        cls = self.types.get(item_text)
        columns = collection.columns if collection else ()
        rows = list(collection.samples) if collection and collection.samples else []
        if not rows:
            fields = [c.field for c in columns] or [""]
            rows = [tuple(f"{f or spec.java_name} {i}" for f in fields) for i in (1, 2, 3)]
        values = []
        for row in rows:
            if cls is None:
                values.append(java_string(row[0] if row else ""))
                continue
            by_field = {c.field: v for c, v in zip(columns, row, strict=False)}
            args = [
                _literal(by_field[f.name], f.type, imports)
                if f.name in by_field
                else self.sample(f.type, f.name, imports)
                for f in cls.fields
            ]
            values.append(f"new {cls.name}({', '.join(args)})")
        imports.add("java.util.Arrays")
        gap = "\n" + " " * indent
        return f"Arrays.asList({gap}" + f",{gap}".join(values) + ")"

    def mock(self) -> None:
        p = self.p
        self.add(_java_path(p.mock, "MockSupport", "mock-backend"), "mock/MockSupport.java.j2")
        self.add(
            _java_path(p.mock, "MockBackendBase", "mock-backend"), "mock/MockBackendBase.java.j2"
        )
        self.add(
            _user_java_path(p.mock, "MockBackend", "mock-backend"),
            "mock/MockBackend.java.j2",
            Owner.USER,
        )
        self.add_text(
            f"mock-backend/src/main/generated-resources/META-INF/services/{p.contract}.Backend",
            f"# {GENERATED_NOTE}\n{p.mock}.MockBackend\n",
        )
        for s in p.screens:
            self.mock_api(s)

    def view_model_test(self, s: JScreen) -> None:
        """An example test of the screen's ViewModel, written once (SPEC 10.1)."""
        p = self.p
        imports = {
            "java.util.ArrayList",
            "java.util.List",
            "org.junit.jupiter.api.Test",
            f"{s.contract_package}.{s.api}",
            f"{p.frontend}.Navigator",
            f"{p.frontend}.Screen",
        }
        statics = {"org.junit.jupiter.api.Assertions.assertFalse"}
        backend = next((a for a in s.actions if a.calls_backend and a.request), None)
        navigation = next((a for a in s.actions if a.navigation and not a.calls_backend), None)
        answer = backend_args = navigation_args = ""
        inputs: list[str] = []
        if backend is not None and backend.request is not None:
            statics.add("org.junit.jupiter.api.Assertions.assertEquals")
            imports.update(
                {
                    "java.util.Collections",
                    "java.util.concurrent.CompletableFuture",
                    "java.util.concurrent.CompletionStage",
                    f"{s.contract_package}.{backend.request.name}",
                }
            )
            if backend.response is not None:
                imports.add(f"{s.contract_package}.{backend.response.name}")
                fields = backend.response.fields
                args = ", ".join(self.test_value(s, f.type, f.name, imports) for f in fields)
                answer = f"new {backend.response.name}({args})"
            else:
                answer = "null"
            backend_args = ", ".join(
                self.test_value(s, a.type, a.name, imports) for a in backend.params
            )
            for arg in backend.args:  # fill the inputs the request reads, for canX() hooks
                found = re.fullmatch(r"(\w+)\.get\(\)", arg.expression)
                prop = s.property(found.group(1)) if found else None
                if prop is not None and not prop.readonly and not prop.collection:
                    value = self.test_value(s, prop.value_type, prop.name, imports)
                    inputs.append(f"viewModel.{prop.accessor}().set({value});")
        if navigation is not None:
            navigation_args = ", ".join(
                self.test_value(s, a.type, a.name, imports) for a in navigation.params
            )
        folder = s.frontend_package.replace(".", "/")
        self.add(
            f"frontend/src/test/java/{folder}/{s.view_model}Test.java",
            "frontend/ViewModelTest.java.j2",
            Owner.EXAMPLE,
            s=s,
            imports=_imports(imports, s.frontend_package),
            statics=sorted(statics),
            backend=backend,
            answer=answer,
            backend_args=backend_args,
            inputs=inputs,
            navigation=navigation,
            navigation_args=navigation_args,
        )

    def test_value(self, s: JScreen, jtype: JType, name: str, imports: set[str]) -> str:
        """A sample argument; an enum takes its first constant."""
        if jtype.enum:
            imports.add(f"{s.contract_package}.{jtype.enum}")
            return f"{jtype.enum}.values()[0]"
        return self.sample(jtype, name, imports)

    def mock_api(self, s: JScreen) -> None:
        p = self.p
        imports: set[str] = {f"{s.contract_package}.{s.api}"}
        answers: dict[str, str] = {}
        for a in s.actions:
            if not a.calls_backend:
                continue
            imports.update(
                {"java.util.concurrent.CompletionStage", f"{s.contract_package}.{a.request.name}"}
                if a.request
                else set()
            )
            if a.response:
                imports.add(f"{s.contract_package}.{a.response.name}")
                args = ", ".join(self.sample(f.type, f.name, imports) for f in a.response.fields)
                answers[a.method] = f"new {a.response.name}({args})"
            else:
                answers[a.method] = "null"
        load_answer = ""
        if s.load:
            imports.update(
                {"java.util.concurrent.CompletionStage", f"{s.contract_package}.{s.load.name}"}
            )
            sources = {
                spec.collection.source: spec
                for spec in s.screen.fields
                if spec.collection is not None and spec.collection.source
            }
            samples = ", ".join(
                self.sample_rows(s.name, sources[f.name], f.type, imports)
                if f.name in sources
                else self.sample(f.type, f.name, imports)
                for f in s.load.fields
            )
            load_answer = f"new {s.load.name}({samples})"
        states = []
        enum_toggles: dict[str, str] = {}
        bool_toggles: dict[str, bool] = {}
        for index, prop in enumerate(s.state_properties):  # rows: live below
            vt = prop.value_type
            walk = ""
            if prop.stream and vt.text in ("double", "float", "int", "long"):
                base = f"MockSupport.walk({prop.name}Random, {prop.name})"
                walk = {
                    "double": base,
                    "float": f"(float) {base}",
                    "int": f"(int) Math.round({base})",
                    "long": f"Math.round({base})",
                }[vt.text]
                imports.add("java.util.Random")
            if vt.enum:
                imports.add(f"{s.contract_package}.{vt.enum}")
                enum = next(e for e in s.enums if e.name == vt.enum)
                # the state the design shows, so the mock looks like the design
                shown = prop.field.default if prop.field.default in enum.values else enum.values[0]
                initial, emit = f"{vt.enum}.{shown}", True
                enum_toggles[prop.name] = vt.enum
            elif vt.text in ("double", "float", "int", "long"):
                zero = (
                    {"double": "50.0", "float": "50.0f", "int": "50", "long": "50L"}
                    if walk
                    else {"double": "0.0", "float": "0.0f", "int": "0", "long": "0L"}
                )
                initial, emit = zero[vt.text], True
            elif vt.text == "boolean":
                initial, emit = "true" if prop.field.default == "true" else "false", True
                bool_toggles[prop.name] = True
            elif vt.text == "String":
                initial, emit = '""', True
            else:
                imports.update(vt.imports)
                initial, emit = "null", False
            states.append(
                {
                    "prop": prop,
                    "initial": initial,
                    "emit_initial": emit,
                    "walk": walk,
                    "seed": 42 + index,
                }
            )
        lives = []
        for prop in s.live_properties:
            list_text = f"List<{prop.value_type.boxed}>"
            list_type = JType(list_text, list_text, prop.value_type.imports)
            imports.add(f"{p.contract}.ListChange")
            lives.append(
                {
                    "prop": prop,
                    # with a load the rows arrive there; else the first change brings them
                    "initial": not (prop.field.collection and prop.field.collection.source),
                    "rows": self.sample_list(prop.field, list_type, imports, indent=12),
                }
            )
        if s.listener:
            imports.update(
                {
                    "java.util.List",
                    "java.util.concurrent.CopyOnWriteArrayList",
                    "java.util.concurrent.ScheduledFuture",
                    f"{p.contract}.Subscription",
                    f"{s.contract_package}.{s.listener}",
                }
            )
        self.add(
            _java_path(p.mock, f"Mock{s.api}", "mock-backend"),
            "mock/MockApi.java.j2",
            s=s,
            imports=_imports(imports, p.mock),
            answers=answers,
            load_answer=load_answer,
            states=states,
            lives=lives,
            enum_toggles=enum_toggles,
            bool_toggles=bool_toggles,
            any_walk=any(st["walk"] for st in states) or bool(lives),
            tick_rate=MOCK_TICK_RATE,
            row_ticks=MOCK_TICK_RATE // 10,
        )

    def backend(self) -> None:
        p = self.p
        example = p.start
        self.add(
            _user_java_path(p.backend, "RealBackend", "backend"),
            "backend/RealBackend.java.j2",
            Owner.USER,
            example=example,
        )
        self.add_text(
            f"backend/src/main/generated-resources/META-INF/services/{p.contract}.Backend",
            f"# {GENERATED_NOTE}\n{p.backend}.RealBackend\n",
        )

    def app(self) -> None:
        p = self.p
        self.add(_java_path(p.app, "MainApp", "app"), "app/MainApp.java.j2")
        self.add(_java_path(p.app, "Launcher", "app"), "app/Launcher.java.j2")


def generate(
    design: ir.Design, diagnostics: Diagnostics
) -> tuple[list[OutputFile], list[fxml.Note], JProject]:
    """All files of the project, sorted by path. Raises GenerationError on name clashes."""
    project = javamodel.build(design, diagnostics)
    generator = _Generator(project, diagnostics)
    files = generator.run()
    paths = [f.path for f in files]
    duplicates = sorted({p for p in paths if paths.count(p) > 1})
    if duplicates:
        raise javamodel.GenerationError(f"aynı dosya iki kez üretildi: {', '.join(duplicates)}")
    return sorted(files, key=lambda f: f.path), generator.notes, project


def action_signature(s: JScreen, a: JAction) -> str:
    result = a.response.name if a.response else "Void"
    return f"CompletionStage<{result}> {a.method}({a.request.name if a.request else ''} request)"
