"""Java-level names and types computed from the IR, in one place (ADR-008).

Templates and the FXML writer read only this model, so a name is decided once. Name
collisions in generated classes are reported here as errors instead of producing Java
that does not compile.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Final

from penpot2fx import ir
from penpot2fx.analyzer.convert import fmt
from penpot2fx.diagnostics import Diagnostics
from penpot2fx.identifiers import JAVA_KEYWORDS, ascii_fold, camel_case, kebab_case
from penpot2fx.javatypes import BUILTINS, CONTAINERS, PRIMITIVES, JavaType
from penpot2fx.naming import Role

# Simple names imported into screen classes; a screen class with the same name would clash.
RESERVED_SCREEN_NAMES: Final = frozenset({"Screen"})
# Members of ScreenViewModel and java.lang.Object that generated members must not hide.
RESERVED_VM_MEMBERS: Final = frozenset(
    {
        "api",
        "navigator",
        "ui",
        "scheduler",
        "errorMessage",
        "errorMessageProperty",
        "setErrorMessage",
        "isActive",
        "activate",
        "deactivate",
        "onActivated",
        "onDeactivated",
        "startFeeds",
        "stopFeeds",
        "call",
        "describe",
        "unwrap",
        "text",
        "getClass",
        "hashCode",
        "equals",
        "toString",
        "notify",
        "notifyAll",
        "wait",
        "clone",
        "finalize",
        "rows",
        "fill",
    }
)
RESERVED_VIEW_MEMBERS: Final = frozenset({"viewModel", "initialize", "onViewReady", "resources"})

CONTROL_CLASSES: Final[dict[Role, str]] = {
    Role.BUTTON: "Button",
    Role.LINK: "Hyperlink",
    Role.INPUT: "TextField",
    Role.TEXTAREA: "TextArea",
    Role.PASSWORD: "PasswordField",
    Role.CHECKBOX: "CheckBox",
    Role.TOGGLE: "ToggleButton",
    Role.RADIO: "RadioButton",
    Role.COMBO: "ComboBox",
    Role.LIST: "ListView",
    Role.TABLE: "TableView",
    Role.DATE: "DatePicker",
    Role.SLIDER: "Slider",
    Role.PROGRESS: "ProgressBar",
    Role.LABEL: "Label",
    Role.IMAGE: "ImageView",
    Role.SWITCH: "ToggleButton",
}
GENERIC_CONTROLS: Final = frozenset({"ComboBox", "ListView", "TableView"})

_PRIMITIVE_PROPERTY: Final = {
    "boolean": (
        "BooleanProperty",
        "SimpleBooleanProperty",
        "ReadOnlyBooleanProperty",
        "ReadOnlyBooleanWrapper",
        "false",
    ),
    "double": (
        "DoubleProperty",
        "SimpleDoubleProperty",
        "ReadOnlyDoubleProperty",
        "ReadOnlyDoubleWrapper",
        "0.0",
    ),
    "float": (
        "FloatProperty",
        "SimpleFloatProperty",
        "ReadOnlyFloatProperty",
        "ReadOnlyFloatWrapper",
        "0.0f",
    ),
    "int": (
        "IntegerProperty",
        "SimpleIntegerProperty",
        "ReadOnlyIntegerProperty",
        "ReadOnlyIntegerWrapper",
        "0",
    ),
    "long": (
        "LongProperty",
        "SimpleLongProperty",
        "ReadOnlyLongProperty",
        "ReadOnlyLongWrapper",
        "0L",
    ),
    "String": (
        "StringProperty",
        "SimpleStringProperty",
        "ReadOnlyStringProperty",
        "ReadOnlyStringWrapper",
        '""',
    ),
}


def anchor_class(node_id: str) -> str:
    """Style class of a node that an overlay is placed against (FXML and ViewModel agree)."""
    return "p2fx-anchor-" + hashlib.sha256(node_id.encode("utf-8")).hexdigest()[:12]


def selection_name(collection: str) -> str:
    """ViewModel property of the selected item of a combo, list or table."""
    return f"{collection}Selection"


def column_field(collection: str, column: ir.Column) -> str:
    """fx:id of a table column."""
    return f"{collection}{upper_first(column.field) or 'Item'}Column"


def overlay_expression(overlay: ir.OverlayPlacement) -> str:
    """Java for the overlay's placement: Overlay.at(...) with its options."""
    position = overlay.position.upper().replace("-", "_")
    anchor = java_string(anchor_class(overlay.anchor)) if overlay.anchor else "null"
    text = f"Overlay.at(Overlay.Position.{position}, {anchor}, {fmt(overlay.x)}, {fmt(overlay.y)})"
    if overlay.dimmed:
        text += ".dimmed()"
    if overlay.close_outside:
        text += ".closeOnClickOutside()"
    return text


class GenerationError(Exception):
    """Raised when the design cannot be turned into compiling Java; details are in diagnostics."""


def upper_first(name: str) -> str:
    return name[:1].upper() + name[1:]


def package_segment(name: str) -> str:
    """Java package segment for a screen: 'ControlPanel' -> 'controlpanel'."""
    text = "".join(c for c in ascii_fold(name) if c.isalnum()).lower() or "screen"
    if text[0].isdigit():
        text = "s" + text
    return text + "_" if text in JAVA_KEYWORDS else text


def java_string(text: str) -> str:
    """A Java string literal (ASCII only, so source encoding never matters)."""
    out = ['"']
    for char in text:
        code = ord(char)
        if char in '"\\':
            out.append("\\" + char)
        elif char == "\n":
            out.append("\\n")
        elif char == "\r":
            out.append("\\r")
        elif char == "\t":
            out.append("\\t")
        elif code < 0x20 or code > 0x7E:
            if code > 0xFFFF:
                encoded = char.encode("utf-16-be")
                out.extend(f"\\u{int.from_bytes(encoded[i : i + 2]):04x}" for i in (0, 2))
            else:
                out.append(f"\\u{code:04x}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


@dataclass(frozen=True, slots=True)
class JType:
    """A Java type as written in a given package, with what it needs imported."""

    text: str
    boxed: str
    imports: tuple[str, ...] = ()
    primitive: bool = False
    enum: str | None = None

    @property
    def getter_prefix(self) -> str:
        return "is" if self.text == "boolean" else "get"


@dataclass(frozen=True, slots=True)
class JField:
    """A field of a generated data class (request, response, shared type)."""

    name: str
    type: JType
    sensitive: bool = False

    @property
    def getter(self) -> str:
        return f"{self.type.getter_prefix}{upper_first(self.name)}"


@dataclass(frozen=True, slots=True)
class JDataClass:
    name: str
    package: str
    fields: tuple[JField, ...]
    doc: str

    @property
    def imports(self) -> tuple[str, ...]:
        found = {imp for f in self.fields for imp in f.type.imports}
        return tuple(sorted(i for i in found if i.rsplit(".", 1)[0] != self.package))


@dataclass(frozen=True, slots=True)
class JEnum:
    name: str
    package: str
    values: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class JProperty:
    """A ViewModel property."""

    name: str
    field: ir.FieldSpec
    declared: str  # type of the accessor: StringProperty, ReadOnlyDoubleProperty, ...
    impl: str  # SimpleStringProperty, ReadOnlyDoubleWrapper, ObservableList ...
    value_type: JType
    initial: str  # Java expression
    readonly: bool = False
    collection: bool = False
    stream: bool = False
    listener_method: str | None = None
    max_rate: int = 30
    selection_of: str | None = None  # the selected item of this collection property

    @property
    def accessor(self) -> str:
        return f"{self.name}Property"

    @property
    def feed(self) -> str:
        return f"{self.name}Feed"


@dataclass(frozen=True, slots=True)
class JRequestArg:
    name: str
    type: JType
    expression: str  # how the ViewModel obtains the value


@dataclass(frozen=True, slots=True)
class JAction:
    method: str
    kind: ir.ActionKind
    node_java_name: str
    role: Role | None
    request: JDataClass | None
    response: JDataClass | None
    args: tuple[JRequestArg, ...]  # constructor arguments of the request, in order
    params: tuple[JRequestArg, ...]  # parameters of the public ViewModel method
    navigation: str | None  # Java statement for navigation actions
    on_success: str | None  # Java statement after a successful backend call
    state_target: str | None = None  # status / switch: the state property it changes

    @property
    def running(self) -> str:
        return f"{self.method}Running"

    @property
    def can_hook(self) -> str:
        return f"can{upper_first(self.method)}"

    @property
    def success_hook(self) -> str:
        return f"on{upper_first(self.method)}Success"

    @property
    def failure_hook(self) -> str:
        return f"on{upper_first(self.method)}Failure"

    @property
    def local_hook(self) -> str:
        return f"on{upper_first(self.method)}"

    @property
    def handler(self) -> str:
        """FXML onAction handler in the ViewBase."""
        return f"on{upper_first(self.node_java_name)}Action"

    @property
    def calls_backend(self) -> bool:
        return self.kind in (ir.ActionKind.BACKEND, ir.ActionKind.COMMAND)

    @property
    def params_decl(self) -> str:
        return ", ".join(f"{p.type.text} {p.name}" for p in self.params)

    @property
    def params_call(self) -> str:
        return ", ".join(p.name for p in self.params)


@dataclass(frozen=True, slots=True)
class JControl:
    """A node with a role, as a @FXML field of the ViewBase."""

    node: ir.Node
    role: Role
    java_name: str
    control_class: str  # Button, TextField, ...; '' for containers (form, include)
    generic: str = ""  # '<String>' for ComboBox, ...
    clickable: bool = False


@dataclass
class JScreen:
    screen: ir.Screen
    name: str
    segment: str
    contract_package: str
    frontend_package: str
    backend_method: str
    css_name: str
    api: str
    listener: str | None
    enums: list[JEnum] = field(default_factory=list)
    data_classes: list[JDataClass] = field(default_factory=list)
    properties: list[JProperty] = field(default_factory=list)
    actions: list[JAction] = field(default_factory=list)
    controls: list[JControl] = field(default_factory=list)
    load: JDataClass | None = None
    radio_groups: dict[str, list[JControl]] = field(default_factory=dict)
    # collection property -> getter of the load response that fills it
    load_fills: list[tuple[str, str]] = field(default_factory=list)

    @property
    def view_model(self) -> str:
        return f"{self.name}ViewModel"

    @property
    def view(self) -> str:
        return f"{self.name}View"

    @property
    def fxml(self) -> str:
        return f"{self.name}View.fxml"

    @property
    def constant(self) -> str:
        return self.screen.constant

    @property
    def part(self) -> bool:
        return self.screen.part

    @property
    def part_field(self) -> str:
        """ViewFactory's field for a part's shared ViewModel."""
        return f"{self.name[:1].lower()}{self.name[1:]}Part"

    @property
    def state_properties(self) -> list[JProperty]:
        """Values the backend pushes (ADR-005)."""
        return [p for p in self.properties if p.listener_method and not p.collection]

    @property
    def live_properties(self) -> list[JProperty]:
        """Lists and tables whose rows the backend changes (ADR-014)."""
        return [p for p in self.properties if p.listener_method and p.collection]

    @property
    def listener_properties(self) -> list[JProperty]:
        return [p for p in self.properties if p.listener_method]

    @property
    def stream_properties(self) -> list[JProperty]:
        return [p for p in self.properties if p.stream]

    def property(self, name: str) -> JProperty | None:
        return next((p for p in self.properties if p.name == name), None)

    def contract_imports(self) -> list[str]:
        """Contract classes a ViewModelBase imports."""
        names = [self.api, *([self.listener] if self.listener else [])]
        names += [e.name for e in self.enums]
        names += [d.name for d in self.data_classes]
        if self.load:
            names.append(self.load.name)
        return sorted(f"{self.contract_package}.{n}" for n in set(names))


@dataclass
class JProject:
    design: ir.Design
    package: str
    contract: str
    frontend: str
    mock: str
    backend: str
    app: str
    screens: list[JScreen]
    types: list[JDataClass]

    @property
    def start(self) -> JScreen:
        return next(s for s in self.screens if s.name == self.design.project.start_screen)

    def screen(self, name: str) -> JScreen | None:
        return next((s for s in self.screens if s.name == name), None)

    @property
    def navigable(self) -> list[JScreen]:
        """Screens and dialogs: the Screen enum. Include parts are shown inside them."""
        return [s for s in self.screens if not s.screen.part]

    @property
    def parts(self) -> list[JScreen]:
        return [s for s in self.screens if s.screen.part]


class _Builder:
    def __init__(self, design: ir.Design, diagnostics: Diagnostics) -> None:
        self.design = design
        self.diagnostics = diagnostics
        base = design.project.package
        self.package = base
        self.contract = f"{base}.contract"
        self.user_types = {t.name for t in design.types}

    def error(self, message: str, hint: str = "") -> None:
        self.diagnostics.error("java-name", message, hint=hint)

    # -- types ---------------------------------------------------------------------------

    def jtype(self, jt: JavaType, enum_name: str | None = None) -> JType:
        if jt.is_enum:
            if enum_name is None:
                raise GenerationError("enum without a name")
            return JType(enum_name, enum_name, enum=enum_name)
        if jt.is_primitive:
            return JType(jt.name, PRIMITIVES[jt.name], primitive=True)
        imports: set[str] = set()
        if jt.user:
            imports.add(f"{self.contract}.{jt.name}")
        elif BUILTINS.get(jt.name):
            imports.add(str(BUILTINS[jt.name]))
        if jt.name in CONTAINERS:
            imports.add(CONTAINERS[jt.name][1])
        args = [self.jtype(a) for a in jt.args]
        for arg in args:
            imports.update(arg.imports)
        text = jt.name if not args else f"{jt.name}<{', '.join(a.boxed for a in args)}>"
        return JType(text, text, tuple(sorted(imports)))

    def data_class(
        self, name: str, package: str, fields: tuple[ir.DataField, ...], doc: str
    ) -> JDataClass:
        return JDataClass(
            name,
            package,
            tuple(JField(f.name, self.jtype(f.type), f.sensitive) for f in fields),
            doc,
        )

    # -- screens -------------------------------------------------------------------------

    def screen(self, screen: ir.Screen) -> JScreen:
        name = screen.name
        segment = package_segment(name)
        js = JScreen(
            screen=screen,
            name=name,
            segment=segment,
            contract_package=f"{self.contract}.{segment}",
            frontend_package=f"{self.package}.frontend.{segment}",
            backend_method=name[:1].lower() + name[1:],
            css_name=kebab_case(name, fallback="screen"),
            api=f"{name}Api",
            listener=None,
        )
        if name in RESERVED_SCREEN_NAMES:
            self.error(
                f"'{name}' ekran adı üretilen sınıflarla çakışıyor", "ekranı yeniden adlandırın"
            )
        if js.backend_method in ("id", "getClass", "hashCode", "toString"):
            self.error(f"'{name}' ekran adı Backend arayüzündeki bir metotla çakışıyor")
        self._properties(js)
        if js.listener_properties:
            js.listener = f"{name}Listener"
        self._controls(js)
        self._actions(js)
        if screen.load:
            js.load = self.data_class(
                f"{name}LoadResponse",
                js.contract_package,
                screen.load,
                f"Answer of {js.api}.load().",
            )
            getters = {f.name: f.getter for f in js.load.fields}
            for spec in screen.fields:
                source = spec.collection.source if spec.collection else None
                if source in getters:
                    js.load_fills.append((spec.java_name, getters[source]))
        self._check_screen(js)
        return js

    def _enum_name(self, field_name: str) -> str:
        base = upper_first(field_name)
        return base if base.endswith(("State", "Status")) else f"{base}State"

    def _properties(self, js: JScreen) -> None:
        for spec in js.screen.fields:
            if spec.kind is ir.FieldKind.STATE:
                js.properties.append(self._state_property(js, spec))
                continue
            if spec.kind is ir.FieldKind.COLLECTION:
                item = self.jtype(spec.type or JavaType("String"))
                fixed = spec.collection.samples if spec.collection and spec.collection.fixed else ()
                items = ", ".join(java_string(s[0]) for s in fixed)
                live = bool(spec.collection and spec.collection.live)
                js.properties.append(
                    JProperty(
                        spec.java_name,
                        spec,
                        f"ObservableList<{item.boxed}>",
                        "ObservableList",
                        item,
                        f"FXCollections.observableArrayList({items})",
                        collection=True,
                        listener_method=f"on{upper_first(spec.java_name)}" if live else None,
                        max_rate=spec.collection.max_rate if spec.collection else 30,
                    )
                )
                js.properties.append(
                    JProperty(
                        selection_name(spec.java_name),
                        spec,
                        f"ObjectProperty<{item.boxed}>",
                        "SimpleObjectProperty<>",
                        item,
                        java_string(spec.collection.selected)
                        if spec.collection and spec.collection.selected
                        else "null",
                        selection_of=spec.java_name,
                    )
                )
                continue
            value = {
                ir.FieldKind.STRING: JType("String", "String"),
                ir.FieldKind.SELECTION: JType("String", "String"),
                ir.FieldKind.BOOLEAN: JType("boolean", "Boolean", primitive=True),
                ir.FieldKind.DOUBLE: JType("double", "Double", primitive=True),
                ir.FieldKind.INTEGER: JType("int", "Integer", primitive=True),
                ir.FieldKind.DATE: JType("LocalDate", "LocalDate", ("java.time.LocalDate",)),
                ir.FieldKind.URI: JType("URI", "URI", ("java.net.URI",)),
            }[spec.kind]
            if value.text in _PRIMITIVE_PROPERTY:
                declared, impl, _, _, zero = _PRIMITIVE_PROPERTY[value.text]
                initial = zero
                if spec.role is Role.LABEL and value.text == "String":
                    initial = f"text({java_string(label_key(js, spec.java_name))})"
                elif spec.role is Role.LABEL:
                    # a formatted number or flag starts at the design's example value
                    initial = spec.default or zero
                elif spec.kind is ir.FieldKind.BOOLEAN and spec.default == "true":
                    initial = "true"  # the design shows it checked
                elif spec.kind is ir.FieldKind.DOUBLE and spec.default not in ("", "0"):
                    initial = spec.default
            else:
                declared, impl = f"ObjectProperty<{value.boxed}>", "SimpleObjectProperty<>"
                initial = "null"
            js.properties.append(JProperty(spec.java_name, spec, declared, impl, value, initial))

    def _state_property(self, js: JScreen, spec: ir.FieldSpec) -> JProperty:
        jt = spec.type or JavaType("String")
        enum_name = None
        if jt.is_enum:
            enum_name = self._enum_name(spec.java_name)
            js.enums.append(JEnum(enum_name, js.contract_package, jt.enum_values))
        value = self.jtype(jt, enum_name)
        if value.text in _PRIMITIVE_PROPERTY:
            _, _, declared, impl, initial = _PRIMITIVE_PROPERTY[value.text]
        else:
            declared = f"ReadOnlyObjectProperty<{value.boxed}>"
            impl, initial = "ReadOnlyObjectWrapper<>", "null"
        return JProperty(
            spec.java_name,
            spec,
            declared,
            impl,
            value,
            initial,
            readonly=True,
            stream=spec.update == "stream",
            listener_method=f"on{upper_first(spec.java_name)}",
            max_rate=spec.max_rate or 30,
        )

    def _controls(self, js: JScreen) -> None:
        clickable = {node_id for a in js.screen.actions for node_id in a.node_ids}
        # a list's or table's rows are drawn from the design, not controls of the screen
        in_rows = {
            inner.id
            for node in js.screen.root.walk()
            if node.role in (Role.LIST, Role.TABLE)
            for inner in node.walk()[1:]
        }
        for node in js.screen.root.walk():
            if node is js.screen.root or node.role is None or node.java_name is None:
                continue
            if node.id in in_rows:
                continue
            role = node.role
            control_class = CONTROL_CLASSES.get(role, "")
            if role is Role.STATUS:
                control_class = "Button" if node.id in clickable else "Label"
            generic = ""
            if control_class in GENERIC_CONTROLS:
                prop = js.property(node.java_name)
                generic = f"<{prop.value_type.boxed}>" if prop else "<String>"
            control = JControl(
                node, role, node.java_name, control_class, generic, node.id in clickable
            )
            js.controls.append(control)
            if role is Role.RADIO:
                group = dict(node.flags).get("group", "selection")
                js.radio_groups.setdefault(camel_case(group), []).append(control)

    def _target(self, screen_name: str | None) -> str | None:
        if screen_name is None:
            return None
        target = self.design.screen(screen_name)
        return target.constant if target else None

    def _actions(self, js: JScreen) -> None:
        nodes = {n.id: n for n in js.screen.root.walk()}
        for action in js.screen.actions:
            node = nodes[action.node_ids[0]]
            role = node.role
            ident = node.java_name or action.java_name
            request = response = None
            args: tuple[JRequestArg, ...] = ()
            params: tuple[JRequestArg, ...] = ()
            navigation = on_success = state_target = None
            if action.kind is ir.ActionKind.NAVIGATION and action.navigation is not None:
                navigation = self._navigation_statement(action.navigation)
            if action.kind in (ir.ActionKind.BACKEND, ir.ActionKind.COMMAND):
                cls = upper_first(action.java_name)
                request = self.data_class(
                    f"{cls}Request",
                    js.contract_package,
                    action.request,
                    f"Request of {js.api}.{action.java_name}().",
                )
                if action.kind is ir.ActionKind.BACKEND:
                    response = self.data_class(
                        f"{cls}Response",
                        js.contract_package,
                        action.response,
                        f"Answer of {js.api}.{action.java_name}().",
                    )
                if role is Role.SWITCH:
                    state = js.property(ident)
                    value_type = (
                        state.value_type if state else JType("boolean", "Boolean", primitive=True)
                    )
                    request = JDataClass(
                        request.name, request.package, (JField("value", value_type),), request.doc
                    )
                    params = (JRequestArg("value", value_type, "value"),)
                    args = params
                    state_target = ident
                else:
                    args = tuple(self._request_arg(js, f) for f in request.fields)
                    if role is Role.STATUS:
                        state_target = ident
                target = self._target(action.on_success)
                if target is not None:
                    on_success = self._goto(target)
            js.actions.append(
                JAction(
                    method=action.java_name,
                    kind=action.kind,
                    node_java_name=ident,
                    role=role,
                    request=request,
                    response=response,
                    args=args,
                    params=params,
                    navigation=navigation,
                    on_success=on_success,
                    state_target=state_target,
                )
            )
            js.data_classes += [c for c in (request, response) if c is not None]

    def _request_arg(self, js: JScreen, field_: JField) -> JRequestArg:
        prop = js.property(field_.name)
        if prop is None:  # analyzer guarantees request fields are screen inputs
            raise GenerationError(f"{js.name}: request field {field_.name} has no property")
        if prop.collection:  # a combo: its selected item
            return JRequestArg(field_.name, field_.type, f"{selection_name(field_.name)}.get()")
        return JRequestArg(field_.name, field_.type, f"{field_.name}.get()")

    def _goto(self, constant: str) -> str:
        return f"navigator.goTo(Screen.{constant});"

    def _navigation_statement(self, nav: ir.Navigation) -> str:
        target = self._target(nav.target)
        if nav.kind is ir.NavigationKind.GO_TO and target:
            return f"navigator.goTo(Screen.{target});"
        if nav.kind in (ir.NavigationKind.OPEN_DIALOG, ir.NavigationKind.TOGGLE_DIALOG) and target:
            method = "openDialog" if nav.kind is ir.NavigationKind.OPEN_DIALOG else "toggleDialog"
            if nav.overlay is None:
                return f"navigator.{method}(Screen.{target});"
            return f"navigator.{method}(Screen.{target}, {overlay_expression(nav.overlay)});"
        if nav.kind is ir.NavigationKind.CLOSE_DIALOG:
            return (
                f"navigator.closeDialog(Screen.{target});" if target else "navigator.closeDialog();"
            )
        if nav.kind is ir.NavigationKind.OPEN_URL:
            return f"navigator.openUrl({java_string(nav.url or '')});"
        return "navigator.back();"

    # -- checks --------------------------------------------------------------------------

    def _check_screen(self, js: JScreen) -> None:
        members: dict[str, str] = {}

        def claim(member: str, owner: str, reserved: frozenset[str], cls: str) -> None:
            if member in reserved:
                self.error(
                    f"{cls}: '{member}' adı üretilen sınıfın kendi üyesiyle çakışıyor ({owner})",
                    "kimliği değiştirin",
                )
            elif member in members and members[member] != owner:
                self.error(
                    f"{cls}: '{member}' adı iki kez üretilecek: {members[member]} ve {owner}",
                    "kimliklerden birini değiştirin",
                )
            members.setdefault(member, owner)

        vm = f"{js.name}ViewModelBase"
        api_members = {"subscribe": "canlı değer aboneliği", "load": "ekran yükleme"}
        if js.load:
            for member in (
                "load",
                "loadRunning",
                "loadRunningProperty",
                "loadError",
                "loadErrorProperty",
                "reload",
                "startLoad",
                "failLoad",
                "onLoad",
                "onLoadFailure",
            ):
                claim(member, "ekran yükleme (load)", frozenset(), vm)
        for action in js.actions:
            if action.calls_backend and action.method in api_members:
                self.error(
                    f"{js.api}: '{action.method}' eylemi API'deki "
                    f"{api_members[action.method]} metoduyla çakışıyor",
                    "eylemin kimliğini değiştirin",
                )
        for prop in js.properties:
            claim(prop.name, f"alan '{prop.name}'", RESERVED_VM_MEMBERS, vm)
            claim(prop.accessor, f"alan '{prop.name}'", RESERVED_VM_MEMBERS, vm)
            if prop.stream or (prop.collection and prop.listener_method):
                claim(prop.feed, f"alan '{prop.name}'", RESERVED_VM_MEMBERS, vm)
        for action in js.actions:
            owner = f"eylem '{action.method}'"
            claim(action.method, owner, RESERVED_VM_MEMBERS, vm)
            claim(action.can_hook, owner, RESERVED_VM_MEMBERS, vm)
            if action.calls_backend:
                for member in (
                    action.running,
                    f"{action.running}Property",
                    action.success_hook,
                    action.failure_hook,
                ):
                    claim(member, owner, RESERVED_VM_MEMBERS, vm)
            elif action.kind is ir.ActionKind.LOCAL:
                claim(action.local_hook, owner, RESERVED_VM_MEMBERS, vm)
        view_members: dict[str, str] = {}
        for control in js.controls:
            if control.java_name in RESERVED_VIEW_MEMBERS:
                self.error(
                    f"{js.name}ViewBase: '{control.java_name}' kimliği ayrılmış",
                    "kimliği değiştirin",
                )
            view_members[control.java_name] = control.role.value
        classes: dict[str, str] = {js.api: "API", f"{js.name}ViewModel": "", f"{js.name}View": ""}
        if js.listener:
            classes[js.listener] = "listener"
        generated = [e.name for e in js.enums] + [d.name for d in js.data_classes]
        if js.load:
            generated.append(js.load.name)
        for name in generated:
            if name in classes:
                self.error(
                    f"{js.contract_package}: '{name}' sınıfı iki kez üretilecek",
                    "eylem ya da alan kimliklerinden birini değiştirin",
                )
            classes[name] = "data"
            if name in self.user_types:
                self.error(
                    f"'{name}' hem types altında hem üretilen bir sınıf adı",
                    "types altındaki adı değiştirin",
                )


def label_key(js: JScreen, java_name: str) -> str:
    return f"{js.css_name}.{java_name}.text"


def build(design: ir.Design, diagnostics: Diagnostics) -> JProject:
    builder = _Builder(design, diagnostics)
    base = design.project.package
    types = [
        builder.data_class(t.name, f"{base}.contract", t.fields, "Shared data type from p2fx.yaml.")
        for t in design.types
    ]
    screens = [builder.screen(s) for s in design.screens]
    seen: dict[str, str] = defaultdict(str)
    for js in screens:
        if js.segment in seen:
            builder.error(
                f"'{js.name}' ve '{seen[js.segment]}' ekranları aynı Java paketine "
                f"düşüyor ({js.segment})",
                "ekranlardan birini yeniden adlandırın",
            )
        seen[js.segment] = js.name
    if diagnostics.has_errors:
        raise GenerationError("Java adları çakışıyor")
    return JProject(
        design=design,
        package=base,
        contract=f"{base}.contract",
        frontend=f"{base}.frontend",
        mock=f"{base}.mock",
        backend=f"{base}.backend",
        app=f"{base}.app",
        screens=screens,
        types=types,
    )


def exported_names(js: JScreen) -> set[str]:
    """Generated identifiers of a screen that hand-written code may use.

    SPEC 6: when one disappears, the report lists the hand-written lines that use it.
    """
    names = {
        js.api,
        f"{js.view_model}Base",
        f"{js.view}Base",
        js.backend_method,
        js.constant,
        f"Mock{js.name}Api",
    }
    if js.listener:
        names.add(js.listener)
    names.update(e.name for e in js.enums)
    for data in [*js.data_classes, *([js.load] if js.load else [])]:
        names.add(data.name)
        names.update(f.getter for f in data.fields)
    for prop in js.properties:
        names |= {prop.name, prop.accessor}
        if prop.listener_method:
            names.add(prop.listener_method)
        if prop.stream:
            names.add(prop.feed)
    for action in js.actions:
        names |= {action.method, action.can_hook}
        if action.calls_backend:
            names |= {
                action.running,
                f"{action.running}Property",
                action.success_hook,
                action.failure_hook,
            }
        elif action.kind is ir.ActionKind.LOCAL:
            names.add(action.local_hook)
    names.update(c.java_name for c in js.controls)
    return names
