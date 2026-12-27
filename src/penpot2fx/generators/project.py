"""IR -> every file of the generated Maven project (SPEC 4)."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any, Final
from xml.sax.saxutils import escape

import jinja2

from penpot2fx import ir
from penpot2fx.analyzer.convert import fmt
from penpot2fx.diagnostics import Diagnostics
from penpot2fx.generators import fxml, javamodel
from penpot2fx.generators.files import GENERATED_NOTE, USER_NOTE, OutputFile, Owner
from penpot2fx.generators.javamodel import (
    JAction,
    JDataClass,
    JProject,
    JProperty,
    JScreen,
    JType,
    java_string,
)
from penpot2fx.naming import Role
from penpot2fx.versions import JAVA_RELEASE, MAVEN_PLUGINS, PROJECT_VERSION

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
        note = GENERATED_NOTE if owner is Owner.GENERATED else USER_NOTE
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
                self.add(
                    _java_path(s.contract_package, s.listener, "contract"),
                    "contract/Listener.java.j2",
                    s=s,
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
        bindings, handlers, imports = self.view_code(s)
        controls = [c for c in s.controls if c.control_class]
        self.add(
            _java_path(s.frontend_package, f"{s.name}ViewBase", "frontend"),
            "frontend/ViewBase.java.j2",
            s=s,
            controls=controls,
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
        if s.listener:
            names.add(f"{p.contract}.Subscription")
        if any(a.calls_backend for a in s.actions) or s.load:
            names.update(
                {
                    "javafx.beans.property.ReadOnlyBooleanProperty",
                    "javafx.beans.property.ReadOnlyBooleanWrapper",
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
                bindings.append(f"{n}.setItems(viewModel.get{javamodel.upper_first(n)}());")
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
            samples = ", ".join(self.sample(f.type, f.name, imports) for f in s.load.fields)
            load_answer = f"new {s.load.name}({samples})"
        states = []
        enum_toggles: dict[str, str] = {}
        bool_toggles: dict[str, bool] = {}
        for index, prop in enumerate(s.state_properties):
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
                initial, emit = f"{vt.enum}.{enum.values[0]}", True
                enum_toggles[prop.name] = vt.enum
            elif vt.text in ("double", "float", "int", "long"):
                zero = (
                    {"double": "50.0", "float": "50.0f", "int": "50", "long": "50L"}
                    if walk
                    else {"double": "0.0", "float": "0.0f", "int": "0", "long": "0L"}
                )
                initial, emit = zero[vt.text], True
            elif vt.text == "boolean":
                initial, emit = "false", True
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
            enum_toggles=enum_toggles,
            bool_toggles=bool_toggles,
            any_walk=any(st["walk"] for st in states),
            tick_rate=MOCK_TICK_RATE,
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
