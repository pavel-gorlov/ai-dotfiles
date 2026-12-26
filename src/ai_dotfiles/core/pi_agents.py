"""Resolve a closed set of Pi roles from one scope's selected catalog sources."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import yaml  # type: ignore[import-untyped]

from ai_dotfiles.core.elements import Element, ElementType, resolve_source_path
from ai_dotfiles.core.errors import SourceError

PI_AGENT_VERSION = 1
_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*")
_FIELDS = {"name", "description", "skills", "tools", "model", "color"}
_TOOLS = {"read", "write", "edit", "bash", "grep", "find", "ls", "ai_dotfiles_agent"}


@dataclass(frozen=True)
class PiSkill:
    name: str
    root: str
    text: str
    sha256: str


@dataclass(frozen=True)
class PiRole:
    name: str
    description: str
    prompt: str
    sha256: str
    tools: tuple[str, ...] | None
    skills: tuple[PiSkill, ...]


def _sources(elements: Iterable[Element], catalog: Path) -> Iterator[Path]:
    from ai_dotfiles.core.pi_install import _source_dir

    for element in elements:
        if element.type is ElementType.AGENT:
            path = resolve_source_path(element, catalog)
            _source_dir(catalog, path.parent)
            yield path
        elif element.type is ElementType.DOMAIN:
            agents = resolve_source_path(element, catalog) / "agents"
            if _source_dir(catalog, agents, optional=True):
                for entry in sorted(agents.iterdir()):
                    if (
                        entry.suffix == ".md"
                        and not entry.name.startswith(".")
                        and entry.name != "README.md"
                    ):
                        yield entry


def _read(path: Path) -> bytes:
    from ai_dotfiles.core.pi_install import _snapshot

    data = _snapshot(path, read_file=True).content
    if not isinstance(data, bytes):
        raise SourceError(f"Pi requires a regular source file at {path}")
    return data


def _metadata(text: str) -> tuple[dict[str, object], str]:
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("expected YAML frontmatter")
    end = lines.index("---", 1)
    document = yaml.compose("\n".join(lines[1:end]), Loader=yaml.SafeLoader)
    if (
        not isinstance(document, yaml.MappingNode)
        or document.tag != "tag:yaml.org,2002:map"
    ):
        raise ValueError("expected a mapping")
    fields: dict[str, object] = {}
    for key, value in document.value:
        if not isinstance(key, yaml.ScalarNode) or key.value not in _FIELDS:
            raise ValueError(f"unsupported agent field {key.value!r}")
        if key.value in fields:
            raise ValueError(f"duplicate field {key.value}")
        if (
            isinstance(value, yaml.SequenceNode)
            and value.tag == "tag:yaml.org,2002:seq"
            and key.value in {"skills", "tools"}
        ):
            fields[key.value] = [_string(item) for item in value.value]
        else:
            fields[key.value] = _string(value)
    prompt = "\n".join(lines[end + 1 :]).strip()
    if not prompt or "\x00" in prompt:
        raise ValueError("expected a non-empty prompt without NUL")
    return fields, prompt


def _string(node: yaml.Node) -> str:
    if not isinstance(node, yaml.ScalarNode) or node.tag != "tag:yaml.org,2002:str":
        raise ValueError("expected a string")
    if not node.value.strip() or "\x00" in node.value:
        raise ValueError("expected a non-empty string without NUL")
    return str(node.value)


def _names(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(part.strip() for part in value.split(","))
    if isinstance(value, list):
        return tuple(value)
    raise ValueError("expected a list of names")


def _skill(name: str, catalog: Path, skills: Mapping[str, Path]) -> PiSkill:
    from ai_dotfiles.core.pi_install import _source_dir

    if not _NAME.fullmatch(name) or name not in skills:
        raise ValueError(f"missing or invalid selected Pi skill {name!r}")
    root = skills[name]
    if not root.is_relative_to(catalog) or ".." in root.parts:
        raise ValueError(f"Pi skill {name!r} escapes catalog")
    _source_dir(catalog, root)
    data = _read(root / "SKILL.md")
    text = data.decode("utf-8-sig")
    if not text.strip() or "\x00" in text:
        raise ValueError(f"invalid Pi skill text for {name!r}")
    return PiSkill(name, str(root.absolute()), text, hashlib.sha256(data).hexdigest())


def _role(path: Path, catalog: Path, skills: Mapping[str, Path]) -> PiRole:
    data = _read(path)
    text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    fields, prompt = _metadata(text)
    name = fields.get("name")
    description = fields.get("description")
    if not isinstance(name, str) or not _NAME.fullmatch(name):
        raise ValueError("missing or invalid name")
    if not isinstance(description, str):
        raise ValueError("missing description")
    if fields.get("model", "inherit") not in ("inherit", "sonnet", "opus", "haiku"):
        raise ValueError("unsupported model; Pi inherits the active model")
    tools = None
    if "tools" in fields:
        tools = tuple(tool.lower() for tool in _names(fields["tools"]))
        if unsupported := set(tools) - _TOOLS:
            raise ValueError(f"unsupported tools {sorted(unsupported)}")
    preload = tuple(
        _skill(skill, catalog, skills) for skill in _names(fields.get("skills", []))
    )
    return PiRole(
        name, description, prompt, hashlib.sha256(data).hexdigest(), tools, preload
    )


def resolve_roles(
    elements: Iterable[Element], catalog: Path, skills: Mapping[str, Path]
) -> dict[str, PiRole]:
    """Use validated skill names mapped to catalog bundle roots in this scope."""
    roles: dict[str, PiRole] = {}
    try:
        for path in sorted(set(_sources(elements, catalog))):
            try:
                role = _role(path, catalog, skills)
            except (ValueError, yaml.YAMLError, RecursionError) as exc:
                raise SourceError(f"Invalid Pi agent {path}: {exc}") from exc
            if role.name in roles:
                raise SourceError(f"Pi agent name collision {role.name!r} at {path}")
            roles[role.name] = role
    except OSError as exc:
        raise SourceError(f"Cannot read Pi agent sources: {exc}") from exc
    return dict(sorted(roles.items()))


def render_registry(
    scope: Literal["user", "project"], roles: Mapping[str, PiRole]
) -> bytes:
    """Serialize one scope. Children always inherit the active model."""
    data = {
        "version": PI_AGENT_VERSION,
        "scope": scope,
        "roles": {name: asdict(role) for name, role in roles.items()},
    }
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
