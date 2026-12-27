"""`p2fx.yaml`: what the design cannot express (SPEC 3.3, ADR-005).

The file belongs to the user. Unknown keys, wrong types and duplicate keys are errors
with a line number; references to screens and ids are checked by the analyzer, which
asks `ConfigFile.line_of` for the line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, ValidationError, field_validator

from penpot2fx.errors import P2fxError
from penpot2fx.naming import Role
from penpot2fx.versions import JAVAFX_DEFAULT

CONFIG_NAME: Final = "p2fx.yaml"
_JAVA_PACKAGE_RE: Final = re.compile(r"[a-z_][a-z0-9_]*(\.[a-z_][a-z0-9_]*)*")
_ARTIFACT_RE: Final = re.compile(r"[A-Za-z0-9_.-]+")

Path_ = tuple[str | int, ...]


class ConfigError(P2fxError):
    """An error in p2fx.yaml; the message carries `p2fx.yaml:<line>`."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProjectConfig(_Strict):
    groupId: str = "com.example"
    artifactId: str = "myapp"
    package: str = "com.example.myapp"
    name: str | None = None
    javafxVersion: str = JAVAFX_DEFAULT
    javafxSdk: str | None = None
    startScreen: str | None = None

    @field_validator("groupId", "package")
    @classmethod
    def _java_package(cls, value: str) -> str:
        if not _JAVA_PACKAGE_RE.fullmatch(value):
            raise ValueError(f"geçerli bir Java paket adı değil: {value!r}")
        return value

    @field_validator("artifactId")
    @classmethod
    def _artifact(cls, value: str) -> str:
        if not _ARTIFACT_RE.fullmatch(value):
            raise ValueError(f"geçerli bir Maven artifactId değil: {value!r}")
        return value


class ActionConfig(_Strict):
    kind: Literal["backend", "local", "navigation", "command"] = "backend"
    request: list[str] | None = None
    response: dict[str, str] = Field(default_factory=dict)
    onSuccess: str | None = None


class LoadConfig(_Strict):
    response: dict[str, str] = Field(default_factory=dict)


class CollectionConfig(_Strict):
    """A combo, list or table (ADR-014). Without `item` a row type is made from the design."""

    item: str | None = None
    source: str | None = None  # load response field that fills it
    options: list[str] | None = None  # combo: fixed items, no backend
    update: Literal["load", "live"] = "load"  # live: the backend also pushes changes
    maxRate: PositiveInt = 30


class StateConfig(_Strict):
    """A value the backend pushes to the screen (ADR-005)."""

    type: str
    update: Literal["event", "stream"] = "event"
    maxRate: PositiveInt = 30


class ScreenConfig(_Strict):
    actions: dict[str, ActionConfig] = Field(default_factory=dict)
    load: LoadConfig | None = None
    collections: dict[str, CollectionConfig] = Field(default_factory=dict)
    state: dict[str, StateConfig] = Field(default_factory=dict)
    # a dialog in a window of its own instead of over the screen (ADR-013)
    window: Literal["modal", "modeless"] | None = None


class OverrideConfig(_Strict):
    role: Role
    id: str
    flags: dict[str, str] = Field(default_factory=dict)


class Config(_Strict):
    project: ProjectConfig = Field(default_factory=ProjectConfig)
    fonts: dict[str, str] = Field(default_factory=dict)
    types: dict[str, dict[str, str]] = Field(default_factory=dict)
    screens: dict[str, ScreenConfig] = Field(default_factory=dict)
    overrides: dict[str, OverrideConfig] = Field(default_factory=dict)


@dataclass
class ConfigFile:
    config: Config
    path: Path | None = None
    lines: dict[Path_, int] = field(default_factory=dict)

    def line_of(self, *path: str | int) -> int | None:
        """Line of the deepest known prefix of `path` (1-based), None without a file."""
        for end in range(len(path), 0, -1):
            line = self.lines.get(tuple(path[:end]))
            if line is not None:
                return line
        return None

    def where(self, *path: str | int) -> str:
        name = self.path.name if self.path else CONFIG_NAME
        line = self.line_of(*path)
        return f"{name}:{line}" if line else name


# --- YAML with line numbers ---------------------------------------------------------


_PLAIN_TAGS: Final = frozenset(
    "tag:yaml.org,2002:" + t for t in ("map", "seq", "str", "int", "float", "bool", "null")
)


def _construct(
    node: yaml.Node, path: Path_, lines: dict[Path_, int], loader: yaml.SafeLoader
) -> Any:
    lines.setdefault(path, node.start_mark.line + 1)
    if node.tag not in _PLAIN_TAGS:
        raise ConfigError(
            f"{CONFIG_NAME}:{node.start_mark.line + 1}: desteklenmeyen YAML etiketi '{node.tag}'"
        )
    if isinstance(node, yaml.MappingNode):
        out: dict[Any, Any] = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=True)
            if isinstance(key, int | float | bool) or key is None:
                key = str(key)
            if not isinstance(key, str):
                raise ConfigError(
                    f"{CONFIG_NAME}:{key_node.start_mark.line + 1}: anahtar metin olmalı"
                )
            if key in out:
                raise ConfigError(
                    f"{CONFIG_NAME}:{key_node.start_mark.line + 1}: '{key}' anahtarı iki kez "
                    "yazılmış"
                )
            child = (*path, key)
            lines[child] = key_node.start_mark.line + 1
            out[key] = _construct(value_node, child, lines, loader)
        return out
    if isinstance(node, yaml.SequenceNode):
        return [_construct(item, (*path, i), lines, loader) for i, item in enumerate(node.value)]
    return loader.construct_object(node, deep=True)


def _turkish_error(error: Any) -> str:
    kind = error.get("type", "")
    loc = error.get("loc", ())
    if kind == "extra_forbidden":
        return f"bilinmeyen anahtar '{loc[-1]}'"
    if kind == "missing":
        return f"zorunlu alan eksik: '{loc[-1]}'"
    if kind == "literal_error":
        expected = error.get("ctx", {}).get("expected", "")
        return f"geçersiz değer {error.get('input')!r}; beklenen: {expected}"
    if kind == "enum":
        expected = error.get("ctx", {}).get("expected", "")
        return f"bilinmeyen rol {error.get('input')!r}; geçerli roller: {expected}"
    if kind.endswith("_type") or kind.endswith("_parsing"):
        return f"tip hatalı ({error.get('msg')}): {error.get('input')!r}"
    message = str(error.get("msg", "geçersiz değer"))
    return message.removeprefix("Value error, ")


def parse_config(text: str, path: Path | None = None) -> ConfigFile:
    name = path.name if path else CONFIG_NAME
    lines: dict[Path_, int] = {}
    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        where = f"{name}:{mark.line + 1}" if mark else name
        raise ConfigError(f"{where}: YAML okunamadı: {getattr(exc, 'problem', exc)}") from None
    if node is None:
        return ConfigFile(Config(), path, {})
    loader = yaml.SafeLoader("")
    try:
        data = _construct(node, (), lines, loader)
    except ConfigError as exc:
        raise ConfigError(str(exc).replace(CONFIG_NAME, name, 1)) from None
    finally:
        loader.dispose()
    if not isinstance(data, dict):
        raise ConfigError(f"{name}:1: en üst düzey bir eşleme (anahtar: değer) olmalı")
    try:
        config = Config.model_validate(data)
    except ValidationError as exc:
        file = ConfigFile(Config(), path, lines)
        messages = [
            f"{file.where(*err['loc'])}: {'.'.join(str(p) for p in err['loc'])}: "
            f"{_turkish_error(err)}"
            for err in exc.errors()
        ]
        raise ConfigError("p2fx.yaml hatalı:\n  " + "\n  ".join(messages)) from None
    return ConfigFile(config, path, lines)


def load_config(path: Path | None) -> ConfigFile:
    """Load `path`; a missing file means defaults."""
    if path is None or not path.exists():
        return ConfigFile(Config(), path, {})
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ConfigError(f"{path.name} UTF-8 değil") from None
    return parse_config(text, path)
