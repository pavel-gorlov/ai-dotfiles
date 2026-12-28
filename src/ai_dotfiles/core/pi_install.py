"""Pi resource ownership and transactional publication."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import KW_ONLY, asdict, dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Literal, NamedTuple, cast

import yaml  # type: ignore[import-untyped]

from ai_dotfiles.core.elements import (
    Element,
    ElementType,
    parse_elements,
    resolve_source_path,
)
from ai_dotfiles.core.errors import AiDotfilesError, ConfigError, LinkError, SourceError
from ai_dotfiles.core.gitignore import anchored_path_pattern
from ai_dotfiles.core.paths import (
    claude_global_dir,
    codex_home,
    dsh_home,
    find_project_root,
    global_manifest_path,
    pi_agent_dir,
    project_manifest_path,
)
from ai_dotfiles.core.pi_agents import PI_AGENT_VERSION, render_registry, resolve_roles
from ai_dotfiles.core.pi_hooks import (
    PI_HOOK_GENERATOR_VERSION,
    PiHookPlan,
    collect_pi_hooks,
)
from ai_dotfiles.core.pi_mcp import (
    PI_MCP_PATH,
    PiMcpOwnership,
    PiMcpPlan,
    collect_pi_mcp,
    is_generated_mcp_file,
    load_mcp_ownership,
    plan_mcp_update,
    unique_json,
)
from ai_dotfiles.core.targets import Target

PI_SKILL_GENERATOR_VERSION = 1
_OWNERSHIP_VERSION = 1
_PI = Path(".pi")
_SKILLS = _PI / "skills"
_HOOKS = _PI / "extensions" / "ai-dotfiles-hooks.js"
_AGENT_FILES = {
    "registry": Path("ai-dotfiles/agents.json"),
    "extension": Path("extensions/ai-dotfiles-agents.js"),
}
PI_RULE_VERSION = 2
_RULE_FILES = {
    "registry": Path("ai-dotfiles/rules.json"),
    "extension": Path("extensions/ai-dotfiles-rules.js"),
}
_RESOURCE_GROUPS = {"agents": _AGENT_FILES, "rules": _RULE_FILES}
_OWNERSHIP = _PI / ".ai-dotfiles-ownership.json"
_LEGACY_TARGETS = {Target.CLAUDE.value, Target.CODEX.value, Target.DSH.value}
type FileContent = bytes | str | None  # regular file, symlink, or absent
type PiScope = Literal["project", "user"]


@dataclass(frozen=True)
class _PiLayout:
    scope: PiScope
    directory: Path
    skills: Path
    hooks: Path
    mcp: Path
    ownership: Path


_PROJECT_LAYOUT = _PiLayout("project", _PI, _SKILLS, _HOOKS, PI_MCP_PATH, _OWNERSHIP)
_USER_LAYOUT = _PiLayout(
    "user",
    Path("."),
    _SKILLS.relative_to(_PI),
    _HOOKS.relative_to(_PI),
    PI_MCP_PATH.relative_to(_PI),
    _OWNERSHIP.relative_to(_PI),
)


class PiGlobalManifestSnapshot(NamedTuple):
    """The manifest preimage and selections derived from that exact read."""

    raw: bytes | None
    packages: tuple[str, ...]
    targets: tuple[str, ...]


@dataclass(frozen=True)
class PiGlobalManifestUpdate:
    """Bind the requested fields to a raw manifest preimage."""

    expected: bytes | None
    _: KW_ONLY
    packages: Sequence[str] | None = None
    targets: Sequence[str] | None = None


@dataclass(frozen=True)
class _Skill:
    source: str  # relative to the catalog
    link: str  # exact symlink text
    fingerprint: str
    generator: int


@dataclass(frozen=True)
class _GeneratedOwnership:
    sha256: str
    fingerprint: str
    generator: int


@dataclass(frozen=True)
class _FileStamp:
    device: int
    inode: int
    mode: int
    size: int
    modified: int
    changed: int

    @classmethod
    def from_stat(cls, entry: os.stat_result) -> _FileStamp:
        return cls(
            entry.st_dev,
            entry.st_ino,
            entry.st_mode,
            entry.st_size,
            entry.st_mtime_ns,
            entry.st_ctime_ns,
        )

    def identity(self) -> tuple[int, int, int]:
        return self.device, self.inode, self.mode


@dataclass(frozen=True)
class _Snapshot:
    stamp: _FileStamp | None
    content: FileContent


@dataclass(frozen=True)
class PiFileChange:
    """One bounded path change, with the preflight state needed for rollback."""

    path: Path  # relative to the project or profile
    before: _Snapshot
    after: FileContent


@dataclass(frozen=True)
class PiReport:
    resources: tuple[Path, ...]  # relative to the project or profile
    drift: tuple[str, ...]
    changed_paths: tuple[Path, ...] = ()


@dataclass(frozen=True)
class _DirectoryPlan:
    anchor: Path
    parents: dict[Path, _FileStamp | None]


@dataclass(frozen=True)
class _GlobalPaths:
    profile: Path  # native spelling, before canonicalization
    profile_dirs: _DirectoryPlan
    manifest: Path  # storage spelling, before canonicalization
    manifest_path: Path
    manifest_dirs: _DirectoryPlan


@dataclass(frozen=True)
class PiPlan:
    root: Path
    catalog: Path
    storage_root: Path
    packages: tuple[str, ...]
    enabled: bool
    has_legacy_target: bool
    initial_manifest: _Snapshot
    updated_manifest: bytes | None
    parents: dict[Path, _FileStamp | None]
    leaves: dict[Path, _Snapshot]
    skills: dict[Path, _Skill]
    hooks: PiHookPlan | None
    generated: dict[Path, bytes]
    mcp: PiMcpPlan | None
    changes: tuple[PiFileChange, ...]
    report: PiReport
    layout: _PiLayout
    global_paths: _GlobalPaths | None = None


def _at(path: Path, parent: int | None) -> Path:
    return path if parent is None else Path(path.name)


def _lstat(path: Path, *, parent: int | None = None) -> _FileStamp | None:
    try:
        return _FileStamp.from_stat(os.lstat(_at(path, parent), dir_fd=parent))
    except FileNotFoundError:
        return None


def _real_dir(path: Path, stamp: _FileStamp | None, *, source: bool = False) -> None:
    if stamp is not None and stat.S_ISDIR(stamp.mode):
        return
    error = SourceError if source else ConfigError
    raise error(f"Pi requires a real directory at {path}")


def _source_dir(catalog: Path, path: Path, *, optional: bool = False) -> bool:
    current = catalog
    _real_dir(current, _lstat(current), source=True)
    for part in path.relative_to(catalog).parts:
        current /= part
        stamp = _lstat(current)
        if stamp is None and optional:
            return False
        _real_dir(current, stamp, source=True)
    return True


def _read_file(path: Path, stamp: _FileStamp, *, parent: int | None = None) -> bytes:
    # Refuse a substituted symlink or special file before reading any content.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(_at(path, parent), flags, dir_fd=parent), "rb") as stream:
        if _FileStamp.from_stat(os.fstat(stream.fileno())) != stamp:
            raise ConfigError(f"Pi file changed during preflight: {path}")
        content = stream.read()
        if _FileStamp.from_stat(os.fstat(stream.fileno())) != stamp:
            raise ConfigError(f"Pi file changed during preflight: {path}")
    return content


def _snapshot(
    path: Path, *, read_file: bool = False, parent: int | None = None
) -> _Snapshot:
    stamp = _lstat(path, parent=parent)
    content: FileContent = None
    if stamp is not None:
        if stat.S_ISLNK(stamp.mode):
            content = os.readlink(_at(path, parent), dir_fd=parent)
        elif read_file and stat.S_ISREG(stamp.mode):
            content = _read_file(path, stamp, parent=parent)
        if _lstat(path, parent=parent) != stamp:
            raise ConfigError(f"Pi path changed during preflight: {path}")
    return _Snapshot(stamp, content)


# Read YAML nodes without constructing application objects. Pi uses YAML 1.2
# Core scalar types, so ordinary strings such as "yes" must remain strings.
_PI_YAML: Any = type("_PiYamlLoader", (yaml.BaseLoader,), {})
_PI_YAML.add_implicit_resolver(
    "tag:yaml.org,2002:null",
    re.compile(
        r"^(?:~|[Nn]ull|NULL|"
        r"0o[0-7]+|0x[0-9a-fA-F]+|"
        r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?|"
        r"[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)|)$"
    ),
    None,
)


_PI_YAML.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    re.compile(r"^(?:[Tt]rue|TRUE|[Ff]alse|FALSE)$"),
    None,
)


def _pi_frontmatter(content: bytes) -> dict[str, str]:
    text = content.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    end = text.find("\n---", 3) if text.startswith("---") else -1
    if end < 0:
        return {}
    document = yaml.compose(text[4:end], Loader=_PI_YAML)
    if not isinstance(document, yaml.MappingNode):
        return {}
    fields: dict[str, str] = {}
    seen: set[str] = set()
    for key, value in document.value:
        if not isinstance(key, yaml.ScalarNode) or key.tag != "tag:yaml.org,2002:str":
            continue
        if key.value in seen:
            raise ValueError(f"Duplicate Pi frontmatter field {key.value!r}")
        seen.add(key.value)
        if (
            key.value in {"name", "description"}
            and isinstance(value, yaml.ScalarNode)
            and value.tag == "tag:yaml.org,2002:str"
        ):
            fields[key.value] = value.value
    return fields


def _bundle_metadata(bundle: Path) -> tuple[str, str]:
    """Hash the full tree and validate simple in-bundle symlinks."""
    digest = hashlib.sha256()
    directories: dict[Path, list[Path]] = {}
    files: dict[Path, _FileStamp] = {}
    links: dict[Path, str] = {}
    resolved_links: dict[Path, Path] = {}

    def visit(path: Path) -> None:
        stamp = _lstat(bundle / path)
        if stamp is None:
            raise SourceError(f"Pi bundle entry disappeared: {bundle / path}")
        data: bytes = b""
        if stat.S_ISDIR(stamp.mode):
            children = sorted(
                entry.relative_to(bundle) for entry in (bundle / path).iterdir()
            )
            directories[path] = []
            for child in children:
                visit(child)
                if child in directories:
                    directories[path].append(child)
        elif stat.S_ISREG(stamp.mode):
            data = _read_file(bundle / path, stamp)
            files[path] = stamp
        elif stat.S_ISLNK(stamp.mode):
            target = os.readlink(bundle / path)
            links[path] = target
            data = os.fsencode(target)
        else:
            raise SourceError(f"Unsupported Pi bundle entry type: {bundle / path}")
        # Framed fields distinguish different paths/modes/content unambiguously.
        for component in (os.fsencode(path.as_posix()), str(stamp.mode).encode(), data):
            digest.update(len(component).to_bytes(8, "big"))
            digest.update(component)

    visit(Path("."))

    def resolve_link(link: Path, chain: frozenset[Path]) -> Path:
        if link in chain:
            raise SourceError(f"Cyclic Pi bundle symlink: {bundle / link}")
        if link in resolved_links:
            return resolved_links[link]
        raw = links[link]
        if Path(raw).anchor:
            raise SourceError(
                f"Pi bundle symlink escapes its directory: {bundle / link} -> {raw}"
            )
        current = link.parent
        for part in raw.replace(os.sep, "/").split("/"):
            if current not in directories:
                raise SourceError(f"Broken Pi bundle symlink: {bundle / link} -> {raw}")
            if part == "..":
                if current == Path("."):
                    raise SourceError(
                        f"Pi bundle symlink escapes its directory: "
                        f"{bundle / link} -> {raw}"
                    )
                current = current.parent
            elif part not in ("", "."):
                current /= part
                if current in links:
                    current = resolve_link(current, chain | {link})
        if current not in directories and current not in files:
            raise SourceError(f"Broken Pi bundle symlink: {bundle / link} -> {raw}")
        resolved_links[link] = current
        return current

    for entry in links:
        target = resolve_link(entry, frozenset())
        if target in directories:
            directories[entry.parent].append(target)

    visited: set[Path] = set()
    active: set[Path] = set()

    def check_cycles(path: Path) -> None:
        if path in active:
            raise SourceError(f"Cyclic Pi directory symlink in {bundle / path}")
        if path in visited:
            return
        active.add(path)
        for child in directories[path]:
            check_cycles(child)
        active.remove(path)
        visited.add(path)

    check_cycles(Path("."))
    skill_file = Path("SKILL.md")
    resolved_skill = resolved_links.get(skill_file, skill_file)
    if resolved_skill not in files:
        raise SourceError(f"Missing Pi skill source: {bundle / skill_file}")
    try:
        content = _read_file(bundle / resolved_skill, files[resolved_skill])
        fields = _pi_frontmatter(content)
    except (ValueError, yaml.YAMLError) as exc:
        raise SourceError(
            f"Invalid Pi frontmatter in {bundle / skill_file}: {exc}"
        ) from exc
    if not fields.get("description", "").strip():
        raise SourceError(
            f"Pi skill requires a non-empty description: {bundle / skill_file}"
        )
    return fields.get("name") or bundle.name, digest.hexdigest()


def _bundle_sources(element: Element, catalog: Path) -> Iterator[Path]:
    if element.type is ElementType.SKILL:
        source = resolve_source_path(element, catalog)
        _source_dir(catalog, source)
        yield source
    elif element.type is ElementType.DOMAIN:
        domain = resolve_source_path(element, catalog)
        _source_dir(catalog, domain)
        skills = domain / "skills"
        if not _source_dir(catalog, skills, optional=True):
            return
        for entry in sorted(skills.iterdir()):
            if entry.name.startswith(".") or entry.name == "README.md":
                continue
            stamp = _lstat(entry)
            if stamp is None or stat.S_ISREG(stamp.mode):
                continue
            _real_dir(entry, stamp, source=True)
            if _lstat(entry / "SKILL.md") is not None:
                yield entry


def _collect_skills(
    elements: Iterable[Element], catalog: Path, skills_path: Path
) -> tuple[dict[Path, _Skill], dict[str, Path]]:
    skills: dict[Path, _Skill] = {}
    names: dict[str, Path] = {}
    seen_sources: set[Path] = set()
    for element in elements:
        for bundle in _bundle_sources(element, catalog):
            if bundle in seen_sources:
                continue
            source = bundle.relative_to(catalog).as_posix()
            destination = skills_path / bundle.name
            anchored_path_pattern(destination)  # Verify one literal line.
            name, fingerprint = _bundle_metadata(bundle)
            seen_sources.add(bundle)
            if destination in skills:
                raise SourceError(
                    f"Pi skill destination collision at {destination}: "
                    f"{skills[destination].source} and {source}"
                )
            if name in names:
                raise SourceError(
                    f"Pi skill name collision {name!r}: "
                    f"{skills[names[name]].source} and {source}"
                )
            names[name] = destination
            skills[destination] = _Skill(
                source, str(bundle), fingerprint, PI_SKILL_GENERATOR_VERSION
            )
    return skills, names


def _check_unmanaged_skill_names(
    root: Path, skills_path: Path, names: dict[str, Path], owned: Iterable[Path]
) -> None:
    if not names:
        return
    skills_root = root / skills_path
    managed = {root / path for path in owned}

    def read_skill(path: Path) -> bool:
        try:
            source = path.resolve(strict=True)
        except (FileNotFoundError, NotADirectoryError, RuntimeError):
            return False
        stamp = _lstat(source)
        if stamp is None or not stat.S_ISREG(stamp.mode):
            return False
        if path == skills_root / "SKILL.md":
            raise ConfigError(f"Pi skill root shadows managed bundles: {path}")
        try:
            fields = _pi_frontmatter(_read_file(source, stamp))
        except (ValueError, yaml.YAMLError):
            return True  # A present SKILL.md stops Pi's directory descent.
        if fields.get("description", "").strip():
            name = fields.get("name") or path.parent.name
            if name in names:
                raise ConfigError(
                    f"Pi skill name collision {name!r}: {path} conflicts with "
                    f"{names[name]}"
                )
        return True

    def visit(directory: Path, ancestors: frozenset[Path]) -> None:
        try:
            actual = directory.resolve(strict=True)
        except (FileNotFoundError, NotADirectoryError, RuntimeError):
            return
        if actual in ancestors or not actual.is_dir():
            return
        if read_skill(directory / "SKILL.md"):
            return
        for entry in sorted(directory.iterdir()):
            if (
                entry.name.startswith(".")
                or entry.name == "node_modules"
                or entry in managed
            ):
                continue
            if entry.is_dir():
                visit(entry, ancestors | {actual})
            elif directory == skills_root and entry.suffix == ".md":
                read_skill(entry)

    visit(skills_root, frozenset())


def iter_pi_skill_pairs(
    element: Element, project_root: Path, catalog: Path
) -> Iterator[tuple[Path, Path]]:
    """Resolve the complete bundle paths discoverable by native Pi."""
    try:
        skills, _ = _collect_skills([element], catalog.resolve(), _SKILLS)
    except OSError as exc:
        raise SourceError(f"Cannot read Pi catalog {catalog}: {exc}") from exc
    for path, skill in skills.items():
        yield Path(skill.link), project_root / path


def _generated_entry(row: object, label: str) -> _GeneratedOwnership:
    if not isinstance(row, dict) or row.keys() != {
        "sha256",
        "fingerprint",
        "generator",
    }:
        raise ValueError(f"invalid {label} entry")
    checksum, fingerprint, generator = (
        row["sha256"],
        row["fingerprint"],
        row["generator"],
    )
    if (
        not isinstance(checksum, str)
        or re.fullmatch("[a-f0-9]{64}", checksum) is None
        or not isinstance(fingerprint, str)
        or re.fullmatch("[a-f0-9]{64}", fingerprint) is None
        or type(generator) is not int
        or generator <= 0
    ):
        raise ValueError(f"invalid {label} entry")
    return _GeneratedOwnership(checksum, fingerprint, generator)


def _load_ownership(
    snapshot: _Snapshot,
    layout: _PiLayout,
) -> tuple[
    dict[Path, _Skill],
    _GeneratedOwnership | None,
    PiMcpOwnership | None,
    dict[Path, _GeneratedOwnership],
]:
    if snapshot.stamp is None:
        return {}, None, None, {}
    try:
        if not isinstance(snapshot.content, bytes):
            raise ValueError("expected a regular file")
        raw = json.loads(snapshot.content, object_pairs_hook=unique_json)
        required = {"version", "skills"}
        if layout.scope == "user":
            required.add("scope")
        if (
            not isinstance(raw, dict)
            or not required <= raw.keys()
            or not raw.keys() <= required | {"hooks", "mcp"} | _RESOURCE_GROUPS.keys()
            or ("scope" in raw and raw["scope"] != layout.scope)
            or type(raw["version"]) is not int
            or raw["version"] != _OWNERSHIP_VERSION
            or not isinstance(raw["skills"], dict)
        ):
            raise ValueError("unknown registry format")
        result: dict[Path, _Skill] = {}
        for label, row in raw["skills"].items():
            path = Path(label)
            if (
                label != path.as_posix()
                or path.parent != layout.skills
                or path.name.startswith(".")
                or "\x00" in label
                or not isinstance(row, dict)
                or row.keys() != {"source", "link", "fingerprint", "generator"}
            ):
                raise ValueError(f"invalid entry {label!r}")
            source, link = row["source"], row["link"]
            fingerprint, generator = row["fingerprint"], row["generator"]
            if (
                not isinstance(source, str)
                or not isinstance(link, str)
                or not isinstance(fingerprint, str)
                or type(generator) is not int
                or generator <= 0
                or re.fullmatch("[a-f0-9]{64}", fingerprint) is None
            ):
                raise ValueError(f"invalid entry {label!r}")
            source_path, link_path = Path(source), Path(link)
            if (
                "\x00" in source
                or "\x00" in link
                or source != source_path.as_posix()
                or source_path.anchor
                or len(source_path.parts) not in (2, 3)
                or source_path.parts[-2:] != ("skills", path.name)
                or ".." in source_path.parts
                or not link_path.is_absolute()
                or str(link_path) != link
                or ".." in link_path.parts
                or link_path.parts[-len(source_path.parts) :] != source_path.parts
            ):
                raise ValueError(f"invalid catalog link for {label!r}")
            result[path] = _Skill(source, link, fingerprint, generator)
        hooks = _generated_entry(raw["hooks"], "hooks") if "hooks" in raw else None
        mcp = load_mcp_ownership(raw["mcp"]) if "mcp" in raw else None
        generated: dict[Path, _GeneratedOwnership] = {}
        for group, files in _RESOURCE_GROUPS.items():
            if group not in raw:
                continue
            entries = raw[group]
            if not isinstance(entries, dict) or entries.keys() != files.keys():
                raise ValueError(f"invalid {group} resources")
            for key, entry in entries.items():
                generated[layout.directory / files[key]] = _generated_entry(entry, key)
        return result, hooks, mcp, generated
    except ValueError as exc:
        raise ConfigError(
            f"Invalid Pi ownership registry {layout.ownership}: {exc}"
        ) from exc


def iter_pi_local_paths(root: Path) -> Iterator[Path]:
    """Yield attested local Pi artefacts, keeping user and shared files visible."""
    pi_dir = _lstat(root / _PI)
    if pi_dir is None or not stat.S_ISDIR(pi_dir.mode):
        return
    registry = _snapshot(root / _OWNERSHIP, read_file=True)
    if registry.stamp is None:
        return
    skills, hooks, mcp, generated = _load_ownership(registry, _PROJECT_LAYOUT)
    yield _OWNERSHIP
    skills_dir = _lstat(root / _SKILLS)
    if skills_dir is not None and stat.S_ISDIR(skills_dir.mode):
        for path, skill in skills.items():
            if _snapshot(root / path).content == skill.link:
                yield path

    for path, owned in generated.items():
        parent = _lstat(root / path.parent)
        if parent is not None and stat.S_ISDIR(parent.mode):
            data = _snapshot(root / path, read_file=True).content
            if (
                isinstance(data, bytes)
                and hashlib.sha256(data).hexdigest() == owned.sha256
            ):
                yield path

    extensions = _lstat(root / _HOOKS.parent)
    if hooks is not None and extensions is not None and stat.S_ISDIR(extensions.mode):
        content = _snapshot(root / _HOOKS, read_file=True).content
        if (
            isinstance(content, bytes)
            and hashlib.sha256(content).hexdigest() == hooks.sha256
        ):
            yield _HOOKS

    if mcp is not None and mcp.created:
        content = _snapshot(root / PI_MCP_PATH, read_file=True).content
        if isinstance(content, bytes) and is_generated_mcp_file(content, mcp):
            yield PI_MCP_PATH


def _json_bytes(data: object, *, sort_keys: bool = False) -> bytes:
    return (json.dumps(data, indent=2, sort_keys=sort_keys) + "\n").encode("utf-8")


def _collect_hooks(
    storage_root: Path, elements: Iterable[Element], *, scope: PiScope
) -> PiHookPlan | None:
    return collect_pi_hooks(
        storage_root,
        (element.name for element in elements if element.type is ElementType.DOMAIN),
        scope=scope,
    )


def _extension_template(name: str) -> bytes:
    template = resources.files("ai_dotfiles.scaffold.templates").joinpath(name)
    try:
        content = template.read_bytes()
    except OSError as exc:
        raise SourceError(f"Cannot read packaged Pi extension {name}: {exc}") from exc
    if name == "pi_agents.js":
        # Bind the dispatcher to the packaged selector, independent of either
        # scope's mutable ownership file. Only copy its pure registry checks.
        engine = _extension_template("pi_rules.js")
        _, start, rest = engine.partition(b"// BEGIN registry validation")
        validator, end, _ = rest.partition(b"// END registry validation")
        if not start or not end or b"validateRegistry(" not in validator:
            raise SourceError("Missing packaged Pi registry validator")
        digest = hashlib.sha256(engine).hexdigest().encode()
        content = content.replace(b"__RULE_ENGINE_SHA256__", digest)
        content = content.replace(b"// INSERT registry validation", validator.strip())
    return content


def _markdown_sources(
    elements: Iterable[Element], catalog: Path, kind: ElementType
) -> Iterator[Path]:
    """Collect standalone and domain members once, in manifest order."""
    seen: set[Path] = set()
    for element in elements:
        if element.type is kind:
            path = resolve_source_path(element, catalog)
            _source_dir(catalog, path.parent)
            members = [path]
        elif element.type is ElementType.DOMAIN:
            folder = resolve_source_path(element, catalog) / f"{kind.value}s"
            if not _source_dir(catalog, folder, optional=True):
                continue
            members = [
                p
                for p in sorted(folder.iterdir())
                if p.suffix == ".md"
                and not p.name.startswith(".")
                and p.name != "README.md"
            ]
        else:
            continue
        for member in members:
            if member not in seen:
                seen.add(member)
                yield member


def _read_catalog_file(path: Path) -> bytes:
    data = _snapshot(path, read_file=True).content
    if not isinstance(data, bytes):
        raise SourceError(f"Pi requires a regular source file at {path}")
    return data


def _rule_string(node: Any) -> str:
    if not isinstance(node, yaml.ScalarNode) or node.tag != "tag:yaml.org,2002:str":
        raise ValueError("expected a string")
    value: str = node.value
    if "\x00" in value:
        raise ValueError("NUL in metadata")
    value.encode("utf-8")
    return value


def _rule_path(node: Any) -> str:
    pattern = _rule_string(node)
    parts = pattern.removesuffix("/").split("/")
    if (
        pattern != pattern.strip()
        or re.search(r"[\\:\x00-\x1f\x7f!#{}\[\]()]", pattern)
        or any(
            part in {"", ".", ".."} or ("**" in part and part != "**") for part in parts
        )
        or (pattern.endswith("/") and ("*" in pattern or "?" in pattern))
    ):
        raise ValueError(f"invalid paths selector {pattern!r}")
    return pattern


def _rule_record(content: bytes, source: str, scope: PiScope) -> dict[str, object]:
    text = content.decode("utf-8-sig")
    if "\x00" in text:
        raise ValueError("contains NUL")
    paths: list[str] = []
    always_on = False
    description = ""
    body = text
    opening = re.match(r"---[ \t]*\r?\n", text)
    if opening:
        closing = re.compile(r"^---[ \t]*(?:\r?\n|\Z)", re.MULTILINE).search(
            text, opening.end()
        )
        if not closing:
            raise ValueError("unterminated frontmatter")
        body = text[closing.end() :]
        document = yaml.compose(text[opening.end() : closing.start()], Loader=_PI_YAML)
        if document is not None and not isinstance(document, yaml.MappingNode):
            raise ValueError("expected a frontmatter mapping")
        seen: set[str] = set()
        for key, value in document.value if document else []:
            field = _rule_string(key)
            if field in seen:
                raise ValueError(f"duplicate field {field!r}")
            seen.add(field)
            if field == "paths":
                if (
                    not isinstance(value, yaml.SequenceNode)
                    or value.tag != "tag:yaml.org,2002:seq"
                ):
                    raise ValueError("expected a paths list")
                paths = [_rule_path(item) for item in value.value]
                if len(set(paths)) != len(paths):
                    raise ValueError("duplicate paths selector")
            elif field == "always_on":
                if (
                    not isinstance(value, yaml.ScalarNode)
                    or value.tag != "tag:yaml.org,2002:bool"
                    or value.value
                    not in {"true", "True", "TRUE", "false", "False", "FALSE"}
                ):
                    raise ValueError("expected boolean always_on")
                always_on = value.value.lower() == "true"
            elif field == "description":
                description = _rule_string(value).strip()
    if not body.strip():
        raise ValueError("empty body")
    return {
        "scope": scope,
        "source": source,
        "paths": paths,
        "always_on": always_on,
        "description": description,
        "body": body,
    }


def _collect_generated(
    elements: Sequence[Element],
    catalog: Path,
    skills: dict[Path, _Skill],
    names: dict[str, Path],
    layout: _PiLayout,
) -> dict[Path, bytes]:
    roles = resolve_roles(
        elements,
        catalog,
        {name: Path(skills[path].link) for name, path in names.items()},
    )
    files: dict[Path, bytes] = {}
    if roles:
        files[layout.directory / _AGENT_FILES["registry"]] = render_registry(
            layout.scope, roles
        )
        files[layout.directory / _AGENT_FILES["extension"]] = _extension_template(
            "pi_agents.js"
        )
    rules = []
    try:
        for path in _markdown_sources(elements, catalog, ElementType.RULE):
            source = path.relative_to(catalog).as_posix()
            try:
                # A literal POSIX backslash survives as_posix() but cannot be
                # represented by a portable registry source ID.
                if "\\" in source:
                    raise ValueError("invalid rule source ID")
                rules.append(
                    _rule_record(_read_catalog_file(path), source, layout.scope)
                )
            except (ValueError, yaml.YAMLError, RecursionError) as exc:
                raise SourceError(f"Invalid Pi rule {source}: {exc}") from exc
    except OSError as exc:
        raise SourceError(f"Cannot read Pi rules: {exc}") from exc
    if rules:
        files[layout.directory / _RULE_FILES["registry"]] = _json_bytes(
            {"version": PI_RULE_VERSION, "scope": layout.scope, "rules": rules}
        )
        files[layout.directory / _RULE_FILES["extension"]] = _extension_template(
            "pi_rules.js"
        )
    return files


def _plan_generated(
    root: Path,
    path: Path,
    content: bytes | None,
    fingerprint: str | None,
    generator: int,
    recorded: _GeneratedOwnership | None,
    parents: dict[Path, _FileStamp | None],
    leaves: dict[Path, _Snapshot],
    changes: list[PiFileChange],
    drift: list[str],
) -> _GeneratedOwnership | None:
    if content is None and recorded is None:
        return None

    parent = path.parent
    stamp = _lstat(root / parent)
    if stamp is not None:
        _real_dir(root / parent, stamp)
    parents[parent] = stamp

    current = _snapshot(root / path, read_file=True)
    leaves[path] = current
    checksum = (
        hashlib.sha256(current.content).hexdigest()
        if isinstance(current.content, bytes)
        else None
    )
    if current.stamp is not None and (recorded is None or checksum != recorded.sha256):
        raise ConfigError(f"Pi destination is foreign or was replaced: {path}")

    if content is None:
        drift.append(f"{path} RETIRED (no longer selected)")
        if current.stamp is not None:
            changes.append(PiFileChange(path, current, None))
        return None

    digest = hashlib.sha256(content).hexdigest()
    wanted = _GeneratedOwnership(
        digest,
        fingerprint or digest,
        generator,
    )
    if current.stamp is None:
        drift.append(f"{path} MISSING")
    elif recorded is not None:
        if recorded.generator != wanted.generator:
            drift.append(f"{path} STALE (generator changed)")
        elif recorded.fingerprint != wanted.fingerprint:
            drift.append(f"{path} STALE (source changed)")
        elif checksum != wanted.sha256:
            drift.append(f"{path} STALE (generated content changed)")
    if current.content != content:
        changes.append(PiFileChange(path, current, content))
    return wanted


def _collect_mcp(
    packages: Sequence[str], catalog: Path, *, scope: PiScope
) -> PiMcpPlan | None:
    def read_source(path: Path) -> bytes:
        _source_dir(catalog, path.parent)
        return _read_catalog_file(path)

    return collect_pi_mcp(
        list(packages), catalog, read_source, user_scope=scope == "user"
    )


def _plan_mcp(
    root: Path,
    path: Path,
    mcp: PiMcpPlan | None,
    recorded: PiMcpOwnership | None,
    leaves: dict[Path, _Snapshot],
    changes: list[PiFileChange],
    drift: list[str],
) -> PiMcpOwnership | None:
    if (mcp is None or not mcp.servers) and recorded is None:
        return None

    current = _snapshot(root / path, read_file=True)
    if current.stamp is not None and not isinstance(current.content, bytes):
        raise ConfigError(f"Pi requires a regular MCP config file at {path}")
    leaves[path] = current
    content = current.content if isinstance(current.content, bytes) else None
    updated, ownership, mcp_drift = plan_mcp_update(content, mcp, recorded, path=path)
    drift.extend(mcp_drift)
    if updated != content:
        changes.append(PiFileChange(path, current, updated))
    return ownership


def _plan_pi_project(
    root: Path,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    original_packages: Sequence[str] | None,
) -> PiPlan | None:
    enabled = Target.PI.value in targets
    if not enabled:
        pi_stamp = _lstat(root / _PI)
        if pi_stamp is not None and stat.S_ISLNK(pi_stamp.mode):
            _assert_project_profile_distinct(root)
        if (
            pi_stamp is None
            or not stat.S_ISDIR(pi_stamp.mode)
            or _lstat(root / _OWNERSHIP) is None
        ):
            return None
    _assert_project_profile_distinct(root)
    manifest_path = project_manifest_path(root)
    initial_manifest = _snapshot(manifest_path, read_file=True)
    if not isinstance(initial_manifest.content, bytes):
        raise ConfigError(f"Pi requires a regular manifest file at {manifest_path}")
    data = json.loads(initial_manifest.content)
    expected_packages = original_packages if original_packages is not None else packages
    if (
        not isinstance(data, dict)
        or data.get("packages", []) != list(expected_packages)
        or data.get("targets", [Target.CLAUDE.value]) != list(targets)
    ):
        raise ConfigError(f"Pi manifest changed before preflight: {manifest_path}")
    updated_manifest = None
    if list(packages) != list(expected_packages):
        data["packages"] = list(packages)
        updated_manifest = _json_bytes(data)

    return _plan_pi_resources(
        root,
        packages,
        catalog,
        targets,
        _PROJECT_LAYOUT,
        initial_manifest,
        updated_manifest,
    )


def _plan_pi_resources(
    root: Path,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    layout: _PiLayout,
    initial_manifest: _Snapshot,
    updated_manifest: bytes | None,
    global_paths: _GlobalPaths | None = None,
) -> PiPlan:
    enabled = Target.PI.value in targets
    parents: dict[Path, _FileStamp | None] = {}
    for path in dict.fromkeys((Path("."), layout.directory, layout.skills)):
        stamp = _lstat(root / path)
        if stamp is not None or (path == Path(".") and layout.scope == "project"):
            _real_dir(root / path, stamp)
        parents[path] = stamp

    registry = _snapshot(root / layout.ownership, read_file=True)
    recorded, recorded_hooks, recorded_mcp, recorded_generated = _load_ownership(
        registry, layout
    )
    storage_root = catalog.parent.absolute()
    if enabled:
        catalog = catalog.resolve()
    elements = parse_elements(list(packages)) if enabled else []
    skills, names = _collect_skills(elements, catalog, layout.skills)
    generated = _collect_generated(elements, catalog, skills, names, layout)
    hooks = _collect_hooks(storage_root, elements, scope=layout.scope)
    mcp = _collect_mcp(packages, catalog, scope=layout.scope) if enabled else None
    changes: list[PiFileChange] = []
    leaves = {layout.ownership: registry}
    drift: list[str] = []
    for path in sorted(skills.keys() | recorded.keys()):
        current = _snapshot(root / path)
        leaves[path] = current
        wanted, previous = skills.get(path), recorded.get(path)
        if current.stamp is not None and (
            previous is None or current.content != previous.link
        ):
            raise ConfigError(f"Pi destination is foreign or was replaced: {path}")
        if wanted is None:
            drift.append(f"{path} RETIRED (no longer selected)")
            if current.stamp is not None:
                changes.append(PiFileChange(path, current, None))
        elif current.stamp is None:
            drift.append(f"{path} MISSING")
            changes.append(PiFileChange(path, current, wanted.link))
        elif previous is not None:
            if previous.link != wanted.link:
                drift.append(f"{path} STALE (source moved)")
                changes.append(PiFileChange(path, current, wanted.link))
            elif previous.generator != wanted.generator:
                drift.append(f"{path} STALE (generator changed)")
            elif previous.fingerprint != wanted.fingerprint:
                drift.append(f"{path} STALE (source changed)")

    _check_unmanaged_skill_names(root, layout.skills, names, recorded)
    generators = {
        layout.directory / path: version
        for files, version in (
            (_AGENT_FILES, PI_AGENT_VERSION),
            (_RULE_FILES, PI_RULE_VERSION),
        )
        for path in files.values()
    }
    generated_ownership: dict[Path, _GeneratedOwnership] = {}
    for resource_path in sorted(generated.keys() | recorded_generated.keys()):
        data = generated.get(resource_path)
        owned = _plan_generated(
            root,
            resource_path,
            data,
            None,
            generators[resource_path],
            recorded_generated.get(resource_path),
            parents,
            leaves,
            changes,
            drift,
        )
        if owned:
            generated_ownership[resource_path] = owned
    hook_ownership = _plan_generated(
        root,
        layout.hooks,
        hooks.content if hooks else None,
        hooks.fingerprint if hooks else None,
        PI_HOOK_GENERATOR_VERSION,
        recorded_hooks,
        parents,
        leaves,
        changes,
        drift,
    )
    mcp_ownership = _plan_mcp(
        root, layout.mcp, mcp, recorded_mcp, leaves, changes, drift
    )
    has_resources = (
        bool(skills)
        or bool(generated)
        or hook_ownership is not None
        or mcp_ownership is not None
    )
    if (
        skills != recorded
        or generated_ownership != recorded_generated
        or hook_ownership != recorded_hooks
        or mcp_ownership != recorded_mcp
        or (not has_resources and registry.stamp is not None)
    ):
        updated_ownership: dict[str, object] = {
            "version": _OWNERSHIP_VERSION,
            "skills": {
                path.as_posix(): asdict(value) for path, value in skills.items()
            },
        }
        if layout.scope == "user":
            updated_ownership["scope"] = layout.scope
        for group, files in _RESOURCE_GROUPS.items():
            if layout.directory / files["registry"] in generated_ownership:
                updated_ownership[group] = {
                    name: asdict(generated_ownership[layout.directory / path])
                    for name, path in files.items()
                }
        if hook_ownership is not None:
            updated_ownership["hooks"] = asdict(hook_ownership)
        if mcp_ownership is not None:
            updated_ownership["mcp"] = asdict(mcp_ownership)
        updated_registry = (
            _json_bytes(updated_ownership, sort_keys=True) if has_resources else None
        )
        changes.append(PiFileChange(layout.ownership, registry, updated_registry))
        if not drift:
            drift.append(f"{layout.ownership} STALE (no resources remain)")

    resources = set(skills) | generated.keys()
    if hooks is not None:
        resources.add(layout.hooks)
    if mcp_ownership is not None:
        resources.add(layout.mcp)
    return PiPlan(
        root,
        catalog,
        storage_root,
        tuple(packages),
        enabled,
        bool(_LEGACY_TARGETS.intersection(targets)),
        initial_manifest,
        updated_manifest,
        parents,
        leaves,
        skills,
        hooks,
        generated,
        mcp,
        tuple(changes),
        PiReport(tuple(sorted(resources)), tuple(drift)),
        layout,
        global_paths,
    )


def plan_pi_project(
    root: Path | None,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    *,
    original_packages: Sequence[str] | None = None,
) -> PiPlan | None:
    """Plan and verify the selected project resources without writing anything."""
    if root is None:
        return None
    try:
        return _plan_pi_project(
            root.resolve(), packages, catalog, targets, original_packages
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise ConfigError(f"Cannot preflight Pi project {root}: {exc}") from exc


def _same_directory(left: Path, right: Path) -> bool:
    if left == right:
        return True
    try:
        return left.samefile(right)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _check_agent_aliases(directory: Path, peers: Iterable[Path]) -> None:
    destinations = [directory, directory / "extensions", directory / "ai-dotfiles"]
    for peer in peers:
        for location in (
            peer,
            peer / "agents",
            peer / "ai-dotfiles",
            peer / "extensions",
        ):
            resolved = location.resolve()
            if any(_same_directory(path.resolve(), resolved) for path in destinations):
                raise ConfigError(f"Pi destination aliases peer directory: {location}")


def _assert_project_profile_distinct(root: Path) -> None:
    project = (root / _PI).resolve()
    profile = pi_agent_dir().resolve()
    _check_agent_aliases(project, [root / ".claude", root / ".codex", root / ".dsh"])
    if _same_directory(project, profile):
        raise ConfigError(f"Pi project directory aliases the user profile: {project}")
    _check_agent_aliases(project, [profile])


def _assert_user_profile_distinct(profile: Path, canonical: Path) -> None:
    for candidate in {profile, canonical}:
        if _same_directory(candidate, candidate.parent / _PI) and (
            _lstat(project_manifest_path(candidate.parent)) is not None
            or _lstat(candidate / _USER_LAYOUT.ownership) is not None
            and not _is_user_registry(candidate / _USER_LAYOUT.ownership)
        ):
            raise ConfigError(
                f"Pi user profile aliases a project directory: {candidate}"
            )

    current_project = find_project_root()
    if current_project is not None and _same_directory(
        (current_project / _PI).resolve(), canonical
    ):
        raise ConfigError(f"Pi user profile aliases a project directory: {canonical}")

    skills = (canonical / _USER_LAYOUT.skills).resolve()
    peer_homes = {
        "Claude": claude_global_dir(),
        "Codex": codex_home(),
        "DSH": dsh_home(),
    }
    for target, home in peer_homes.items():
        if _same_directory(skills, (home / "skills").resolve()):
            raise ConfigError(
                f"Pi user skills directory aliases {target} skills: {skills}"
            )

    _check_agent_aliases(canonical, peer_homes.values())
    if current_project is not None:
        _check_agent_aliases(canonical, [current_project / _PI])


def _is_user_registry(path: Path) -> bool:
    try:
        _load_ownership(_snapshot(path, read_file=True), _USER_LAYOUT)
    except ConfigError:
        return False
    return True


def _global_manifest_snapshot(path: Path) -> _Snapshot:
    snapshot = _snapshot(path, read_file=True)
    if snapshot.stamp is not None and not isinstance(snapshot.content, bytes):
        raise ConfigError(f"Pi requires a regular manifest file at {path}")
    return snapshot


def _parse_global_manifest(
    path: Path, snapshot: _Snapshot
) -> tuple[dict[str, Any], PiGlobalManifestSnapshot]:
    raw = cast(bytes | None, snapshot.content)
    data = {} if raw is None else json.loads(raw)
    if not isinstance(data, dict):
        raise ConfigError(f"Manifest {path} must contain a JSON object")
    packages = data.get("packages", [])
    targets = data.get("targets", [Target.CLAUDE.value])
    for key, values in (("packages", packages), ("targets", targets)):
        if not isinstance(values, list) or not all(
            isinstance(value, str) for value in values
        ):
            raise ConfigError(f"Manifest {path} {key!r} must be a list of strings")
    return data, PiGlobalManifestSnapshot(raw, tuple(packages), tuple(targets))


def read_pi_global_manifest() -> PiGlobalManifestSnapshot:
    """Read the exact preimage and parse its effective package and target lists."""
    path = global_manifest_path().absolute()
    try:
        _, parsed = _parse_global_manifest(path, _global_manifest_snapshot(path))
        return parsed
    except (OSError, ValueError) as exc:
        raise ConfigError(f"Cannot read Pi manifest {path}: {exc}") from exc


def _plan_directory(directory: Path) -> _DirectoryPlan:
    absent: list[Path] = []
    anchor = directory
    while (stamp := _lstat(anchor)) is None:
        if anchor == anchor.parent:
            raise ConfigError(
                f"Pi filesystem root is unavailable for {directory}: {anchor}"
            )
        absent.append(anchor)
        anchor = anchor.parent
    _real_dir(anchor, stamp)
    parents: dict[Path, _FileStamp | None] = {Path("."): stamp}
    parents.update((path.relative_to(anchor), None) for path in reversed(absent))
    return _DirectoryPlan(anchor, parents)


def _has_profile_registry(root: Path) -> bool:
    try:
        return _lstat(root / _USER_LAYOUT.ownership) is not None
    except NotADirectoryError:
        return False


def pi_global_applicable(targets: Sequence[str]) -> bool:
    """Keep inactive Pi profiles out of unrelated legacy global operations."""
    if Target.PI.value in targets:
        return True
    try:
        root = pi_agent_dir().resolve(strict=True)
        stamp = _lstat(root)
        if stamp is None or not stat.S_ISDIR(stamp.mode):
            return False
        registry = _snapshot(root / _USER_LAYOUT.ownership, read_file=True)
        if registry.stamp is None:
            return False
        try:
            _load_ownership(registry, _PROJECT_LAYOUT)
        except ConfigError:
            # Invalid user registries still need the planner's custody checks.
            return True
    except (ConfigError, OSError, ValueError, RuntimeError):
        return False
    return False


def _plan_pi_global(
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    update: PiGlobalManifestUpdate | None,
) -> PiPlan | None:
    profile = pi_agent_dir()
    root = profile.resolve()
    explicit_targets = update is not None and update.targets is not None
    relevant = (
        Target.PI.value in targets or explicit_targets or _has_profile_registry(root)
    )
    if not relevant and update is None:
        return None

    manifest = global_manifest_path().absolute()
    manifest_path = manifest.parent.resolve() / manifest.name
    initial = _global_manifest_snapshot(manifest_path)
    if update is not None and initial.content != update.expected:
        raise ConfigError(f"Pi manifest changed before preflight: {manifest_path}")
    if not relevant:
        return None
    _assert_user_profile_distinct(profile, root)
    data, selected = _parse_global_manifest(manifest_path, initial)
    updated = None
    if update is not None:
        delta: dict[str, list[str]] = {}
        if update.packages is not None and tuple(update.packages) != selected.packages:
            delta["packages"] = list(update.packages)
        if update.targets is not None and tuple(update.targets) != selected.targets:
            delta["targets"] = list(update.targets)
        if delta:
            data.update(delta)
            updated = _json_bytes(data)

    paths = _GlobalPaths(
        profile,
        _plan_directory(root),
        manifest,
        manifest_path,
        _plan_directory(manifest_path.parent),
    )
    return _plan_pi_resources(
        root, packages, catalog, targets, _USER_LAYOUT, initial, updated, paths
    )


def plan_pi_global(
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    *,
    manifest_update: PiGlobalManifestUpdate | None = None,
) -> PiPlan | None:
    """Plan native user resources and an optional manifest update without writes."""
    try:
        return _plan_pi_global(packages, catalog, targets, manifest_update)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ConfigError(f"Cannot preflight Pi user profile: {exc}") from exc


def _assert_parents(
    root: Path, path: Path, parents: dict[Path, _FileStamp | None]
) -> None:
    for parent in reversed(path.parents):
        actual, expected = _lstat(root / parent), parents[parent]
        if (
            actual is None
            and expected is not None
            or actual is not None
            and (expected is None or actual.identity() != expected.identity())
        ):
            raise ConfigError(
                f"Pi destination directory changed after preflight: {parent}"
            )


def _assert_leaf(
    root: Path, path: Path, expected: _Snapshot, *, parent: int | None = None
) -> None:
    actual = _snapshot(
        root / path, read_file=isinstance(expected.content, bytes), parent=parent
    )
    if actual != expected:
        raise ConfigError(f"Pi destination changed after preflight: {path}")


def _stage(path: Path, content: bytes | str, mode: int, parent: int | None) -> None:
    if isinstance(content, str):
        os.symlink(content, _at(path, parent), target_is_directory=True, dir_fd=parent)
    elif parent is None:
        path.write_bytes(content)
        path.chmod(stat.S_IMODE(mode))
    else:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(_at(path, parent), flags, mode, dir_fd=parent)
        with os.fdopen(fd, "wb") as stream:
            if sys.platform != "win32":
                os.fchmod(fd, stat.S_IMODE(mode))
            stream.write(content)


def _stage_change(
    directory: Path, parent: int | None, index: int, change: PiFileChange
) -> tuple[Path, _Snapshot | None]:
    after = directory / f"{index}.new"
    if change.after is None:
        return after, None
    mode = change.before.stamp.mode if change.before.stamp is not None else 0o600
    _stage(after, change.after, mode, parent)
    return after, _snapshot(
        after, read_file=isinstance(change.after, bytes), parent=parent
    )


@dataclass
class _Publication:
    path: Path
    parent: int | None
    held: Path | None = None
    written: _Snapshot | None = None
    published: bool = False


def _move_leaf(
    source: Path,
    destination: Path,
    *,
    source_fd: int | None = None,
    destination_fd: int | None = None,
) -> None:
    os.replace(
        _at(source, source_fd),
        _at(destination, destination_fd),
        src_dir_fd=source_fd,
        dst_dir_fd=destination_fd,
    )


def _publish_new(
    source: Path,
    destination: Path,
    *,
    source_fd: int | None = None,
    destination_fd: int | None = None,
) -> None:
    """Publish exactly one leaf, failing when the name is already occupied."""
    if os.name == "nt":
        source.rename(destination)
    else:
        os.link(
            _at(source, source_fd),
            _at(destination, destination_fd),
            src_dir_fd=source_fd,
            dst_dir_fd=destination_fd,
            follow_symlinks=False,
        )


def _matches_captured(
    path: Path, expected: _Snapshot, parent: int | None = None
) -> bool:
    actual = _snapshot(
        path, read_file=isinstance(expected.content, bytes), parent=parent
    )
    before, current = expected.stamp, actual.stamp
    # Moving or linking a leaf can change ctime without changing its data.
    return (
        before is not None
        and current is not None
        and actual.content == expected.content
        and before.identity() == current.identity()
        and before.modified == current.modified
        and before.size == current.size
    )


def _undo_publication(
    entry: _Publication,
    destination: Path,
    reverted: Path,
    stage_fd: int | None,
    recover: set[Path],
) -> None:
    if entry.written is not None and (
        entry.published or _matches_captured(destination, entry.written, entry.parent)
    ):
        # Record custody before the syscall in case it is interrupted.
        recover.add(reverted)
        _move_leaf(
            destination, reverted, source_fd=entry.parent, destination_fd=stage_fd
        )
        if not _matches_captured(reverted, entry.written, stage_fd):
            _publish_new(
                reverted, destination, source_fd=stage_fd, destination_fd=entry.parent
            )
            recover.discard(reverted)
            raise ConfigError("changed since publication")
        recover.discard(reverted)
    if entry.held is not None:
        if _lstat(entry.held, parent=stage_fd) is not None:
            _publish_new(
                entry.held, destination, source_fd=stage_fd, destination_fd=entry.parent
            )
        recover.discard(entry.held)


def _dir_flags() -> int:
    if sys.platform == "win32":
        raise ConfigError("POSIX directory descriptors are unavailable on Windows")
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def _verify_directory(path: Path, stamp: _FileStamp | None, fd: int | None) -> None:
    current = _FileStamp.from_stat(os.fstat(fd)) if fd is not None else _lstat(path)
    if stamp is None or current is None or stamp.identity() != current.identity():
        raise ConfigError(f"Pi destination directory changed after preflight: {path}")


@contextmanager
def _pin_windows_directory(path: Path) -> Iterator[None]:
    # A Windows directory handle opened without FILE_SHARE_DELETE prevents rename
    # while absolute path operations use the pinned, non-reparse directory.
    import ctypes
    from ctypes import wintypes

    if sys.platform != "win32":
        raise ConfigError("Windows directory pinning requires Windows")
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    open_dir = api.CreateFileW
    open_dir.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    open_dir.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    open_existing = 3
    directory_no_follow = (
        0x02000000 | 0x00200000
    )  # Backup semantics and open reparse point.
    handle = open_dir(str(path), 1, 3, None, open_existing, directory_no_follow, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError()
    try:
        if path.is_symlink() or path.is_junction():
            raise ConfigError(f"Pi requires a real directory at {path}")
        yield
    finally:
        api.CloseHandle(handle)


def _destination_parent(
    root: Path,
    path: Path,
    parents: dict[Path, _FileStamp | None],
    opened: dict[Path, int | None],
    handles: ExitStack,
    created: list[Path] | None,
) -> int | None:
    for relative in reversed(path.parents):
        if relative in opened:
            continue
        directory = root / relative
        parent = opened[relative.parent]
        stamp = parents[relative]
        if stamp is None and created is not None:
            os.mkdir(_at(directory, parent), dir_fd=parent)
            created.append(relative)
            stamp = _lstat(directory, parent=parent)
            _real_dir(directory, stamp)
            parents[relative] = stamp
        if parent is None:
            handles.enter_context(_pin_windows_directory(directory))
            fd = None
        else:
            fd = os.open(directory.name, _dir_flags(), dir_fd=parent)
            handles.callback(os.close, fd)
        _verify_directory(directory, stamp, fd)
        opened[relative] = fd
    return opened[path.parent]


def _transaction_directory(
    root: Path, project_fd: int | None
) -> tuple[Path, int | None]:
    if project_fd is None:
        return Path(tempfile.mkdtemp(prefix=".ai-dotfiles-pi-", dir=root)), None
    name = f".ai-dotfiles-pi-{secrets.token_hex(12)}"
    os.mkdir(name, 0o700, dir_fd=project_fd)
    return root / name, os.open(name, _dir_flags(), dir_fd=project_fd)


@dataclass
class _WriteRoot:
    path: Path
    parents: dict[Path, _FileStamp | None]
    opened: dict[Path, int | None]
    created: list[Path] = field(default_factory=list)

    def pin_parent(self, path: Path, handles: ExitStack, *, create: bool) -> int | None:
        return _destination_parent(
            self.path,
            path,
            self.parents,
            self.opened,
            handles,
            self.created if create else None,
        )

    def assert_parents(self, path: Path) -> None:
        _assert_parents(self.path, path, self.parents)

    def remove_created(self, failures: list[str]) -> None:
        for path in reversed(self.created):
            try:
                parent = self.opened[path.parent]
                captured = _lstat(self.path / path, parent=parent)
                expected = self.parents[path]
                if (
                    captured is None
                    or expected is None
                    or captured.identity() != expected.identity()
                ):
                    raise ConfigError("directory changed since creation")
                os.rmdir(_at(self.path / path, parent), dir_fd=parent)
            except (AiDotfilesError, OSError) as exc:
                failures.append(f"{self.path / path}: {exc}")


@dataclass
class _StageDirectory:
    path: Path
    parent_fd: int | None
    fd: int | None
    stamp: _FileStamp | None
    recover: set[Path] = field(default_factory=set)


@dataclass(frozen=True)
class _StagedChange:
    root: _WriteRoot
    change: PiFileChange
    directory: _StageDirectory
    after: Path
    written: _Snapshot | None


def _stage_changes(
    writes: list[tuple[_WriteRoot, PiFileChange]],
    staging: dict[Path, _StageDirectory],
    handles: ExitStack,
    *,
    beside_destination: bool,
) -> list[_StagedChange]:
    staged = []
    for index, (root, change) in enumerate(writes):
        parent_path = root.path
        fd = root.opened[Path(".")]
        if beside_destination:
            root.assert_parents(change.path)
            fd = root.pin_parent(change.path, handles, create=change.after is not None)
            root.assert_parents(change.path)
            parent_path /= change.path.parent
        if parent_path not in staging:
            directory, stage_fd = _transaction_directory(parent_path, fd)
            stamp = (
                _FileStamp.from_stat(os.fstat(stage_fd))
                if stage_fd is not None
                else _lstat(directory)
            )
            staging[parent_path] = _StageDirectory(directory, fd, stage_fd, stamp)
            _stage(directory / ".gitignore", b"*\n", 0o600, stage_fd)
        stage = staging[parent_path]
        after, written = _stage_change(stage.path, stage.fd, index, change)
        staged.append(_StagedChange(root, change, stage, after, written))
    return staged


def _publish_transaction(
    writes: list[tuple[_WriteRoot, PiFileChange]],
    *,
    beside_destination: bool = False,
    validate: Callable[[], None] | None = None,
) -> None:
    staging: dict[Path, _StageDirectory] = {}
    applied: list[tuple[_StagedChange, _Publication]] = []
    roots = {root.path: root for root, _ in writes}
    cleanup = False
    handles = ExitStack()
    try:
        # Keep each captured leaf on the filesystem of its destination.
        staged = _stage_changes(
            writes,
            staging,
            handles,
            beside_destination=beside_destination,
        )
        for index, item in enumerate(staged):
            root, change, stage = item.root, item.change, item.directory
            parent = root.pin_parent(
                change.path, handles, create=item.written is not None
            )
            root.assert_parents(change.path)
            _assert_leaf(root.path, change.path, change.before, parent=parent)
            destination = root.path / change.path
            entry = _Publication(change.path, parent, written=item.written)
            applied.append((item, entry))
            if change.before.stamp is not None:
                held = stage.path / f"{index}.old"
                entry.held = held
                stage.recover.add(held)
                _move_leaf(destination, held, source_fd=parent, destination_fd=stage.fd)
                if not _matches_captured(held, change.before, stage.fd):
                    raise ConfigError(
                        f"Pi destination changed at publication: {change.path}"
                    )
            if item.written is not None:
                _publish_new(
                    item.after, destination, source_fd=stage.fd, destination_fd=parent
                )
                entry.published = True
            root.assert_parents(change.path)

        for item, entry in applied:
            if entry.held is not None and not _matches_captured(
                entry.held, item.change.before, item.directory.fd
            ):
                raise ConfigError(
                    f"Pi destination changed during publication: {entry.path}"
                )
            if beside_destination or validate is not None:
                destination = item.root.path / entry.path
                unchanged = (
                    _lstat(destination, parent=entry.parent) is None
                    if entry.written is None
                    else _matches_captured(destination, entry.written, entry.parent)
                )
                if not unchanged:
                    raise ConfigError(
                        f"Pi destination changed during publication: {entry.path}"
                    )
        for root in roots.values():
            # A parent may change after the last write to that particular directory.
            for path in root.opened:
                root.assert_parents(path / "child")
        if validate is not None:
            validate()
        cleanup = True
    except (
        AiDotfilesError,
        OSError,
        ValueError,
        RuntimeError,
        KeyboardInterrupt,
    ) as exc:
        failed: list[str] = []
        for index, (item, entry) in enumerate(reversed(applied)):
            stage = item.directory
            try:
                _undo_publication(
                    entry,
                    item.root.path / entry.path,
                    stage.path / f"{index}.undo",
                    stage.fd,
                    stage.recover,
                )
            except (AiDotfilesError, OSError) as error:
                failed.append(f"{entry.path}: {error}")
        # Remove staging before trying to remove newly created destination parents.
        retained = _clean_staging(staging, failed)
        if sys.platform == "win32":
            handles.close()
        for root in reversed(list(roots.values())):
            root.remove_created(failed)
        suffix = f"; rollback incomplete ({'; '.join(failed)})" if failed else ""
        if retained:
            suffix += f"; files retained at {', '.join(map(str, retained))}"
        if isinstance(exc, KeyboardInterrupt) and not suffix:
            raise
        message = (
            "Pi transaction interrupted"
            if isinstance(exc, KeyboardInterrupt)
            else str(exc)
        )
        raise LinkError(f"{message}{suffix}") from exc
    finally:
        try:
            if cleanup:
                failures: list[str] = []
                retained = _clean_staging(staging, failures, committed=True)
                if failures:
                    raise LinkError(
                        f"Pi transaction committed; cannot remove staging at "
                        f"{', '.join(map(str, retained))}: {'; '.join(failures)}"
                    )
        finally:
            handles.close()
            # Unexpected errors and interrupted rollback leave custody intact.
            for stage in staging.values():
                if stage.fd is not None:
                    os.close(stage.fd)


def _clean_staging(
    staging: dict[Path, _StageDirectory],
    failures: list[str],
    *,
    committed: bool = False,
) -> list[Path]:
    retained = []
    for stage in staging.values():
        if stage.fd is not None:
            os.close(stage.fd)
            stage.fd = None
        if stage.recover and not committed:
            retained.append(stage.path)
            continue
        try:
            current = _lstat(stage.path, parent=stage.parent_fd)
            if (
                current is None
                or stage.stamp is None
                or current.identity() != stage.stamp.identity()
            ):
                raise ConfigError("staging directory changed")
            shutil.rmtree(_at(stage.path, stage.parent_fd), dir_fd=stage.parent_fd)
        except (AiDotfilesError, OSError) as exc:
            failures.append(f"{stage.path}: {exc}")
            retained.append(stage.path)
    return retained


def _apply_changes(
    plan: PiPlan, changes: list[PiFileChange], project_fd: int | None
) -> None:
    parents = plan.parents.copy()
    _verify_directory(plan.root, parents[Path(".")], project_fd)
    root = _WriteRoot(plan.root, parents, {Path("."): project_fd})

    def validate() -> None:
        _assert_project_profile_distinct(plan.root)
        changed = {change.path for change in changes}
        for path, expected in plan.leaves.items():
            if path not in changed:
                root.assert_parents(path)
                _assert_leaf(plan.root, path, expected)
        _revalidate_pi_sources(plan)

    _publish_transaction([(root, change) for change in changes], validate=validate)


@contextmanager
def _project_write_lock(root: Path) -> Iterator[int | None]:
    """Serialize POSIX commits and pin the project root for native operations."""
    if sys.platform == "win32":
        with _pin_windows_directory(root):
            yield None
        return

    import fcntl

    fd = os.open(root, _dir_flags())
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


def _commit_plan(
    plan: PiPlan,
    manifest_path: Path,
    manifest_change: Sequence[str] | None,
    project_fd: int | None,
) -> list[PiFileChange]:
    if plan.layout.scope != "project":
        raise ConfigError("Expected a Pi project plan")
    _assert_project_profile_distinct(plan.root)
    changes = list(plan.changes)
    if manifest_change is not None:
        if plan.has_legacy_target or tuple(manifest_change) != plan.packages:
            raise ConfigError("Pi project manifest change does not match preflight")
        if plan.updated_manifest is not None:
            changes.append(
                PiFileChange(
                    manifest_path, plan.initial_manifest, plan.updated_manifest
                )
            )

    _assert_parents(plan.root, manifest_path, plan.parents)
    if manifest_change is None and plan.updated_manifest is not None:
        current = _snapshot(plan.root / manifest_path, read_file=True)
        # The legacy text-mode writer emits native line endings.
        if (
            not isinstance(current.content, bytes)
            or current.content.replace(b"\r\n", b"\n") != plan.updated_manifest
        ):
            raise ConfigError(f"Pi manifest changed after preflight: {manifest_path}")
    else:
        _assert_leaf(plan.root, manifest_path, plan.initial_manifest)
    _revalidate_pi_resources(plan, recheck_sources=bool(changes))
    if changes:
        _apply_changes(plan, changes, project_fd)
    return changes


def _revalidate_pi_resources(plan: PiPlan, *, recheck_sources: bool) -> None:
    for path, expected in plan.leaves.items():
        _assert_parents(plan.root, path, plan.parents)
        _assert_leaf(plan.root, path, expected)
    if recheck_sources:
        _revalidate_pi_sources(plan)


def _revalidate_pi_sources(plan: PiPlan) -> None:
    if not plan.enabled:
        return
    elements = parse_elements(list(plan.packages))
    skills, names = _collect_skills(elements, plan.catalog, plan.layout.skills)
    if skills != plan.skills:
        raise ConfigError("Pi skill sources changed after preflight")
    if (
        _collect_generated(elements, plan.catalog, skills, names, plan.layout)
        != plan.generated
    ):
        raise ConfigError("Pi agent or rule sources changed after preflight")
    _check_unmanaged_skill_names(plan.root, plan.layout.skills, names, plan.leaves)
    if (
        _collect_hooks(plan.storage_root, elements, scope=plan.layout.scope)
        != plan.hooks
    ):
        raise ConfigError("Pi hook sources changed after preflight")
    if _collect_mcp(plan.packages, plan.catalog, scope=plan.layout.scope) != plan.mcp:
        raise ConfigError("Pi MCP sources changed after preflight")


def apply_pi_project(
    plan: PiPlan,
    *,
    manifest_change: Sequence[str] | None = None,
) -> PiReport:
    """Publish the plan, committing a Pi-only package change as the last file."""
    manifest_path = project_manifest_path(plan.root).relative_to(plan.root)
    try:
        with _project_write_lock(plan.root) as project_fd:
            changes = _commit_plan(plan, manifest_path, manifest_change, project_fd)
    except (AiDotfilesError, OSError) as exc:
        recovery = (
            " Run 'ai-dotfiles install' to complete Pi installation."
            if plan.has_legacy_target
            else ""
        )
        raise LinkError(f"Pi installation failed: {exc}.{recovery}") from exc

    return PiReport(
        plan.report.resources,
        plan.report.drift,
        tuple(change.path for change in changes if change.path != manifest_path),
    )


def _assert_global_paths(plan: PiPlan, paths: _GlobalPaths) -> None:
    if pi_agent_dir() != paths.profile or paths.profile.resolve() != plan.root:
        raise ConfigError(f"Pi user profile changed after preflight: {paths.profile}")
    if (
        global_manifest_path().absolute() != paths.manifest
        or paths.manifest.parent.resolve() != paths.manifest_path.parent
    ):
        raise ConfigError(
            f"Pi manifest directory changed after preflight: {paths.manifest}"
        )
    _assert_user_profile_distinct(paths.profile, plan.root)


def _global_write_roots(
    plan: PiPlan, paths: _GlobalPaths, locks: ExitStack
) -> tuple[_WriteRoot, _WriteRoot]:
    snapshots: dict[Path, dict[Path, _FileStamp | None]] = {}
    for directory in (paths.profile_dirs, paths.manifest_dirs):
        parents = snapshots.setdefault(directory.anchor, {})
        parents.update(directory.parents)
    profile_prefix = plan.root.relative_to(paths.profile_dirs.anchor)
    profile_parents = snapshots[paths.profile_dirs.anchor]
    for path, stamp in plan.parents.items():
        relative = profile_prefix / path
        if relative in profile_parents:
            before = profile_parents[relative]
            if (before is None) != (stamp is None) or (
                before is not None
                and stamp is not None
                and before.identity() != stamp.identity()
            ):
                raise ConfigError(f"Pi profile changed before preflight: {plan.root}")
        profile_parents[relative] = stamp

    roots = {}
    for anchor, parents in sorted(snapshots.items()):
        root_fd = locks.enter_context(_project_write_lock(anchor))
        _verify_directory(anchor, parents[Path(".")], root_fd)
        roots[anchor] = _WriteRoot(anchor, parents, {Path("."): root_fd})
    return roots[paths.profile_dirs.anchor], roots[paths.manifest_dirs.anchor]


def _apply_pi_global(
    plan: PiPlan,
    paths: _GlobalPaths,
    manifest_mode: Literal["guarded", "legacy"],
    locks: ExitStack,
) -> PiReport:
    _assert_global_paths(plan, paths)
    profile, storage = _global_write_roots(plan, paths, locks)
    profile.assert_parents(plan.root.relative_to(profile.path) / "child")
    relative_manifest = paths.manifest_path.relative_to(storage.path)
    storage.assert_parents(relative_manifest)
    # Pin an existing manifest parent even when the file is written by a legacy target.
    manifest_parent = (
        storage.pin_parent(relative_manifest, locks, create=False)
        if storage.parents[relative_manifest.parent] is not None
        else None
    )
    manifest_before = _snapshot(
        paths.manifest_path,
        read_file=True,
        parent=manifest_parent,
    )
    if manifest_mode == "legacy" and plan.updated_manifest is not None:
        content = manifest_before.content
        if (
            not isinstance(content, bytes)
            or content.replace(b"\r\n", b"\n") != plan.updated_manifest
        ):
            raise ConfigError(
                f"Pi manifest changed after preflight: {paths.manifest_path}"
            )
    elif manifest_before != plan.initial_manifest:
        raise ConfigError(f"Pi manifest changed after preflight: {paths.manifest_path}")

    update_manifest = manifest_mode == "guarded" and plan.updated_manifest is not None
    _revalidate_pi_resources(
        plan, recheck_sources=bool(plan.changes or update_manifest)
    )
    prefix = plan.root.relative_to(profile.path)
    writes = [
        (profile, PiFileChange(prefix / change.path, change.before, change.after))
        for change in plan.changes
    ]
    changed = {change.path for change in plan.changes}
    if update_manifest:
        writes.append(
            (
                storage,
                PiFileChange(relative_manifest, manifest_before, plan.updated_manifest),
            )
        )

    def validate() -> None:
        _assert_global_paths(plan, paths)
        for path, expected in plan.leaves.items():
            if path in changed:
                continue
            relative = prefix / path
            profile.assert_parents(relative)
            parent = (
                profile.pin_parent(relative, locks, create=False)
                if profile.parents[relative.parent] is not None
                else None
            )
            _assert_leaf(profile.path, relative, expected, parent=parent)
            profile.assert_parents(relative)
        if not update_manifest:
            storage.assert_parents(relative_manifest)
            _assert_leaf(
                storage.path, relative_manifest, manifest_before, parent=manifest_parent
            )
        _revalidate_pi_sources(plan)

    if writes:
        _publish_transaction(writes, beside_destination=True, validate=validate)
    return PiReport(
        plan.report.resources,
        plan.report.drift,
        tuple(change.path for change in plan.changes),
    )


def publish_pi_global_manifest(plan: PiPlan) -> None:
    """Commit a mixed-target manifest update before the legacy targets write."""
    paths = plan.global_paths
    if paths is None:
        raise ConfigError("Expected a Pi user profile plan")
    if plan.updated_manifest is None:
        return
    try:
        with ExitStack() as locks:
            _assert_global_paths(plan, paths)
            _, storage = _global_write_roots(plan, paths, locks)
            change = PiFileChange(
                paths.manifest_path.relative_to(storage.path),
                plan.initial_manifest,
                plan.updated_manifest,
            )
            _publish_transaction(
                [(storage, change)],
                beside_destination=True,
                validate=lambda: _assert_global_paths(plan, paths),
            )
    except (AiDotfilesError, OSError, RuntimeError) as exc:
        raise LinkError(f"Pi manifest update failed: {exc}") from exc


def apply_pi_global(
    plan: PiPlan, *, manifest_mode: Literal["guarded", "legacy"] = "guarded"
) -> PiReport:
    """Publish a user profile plan, committing a guarded manifest update last."""
    if plan.global_paths is None:
        raise ConfigError("Expected a Pi user profile plan")
    try:
        with ExitStack() as locks:
            return _apply_pi_global(plan, plan.global_paths, manifest_mode, locks)
    except (AiDotfilesError, OSError, RuntimeError) as exc:
        recovery = (
            " Run 'ai-dotfiles install -g' to complete Pi installation."
            if manifest_mode == "legacy"
            else ""
        )
        raise LinkError(f"Pi installation failed: {exc}.{recovery}") from exc
