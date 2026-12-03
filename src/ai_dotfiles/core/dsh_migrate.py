"""Read fresh project-local Claude sources and plan faithful DSH migration.

One layout has one catalog/local install plan. The local registry retains only
provenance for lifecycle consumers; its stored values are never activation input.
Owned merged JSON exposes a guarded projection instead of reusing catalog data.
The current path-only native collectors cannot consume that projection, so it is
explicitly held pending their guarded-value integration, without disk snapshots.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from ai_dotfiles.core import (
    claude_copy,
    codex_config,
    codex_hooks,
    codex_install,
    codex_layout,
    codex_local_registry,
    codex_rules,
    manifest,
    mcp_ownership,
    paths,
    settings_merge,
    settings_ownership,
    symlinks,
)
from ai_dotfiles.core.catalog_admission import preflight_codex_pairs
from ai_dotfiles.core.codex_layout import CodexLayout
from ai_dotfiles.core.codex_targets import (
    CodexPair,
    CodexRulePlan,
    iter_codex_pairs,
    iter_codex_rule_plans,
)
from ai_dotfiles.core.dependencies import (
    read_depends,
    resolve_transitive,
    topological_sort,
)
from ai_dotfiles.core.dsh_admission import (
    refused_diagnostics,
    require_admission,
    skipped_diagnostics,
)
from ai_dotfiles.core.dsh_config import (
    DshConfigPlan,
    DshConfigSource,
    attach_dsh_config_outputs,
    collect_dsh_config_sources,
    collect_dsh_configuration,
    compose_dsh_configuration,
)
from ai_dotfiles.core.dsh_hooks import (
    DshHookPlan,
    DshHookSource,
    attach_dsh_hook_outputs,
    collect_dsh_hooks,
)
from ai_dotfiles.core.dsh_install import (
    DshInstallPlan,
    DshOutput,
    InstallMode,
    RenderResult,
    apply_dsh_install,
    collect_dsh_elements,
    plan_dsh_install,
    preflight_dsh_install,
    read_dsh_inventory,
)
from ai_dotfiles.core.dsh_layout import DshLayout, global_layout, project_layout
from ai_dotfiles.core.dsh_local_registry import (
    DSH_LOCAL_GENERATOR_VERSION,
    DshLocalRegistry,
    guard_local_path,
    load_dsh_local_registry,
    save_dsh_local_registry,
    validate_dsh_local_registry,
)
from ai_dotfiles.core.dsh_native import native_frontmatter_failure
from ai_dotfiles.core.dsh_permissions import merge_permission_policies
from ai_dotfiles.core.dsh_render import (
    DshAgentPayload,
    DshDiagnostic,
    DshProvenance,
    DshRenderResult,
    DshRulePayload,
    DshSkillPayload,
    render_agent,
    render_rule,
    validate_skill,
)
from ai_dotfiles.core.dsh_targets import project_target_plan
from ai_dotfiles.core.elements import (
    Element,
    ElementType,
    parse_element,
    parse_elements,
    resolve_target_paths,
)
from ai_dotfiles.core.errors import (
    AiDotfilesError,
    ConfigError,
    ElementError,
    LinkError,
    SourceError,
)
from ai_dotfiles.core.local_discovery import (
    is_catalog_managed_path,
    iter_local_elements,
)
from ai_dotfiles.core.mcp_merge import collect_mcp_fragments
from ai_dotfiles.core.pi_install import (
    PiGlobalManifestSnapshot,
    PiGlobalManifestUpdate,
    PiPlan,
    PiReport,
    apply_pi_global,
    apply_pi_project,
    pi_global_applicable,
    plan_pi_global,
    plan_pi_project,
    read_pi_global_manifest,
)
from ai_dotfiles.core.settings_merge import strip_owned
from ai_dotfiles.core.shared_instructions import project_instruction_plan
from ai_dotfiles.core.targets import Target
from ai_dotfiles.scaffold.generator import generate_element_from_template

if TYPE_CHECKING:
    from ai_dotfiles.core.dsh_reconcile import DshReconcilePlan, DshReconcileReport

Classification = Literal["MECHANICAL", "REFACTOR", "MANUAL"]
LocalSourceKind = Literal["settings", "mcp", "hooks"]


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    ).encode()


@dataclass(frozen=True)
class DshSourceGuard:
    """Original file or absent ownership ledger observed during discovery."""

    path: Path
    source_sha256: str | None


@dataclass(frozen=True)
class DshLocalSource:
    """Fresh original and supported projection, never a stored aggregate.

    value strips only ledger-proven catalog permissions/hooks, MCP allowlist
    contributions or MCP servers.
    unproven_fields names retained aggregate fields whose user origin cannot be
    reconstructed. Consumers must exclude these fields and keep their diagnostic
    restriction; equality with a current catalog fragment is not origin proof.
    requires_value_input identifies ledger-backed input that collectors must
    consume through the freshly guarded projection instead of its aggregate.
    """

    path: Path
    kind: LocalSourceKind
    provenance: DshProvenance
    original_value: dict[str, object]
    value: dict[str, object]
    guards: tuple[DshSourceGuard, ...]
    requires_value_input: bool
    unproven_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class DshMigrationAction:
    source: Path
    kind: str
    element: str
    strategy: str
    classification: Classification
    status: str
    diagnostics: tuple[DshDiagnostic, ...] = ()


@dataclass(frozen=True)
class DshLocalInputs:
    """Typed fresh producer boundary for migration, reconcile and launch.

    install is already the ONE catalog/local plan for layout. raw_sources retain
    guarded originals/projections; config_sources/hook_sources contain only raw
    inputs the existing path-only collectors can faithfully consume. Commands
    have their own flat native outputs and never sweep the command directory.
    Catalog consumers retain complete observed_raw_sources separately from the
    registered subset eligible for activation, including original registry bytes.
    """

    layout: DshLayout
    install: DshInstallPlan
    raw_sources: tuple[DshLocalSource, ...]
    config_sources: tuple[DshConfigSource, ...]
    hook_sources: tuple[DshHookSource, ...]
    commands: tuple[DshRenderResult[DshSkillPayload], ...]
    local_results: tuple[RenderResult, ...]
    actions: tuple[DshMigrationAction, ...]
    guards: tuple[DshSourceGuard, ...]
    observed_raw_sources: tuple[DshLocalSource, ...] | None = None

    @property
    def current_source_keys(self) -> frozenset[str]:
        assert self.layout.project_root is not None
        return frozenset(
            str(action.source.relative_to(self.layout.project_root))
            for action in self.actions
        )

    @property
    def diagnostics(self) -> tuple[DshDiagnostic, ...]:
        return tuple(item for action in self.actions for item in action.diagnostics)


@dataclass(frozen=True)
class DshMigrationPlan:
    inputs: DshLocalInputs
    install: DshInstallPlan
    config: DshConfigPlan
    hooks: DshHookPlan
    registry: DshLocalRegistry

    @property
    def skipped(self) -> tuple[DshDiagnostic, ...]:
        return skipped_diagnostics(self.diagnostics)

    @property
    def partial(self) -> bool:
        return bool(self.skipped)

    @property
    def diagnostics(self) -> tuple[DshDiagnostic, ...]:
        return (
            *self.inputs.diagnostics,
            *self.config.diagnostics,
            *self.config.permissions.diagnostics,
            *self.hooks.diagnostics,
            *(item for _, item in self.install.source_errors),
        )

    @property
    def blocked(self) -> bool:
        # A MANUAL agent/rule stays recorded and produces no native contribution.
        # Unsupported config/hooks must not silently release a partial guard.
        return self.config.blocked or self.hooks.blocked

    @property
    def retired_source_keys(self) -> frozenset[str]:
        """Previously recorded originals absent from current discovery."""
        return frozenset(self.registry.sources) - self.inputs.current_source_keys

    @property
    def retired_output_keys(self) -> frozenset[str]:
        """Local output custody absent from the merged fresh desired plan."""
        return (
            frozenset(
                key
                for source in self.registry.sources.values()
                for key in cast(list[str], source["outputs"])
            )
            - self.install.desired_output_keys
        )


@dataclass(frozen=True)
class DshMigrateReport:
    actions: tuple[DshMigrationAction, ...]
    diagnostics: tuple[DshDiagnostic, ...]
    plan: DshMigrationPlan
    changed_paths: tuple[Path, ...] = ()
    dry_run: bool = False

    @property
    def skipped(self) -> tuple[DshDiagnostic, ...]:
        return skipped_diagnostics(self.diagnostics)

    @property
    def partial(self) -> bool:
        return bool(self.skipped)


def _guard_file(project_root: Path, path: Path) -> DshSourceGuard:
    guard_local_path(project_root, path)
    try:
        return DshSourceGuard(
            path,
            _sha(path.read_bytes()) if path.exists() or path.is_symlink() else None,
        )
    except OSError as exc:
        raise LinkError(f"Cannot read local DSH original/ownership: {path}") from exc


def read_dsh_local_source(
    project_root: Path, source: DshLocalSource
) -> dict[str, object]:
    """Return a fresh user-only projection after proving original and ledger bytes.

    This is the common config/hooks value boundary. Recorded registry values and
    caller-mutated projections never authorize activation; ambiguous aggregate
    fields remain excluded and must retain their blocking source diagnostics.
    """
    root = project_root.absolute()
    for guard in source.guards:
        if _guard_file(root, guard.path) != guard:
            raise LinkError(f"Local DSH original/ownership changed: {guard.path}")
    fresh = next(
        (item for item in _local_json_sources(root) if item.path == source.path), None
    )
    if fresh != source:
        raise LinkError(f"Local DSH projection changed after planning: {source.path}")
    return {
        key: deepcopy(value)
        for key, value in source.value.items()
        if key not in source.unproven_fields
    }


def verify_dsh_local_inputs(inputs: DshLocalInputs) -> None:
    """Prove original/ledger bytes and local bundle containment before writes."""
    assert inputs.layout.project_root is not None
    root = inputs.layout.project_root
    fresh = {source.path: source for source in _local_json_sources(root)}
    observed = inputs.observed_raw_sources
    if observed is None:
        observed = inputs.raw_sources
    if set(fresh) != {source.path for source in observed}:
        raise LinkError("Local DSH original JSON source set changed after planning")
    for guard in inputs.guards:
        current = _guard_file(root, guard.path)
        if current != guard:
            raise LinkError(f"Local DSH original/ownership changed: {guard.path}")
    for source in (*observed, *inputs.raw_sources):
        if fresh.get(source.path) != source:
            raise LinkError(
                f"Local DSH projection changed after planning: {source.path}"
            )
    for result in inputs.local_results:
        path = result.provenance.source
        guard_local_path(root, path)
        if isinstance(result.payload, DshSkillPayload):
            guard_local_path(root, result.payload.directory, tree=True)


def _read_json(path: Path) -> dict[str, object]:
    try:
        value = json.loads(path.read_bytes())
        _json(value)
    except (OSError, ValueError, UnicodeError) as exc:
        raise ConfigError(f"Cannot read local DSH original {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ConfigError(f"Local DSH source must be a JSON object: {path}")
    return cast(dict[str, object], value)


def _local_json_sources(root: Path) -> tuple[DshLocalSource, ...]:
    claude = paths.project_claude_dir(root)
    result = []
    for path, kind in (
        (claude / "settings.json", "settings"),
        (claude / "settings.local.json", "settings"),
        (root / ".mcp.json", "mcp"),
        (claude / "hooks.json", "hooks"),
    ):
        if not path.exists() and not path.is_symlink():
            continue
        guard = _guard_file(root, path)
        original = _read_json(path)
        value = deepcopy(original)
        ledger: Path | None = None
        unproven: tuple[str, ...] = ()
        if path == claude / "settings.json":
            ledger = settings_ownership.ownership_path(claude)
            guard_local_path(root, ledger)
            if ledger.exists():
                value = strip_owned(
                    value, settings_ownership.load_settings_ownership(claude)
                )
                proven_fields = {"permissions", "hooks"}
                allowlist_ownership = (
                    settings_ownership.load_enabled_mcpjson_servers_ownership(claude)
                )
                if allowlist_ownership is not None:
                    user_allowlist = allowlist_ownership.project(
                        original.get("enabledMcpjsonServers")
                    )
                    if user_allowlist is not None:
                        proven_fields.add("enabledMcpjsonServers")
                        if user_allowlist:
                            value["enabledMcpjsonServers"] = user_allowlist
                        else:
                            value.pop("enabledMcpjsonServers", None)
                unproven = tuple(sorted(original.keys() - proven_fields))
        elif kind == "mcp":
            ledger = mcp_ownership.ownership_path(claude)
            guard_local_path(root, ledger)
            if ledger.exists():
                owned = mcp_ownership.load_ownership(claude)
                servers = value.get("mcpServers")
                if isinstance(servers, dict):
                    value["mcpServers"] = {
                        name: server
                        for name, server in servers.items()
                        if name not in owned
                    }
        guards = (guard,) + ((_guard_file(root, ledger),) if ledger else ())
        relative = str(path.relative_to(root))
        result.append(
            DshLocalSource(
                path,
                cast(LocalSourceKind, kind),
                DshProvenance(
                    path,
                    "local",
                    relative,
                    cast(str, guard.source_sha256),
                    DSH_LOCAL_GENERATOR_VERSION,
                ),
                original,
                value,
                guards,
                ledger is not None and ledger.exists(),
                unproven,
            )
        )
    return tuple(result)


def _classification(result: RenderResult) -> Classification:
    if result.status == "MANUAL":
        return "MANUAL"
    if result.status == "DEFERRED" or result.diagnostics:
        return "REFACTOR"
    return "MECHANICAL"


def _command_result(
    source: Path, metadata: Mapping[str, object] | None
) -> DshRenderResult[DshSkillPayload]:
    result = validate_skill(
        source,
        origin="local",
        element=f"command:{source.stem}",
        native_frontmatter=metadata,
    )
    if result.status != "READY":
        return result
    assert result.payload is not None and result.payload.invocation is not None
    diagnostics = list(result.diagnostics)
    if result.payload.invocation["modelInvocable"]:
        diagnostics.append(
            DshDiagnostic(
                "COMMAND_ACTIVATION_UNPROVEN",
                "local",
                result.provenance.element,
                "disable-model-invocation",
                "Command requires explicit on-demand semantics "
                "(disable-model-invocation: true); model activation cannot be inferred",
            )
        )
    # Claude command substitutions are executable/import semantics, not prose.
    if "!`" in result.payload.body or re.search(
        r"\$(?:ARGUMENTS|[0-9]+)|\$\{CLAUDE_PLUGIN_ROOT\}|(?:^|\s)@\S+",
        result.payload.body,
    ):
        diagnostics.append(
            DshDiagnostic(
                "COMMAND_EXECUTION_UNMAPPED",
                "local",
                result.provenance.element,
                "body",
                "Command shell substitution, arguments or imports "
                "require manual adaptation",
            )
        )
    if any(item.blocking for item in diagnostics):
        return replace(
            result,
            payload=None,
            diagnostics=tuple(diagnostics),
            status="MANUAL",
            native_name=result.payload.name,
        )
    return result


def merge_dsh_local_install(
    catalog: DshInstallPlan, local: DshInstallPlan
) -> DshInstallPlan:
    """Merge one layout before composition; refuse same-scope name collisions."""
    if catalog.layout != local.layout or local.layout.project_root is None:
        raise ConfigError(
            "Local DSH migration is project-only and requires one matching layout"
        )
    for field_name in ("skills", "agents", "rules"):
        seen: set[str] = set()
        for result in (*getattr(catalog, field_name), *getattr(local, field_name)):
            if result.status == "READY" and result.payload is not None:
                name = result.payload.name
                if name in seen:
                    raise ConfigError(
                        f"Catalog/local DSH {field_name} name collision: {name}"
                    )
                seen.add(name)
    plan = plan_dsh_install(
        local.layout,
        skills=(*catalog.skills, *local.skills),
        agents=(*catalog.agents, *local.agents),
        rules=(*catalog.rules, *local.rules),
        resources=(*catalog.resources, *local.resources),
        permissions=merge_permission_policies((catalog.permissions, local.permissions)),
        instructions=catalog.instructions,
        strict=catalog.strict or local.strict,
        source_errors=(*catalog.source_errors, *local.source_errors),
    )
    # Retain source link/copy modes and externally attached producer outputs.
    retained: dict[Path, DshOutput] = {}
    for output in (*catalog.outputs, *local.outputs):
        prior = retained.get(output.path)
        if prior is not None and prior != output:
            raise ConfigError(f"Conflicting catalog/local DSH output: {output.path}")
        retained[output.path] = output
    return replace(
        plan,
        outputs=tuple(retained.values()),
        activation_diagnostics=(
            *catalog.activation_diagnostics,
            *local.activation_diagnostics,
        ),
        rejected_skill_sources=(
            *catalog.rejected_skill_sources,
            *local.rejected_skill_sources,
        ),
        rejected_skill_paths=(
            *catalog.rejected_skill_paths,
            *local.rejected_skill_paths,
        ),
    )


def collect_dsh_local_inputs(
    project_root: Path,
    *,
    manifest_packages: Iterable[str] | None = None,
    catalog_plan: DshInstallPlan | None = None,
    mode: InstallMode = "link",
    native_frontmatter: Mapping[Path, Mapping[str, object]] | None = None,
    registered_only: bool = False,
    strict: bool = False,
) -> DshLocalInputs:
    """Discover fresh originals without snapshots, profiles or runtime writes.

    DEFERRED metadata is retried by calling this function with results from the
    public native_frontmatter parser. Its original-path keys are unchanged.
    registered_only selects existing registry keys before rendering, while all
    observed originals/ledgers and registry presence remain guarded. Full local
    migration and reconciliation keep their default discovery policy.
    """
    root = project_root.absolute()
    layout = project_layout(root)
    if catalog_plan is not None and catalog_plan.layout != layout:
        raise ConfigError("Local DSH migration is project-only; catalog layout differs")
    registry_guard = _guard_file(root, layout.local_registry_path)
    registry = load_dsh_local_registry(root)
    selected = frozenset(registry.sources) if registered_only else None
    if catalog_plan is None and any(
        part["origin"] not in ("local", "builtin")
        for record in read_dsh_inventory(layout).records.values()
        for part in record["provenance"]
    ):
        raise ConfigError(
            "Existing catalog DSH contributions require a fresh merged catalog plan"
        )
    claude = paths.project_claude_dir(root)
    guard_local_path(root, claude)
    metadata = native_frontmatter or {}
    skills: list[DshRenderResult[DshSkillPayload]] = []
    agents: list[DshRenderResult[DshAgentPayload]] = []
    rules: list[DshRenderResult[DshRulePayload]] = []
    actions: list[DshMigrationAction] = []
    source_errors: list[tuple[Path, DshDiagnostic]] = []
    guards = [
        registry_guard,
        *(_guard_file(root, root / source) for source in registry.sources),
        _guard_file(root, codex_local_registry.registry_path(root)),
        _guard_file(root, claude / ".ai-dotfiles-copies.json"),
        *(
            _guard_file(root, path)
            for path in (
                claude / "settings.json",
                claude / "settings.local.json",
                claude / "hooks.json",
                root / ".mcp.json",
                settings_ownership.ownership_path(claude),
                mcp_ownership.ownership_path(claude),
            )
        ),
    ]
    results: list[RenderResult] = []
    eligible = {
        element.source_path
        for element in iter_local_elements(
            root, manifest_packages=None if registered_only else manifest_packages
        )
    }
    for element in iter_local_elements(root):
        path = element.source_path
        original = path / "SKILL.md" if element.type is ElementType.SKILL else path
        recorded = registry.sources.get(str(original.relative_to(root)))
        if path not in eligible and not (
            recorded is not None
            and recorded["kind"] == element.type.value
            and recorded["element"] == element.raw
        ):
            continue
        guards.append(_guard_file(root, original))
        if selected is not None and str(original.relative_to(root)) not in selected:
            continue
        guard_local_path(root, path, tree=element.type is ElementType.SKILL)
        try:
            if element.type is ElementType.SKILL:
                path /= "SKILL.md"
                rendered: RenderResult = validate_skill(
                    path,
                    origin="local",
                    element=element.raw,
                    native_frontmatter=metadata.get(path),
                )
                rendered = native_frontmatter_failure(
                    cast(DshRenderResult[DshSkillPayload], rendered), native_frontmatter
                )
                skills.append(rendered)
            elif element.type is ElementType.AGENT:
                rendered = render_agent(
                    path,
                    origin="local",
                    element=element.raw,
                    native_frontmatter=metadata.get(path),
                )
                rendered = native_frontmatter_failure(rendered, native_frontmatter)
                agents.append(rendered)
            else:
                rendered = render_rule(
                    path,
                    origin="local",
                    element=element.raw,
                    native_frontmatter=metadata.get(path),
                )
                rendered = native_frontmatter_failure(rendered, native_frontmatter)
                rules.append(rendered)
        except SourceError as exc:
            if element.type is ElementType.RULE:
                raise
            diagnostic = DshDiagnostic(
                "SOURCE_UNAVAILABLE", "local", element.raw, "source", str(exc)
            )
            source_errors.append((path, diagnostic))
            actions.append(
                DshMigrationAction(
                    path,
                    element.type.value,
                    element.raw,
                    "native-" + element.type.value,
                    "MANUAL",
                    "MANUAL",
                    (diagnostic,),
                )
            )
            continue
        guards.append(_guard_file(root, path))
        results.append(rendered)
        actions.append(
            DshMigrationAction(
                path,
                element.type.value,
                element.raw,
                "native-" + element.type.value,
                _classification(rendered),
                rendered.status,
                rendered.diagnostics,
            )
        )
    commands = []
    command_outputs = []
    directory = claude / "commands"
    if directory.is_dir():
        guard_local_path(root, directory)
        for command_source in sorted(directory.rglob("*.md")):
            if any(
                part.startswith(".")
                for part in command_source.relative_to(directory).parts
            ) or is_catalog_managed_path(command_source, root):
                continue
            guards.append(_guard_file(root, command_source))
            if (
                selected is not None
                and str(command_source.relative_to(root)) not in selected
            ):
                continue
            guard_local_path(root, command_source)
            command = native_frontmatter_failure(
                _command_result(command_source, metadata.get(command_source)),
                native_frontmatter,
            )
            commands.append(command)
            guards.append(_guard_file(root, command_source))
            actions.append(
                DshMigrationAction(
                    command_source,
                    "command",
                    command.provenance.element,
                    "native-on-demand-skill",
                    _classification(command),
                    command.status,
                    command.diagnostics,
                )
            )
            if command.status == "READY":
                assert command.payload is not None
                command_outputs.append(
                    DshOutput(
                        layout.skills_dir / f"{command.payload.name}.md",
                        "generated",
                        (command.provenance,),
                        {
                            "local": DSH_LOCAL_GENERATOR_VERSION,
                            "render": command.provenance.generator,
                        },
                        content=command_source.read_bytes(),
                    )
                )
    observed_raw_sources = _local_json_sources(root)
    for source in observed_raw_sources:
        guards.extend(source.guards)
    raw_sources = tuple(
        source
        for source in observed_raw_sources
        if selected is None or str(source.path.relative_to(root)) in selected
    )
    config_sources = []
    hook_sources = []
    for source in raw_sources:
        guards.extend(source.guards)
        diagnostics = []
        for field_name in source.unproven_fields:
            diagnostics.append(
                DshDiagnostic(
                    "LOCAL_ORIGINAL_UNPROVEN",
                    "local",
                    source.provenance.element,
                    field_name,
                    "Claude ownership ledger does not prove this aggregate "
                    "field's current projection; it has no provable "
                    "original local-user origin",
                )
            )
        actions.append(
            DshMigrationAction(
                source.path,
                source.kind,
                source.provenance.element,
                "native-configuration",
                (
                    "MANUAL"
                    if source.unproven_fields
                    else "REFACTOR" if diagnostics else "MECHANICAL"
                ),
                "HELD" if diagnostics else "READY",
                tuple(diagnostics),
            )
        )
        if source.kind == "hooks":
            hook_sources.append(
                DshHookSource(
                    source.path,
                    "project",
                    "local",
                    source.provenance.element,
                    local_source=source,
                )
            )
        else:
            config_sources.append(
                DshConfigSource(
                    source.path,
                    source.kind,
                    "project",
                    "local",
                    source.provenance.element,
                    root,
                    local_source=source,
                )
            )
    local = plan_dsh_install(
        layout,
        skills=skills,
        agents=agents,
        rules=rules,
        mode=mode,
        strict=strict,
        source_errors=source_errors,
    )
    local = replace(
        local,
        outputs=(*local.outputs, *command_outputs),
        activation_diagnostics=tuple(
            item for result in commands for item in result.diagnostics
        ),
        rejected_skill_sources=tuple(
            result.provenance.source for result in commands if result.status != "READY"
        ),
        rejected_skill_paths=tuple(
            layout.skills_dir / f"{name}.md"
            for result in commands
            if result.status != "READY"
            for name in {
                result.provenance.source.stem,
                result.native_name,
                result.payload.name if result.payload is not None else None,
            }
            if name is not None
        ),
    )
    local.require_activatable()
    install = (
        merge_dsh_local_install(catalog_plan, local)
        if catalog_plan is not None
        else local
    )
    names = [
        result.payload.name
        for result in (*install.skills, *commands)
        if result.status == "READY" and result.payload is not None
    ]
    if len(names) != len(set(names)):
        raise ConfigError("Catalog/local DSH skill/command name collision")
    inputs = DshLocalInputs(
        layout,
        install,
        raw_sources,
        tuple(config_sources),
        tuple(hook_sources),
        tuple(commands),
        tuple(results),
        tuple(actions),
        tuple(dict.fromkeys(guards)),
        observed_raw_sources if registered_only else None,
    )
    verify_dsh_local_inputs(inputs)
    return inputs


def _registry_for(
    inputs: DshLocalInputs,
    install: DshInstallPlan,
    config: DshConfigPlan,
    hooks: DshHookPlan,
) -> DshLocalRegistry:
    assert inputs.layout.project_root is not None
    root = inputs.layout.project_root
    previous = load_dsh_local_registry(root)
    sources = deepcopy(previous.sources)
    blocks = deepcopy(previous.rule_blocks)
    original_by_path = {source.path: source for source in inputs.raw_sources}
    for action in inputs.actions:
        source = action.source
        original = original_by_path.get(source)
        part_outputs = [
            output
            for output in install.outputs
            if any(part.source == source for part in output.provenance)
        ]
        contributions = [
            part.name
            for part in config.contributions
            if any(provenance.source == source for provenance in part.provenance)
        ]
        if any(part.source == source for part in hooks.provenance) and hooks.hooks:
            contributions.append("hooks")
        key = str(source.relative_to(root))
        prior = sources.get(key, {})
        desired_outputs = sorted(
            str(output.path.relative_to(inputs.layout.dsh_dir))
            for output in part_outputs
        )
        record: dict[str, object] = {
            "source": key,
            "source_sha256": _sha(source.read_bytes()),
            "generator": DSH_LOCAL_GENERATOR_VERSION,
            "kind": action.kind,
            "element": action.element,
            "classification": action.classification,
            "status": action.status,
            "diagnostics": [asdict(item) for item in action.diagnostics],
            "outputs": sorted(
                set(cast(list[str], prior.get("outputs", []))) | set(desired_outputs)
            ),
            "desired_outputs": desired_outputs,
            "resources": sorted(
                set(cast(list[str], prior.get("resources", [])))
                | {
                    str(output.path.relative_to(inputs.layout.dsh_dir))
                    for output in part_outputs
                    if output.source is not None
                }
            ),
            "contributions": sorted(
                set(cast(list[str], prior.get("contributions", [])))
                | set(contributions)
            ),
            "desired_contributions": sorted(set(contributions)),
            "guards": [
                {
                    "source": str(guard.path.relative_to(root)),
                    "source_sha256": guard.source_sha256,
                }
                for guard in (original.guards if original else inputs.guards)
                if guard.path == source
                or (original is not None and guard.path != source)
            ],
            "provenance": [
                part.as_dict()
                for output in part_outputs
                for part in output.provenance
                if part.source == source
            ],
            "output_generators": {
                **cast(dict[str, object], prior.get("output_generators", {})),
                **{
                    str(
                        output.path.relative_to(inputs.layout.dsh_dir)
                    ): output.generators
                    for output in part_outputs
                },
            },
        }
        if original is not None:
            record.update(
                value=deepcopy(original.value),
                unproven_fields=list(original.unproven_fields),
                requires_value_input=original.requires_value_input,
            )
        sources[key] = record
    for result in inputs.install.shared_rules:
        if result in inputs.local_results:
            assert result.payload is not None
            names = blocks.setdefault("AGENTS.md", [])
            if result.payload.name not in names:
                names.append(result.payload.name)
    registry = DshLocalRegistry(sources, blocks)
    validate_dsh_local_registry(root, registry)
    return registry


def plan_dsh_migration(
    inputs: DshLocalInputs,
    *,
    config_sources: Sequence[DshConfigSource] = (),
    hook_sources: Sequence[DshHookSource] = (),
    strict: bool = False,
) -> DshMigrationPlan:
    """Compose raw sources once, with exactly one combined hook contribution.

    External sources are original catalog/global inputs, not merged snapshots.
    Guarded local projections join the same public config/hooks collectors.
    """
    verify_dsh_local_inputs(inputs)
    sources = (*config_sources, *inputs.config_sources)
    hooks = collect_dsh_hooks(
        (*sources, *hook_sources, *inputs.hook_sources),
        inputs.layout,
        project_root=inputs.layout.project_root,
        install_plans=(inputs.install,),
    )
    assert inputs.layout.project_root is not None
    for resource in hooks.resources:
        if resource.provenance.origin == "local":
            guard_local_path(inputs.layout.project_root, resource.source, tree=True)
    contribution = (
        None if strict and hooks.blocked else hooks.contribution(strict=strict)
    )
    contributions = (contribution,) if contribution is not None else ()
    config = collect_dsh_configuration(
        sources, inputs.layout, contributions=contributions, strict=strict
    )
    install = inputs.install
    if not refused_diagnostics(
        (*config.diagnostics, *config.permissions.diagnostics, *hooks.diagnostics),
        strict=strict,
    ):
        assert inputs.layout.project_root is not None
        config = compose_dsh_configuration(
            config,
            (install,),
            target_plans=(project_target_plan(inputs.layout.project_root),),
        )
        if hooks.sources:
            install = attach_dsh_hook_outputs(install, hooks, strict=strict)
        install = attach_dsh_config_outputs(install, config)
        # Config's path-only producer knows JSON contributions; add the rendered
        # original provenance used by its aggregate rows. Empty compositions use
        # the actual builtin bridge/audit provenance instead of an empty ledger.
        rendered_provenance = tuple(
            result.provenance
            for result in (*install.skills, *install.agents, *install.rules)
        ) + tuple(result.provenance for result in inputs.commands)
        builtin_provenance = next(
            output.provenance
            for output in install.outputs
            if output.path == inputs.layout.bridge_path
        )
        install = replace(
            install,
            outputs=tuple(
                (
                    replace(
                        output,
                        provenance=tuple(
                            dict.fromkeys((*output.provenance, *rendered_provenance))
                        )
                        or builtin_provenance,
                    )
                    if output.path
                    in (inputs.layout.config_path, inputs.layout.patch_path)
                    else output
                )
                for output in install.outputs
            ),
        )
    # Config/hook diagnostics classify each local original, including exact field.
    actions = []
    for action in inputs.actions:
        diagnostics = tuple(
            item
            for item in (
                *config.diagnostics,
                *config.permissions.diagnostics,
                *hooks.diagnostics,
            )
            if item.origin == "local" and item.element == action.element
        )
        if diagnostics:
            action = replace(
                action,
                classification=(
                    "MANUAL"
                    if any(item.blocking for item in diagnostics)
                    else "REFACTOR"
                ),
                status=(
                    "MANUAL"
                    if any(item.blocking for item in diagnostics)
                    else action.status
                ),
                diagnostics=(*action.diagnostics, *diagnostics),
            )
        actions.append(action)
    inputs = replace(inputs, actions=tuple(actions))
    registry = _registry_for(inputs, install, config, hooks)
    return DshMigrationPlan(inputs, install, config, hooks, registry)


def migrate_to_dsh(
    project_root: Path,
    *,
    manifest_packages: Iterable[str] | None = None,
    catalog_plan: DshInstallPlan | None = None,
    config_sources: Sequence[DshConfigSource] = (),
    hook_sources: Sequence[DshHookSource] = (),
    mode: InstallMode = "link",
    native_frontmatter: Mapping[Path, Mapping[str, object]] | None = None,
    dry_run: bool = False,
    strict: bool = False,
) -> DshMigrateReport:
    """Project-only migration; dry-run writes zero bytes, including snapshots."""
    inputs = collect_dsh_local_inputs(
        project_root,
        manifest_packages=manifest_packages,
        catalog_plan=catalog_plan,
        mode=mode,
        native_frontmatter=native_frontmatter,
        strict=strict,
    )
    plan = plan_dsh_migration(
        inputs, config_sources=config_sources, hook_sources=hook_sources, strict=strict
    )
    changed: tuple[Path, ...] = ()
    preflight_dsh_install(plan.install)
    if not dry_run:
        require_admission(
            plan.diagnostics,
            strict=strict,
            context="Cannot activate local DSH migration",
        )
        verify_dsh_local_inputs(plan.inputs)
        validate_dsh_local_registry(project_root, plan.registry)
        preflight_dsh_install(plan.install)
        result = apply_dsh_install(plan.install, strict=strict)
        changed = result.changed_paths
        if save_dsh_local_registry(project_root, plan.registry):
            changed += (plan.inputs.layout.local_registry_path,)
    return DshMigrateReport(
        plan.inputs.actions, plan.diagnostics, plan, changed, dry_run
    )


def _has_dsh_catalog_custody(layout: DshLayout) -> bool:
    """Recognize our explicit registry without adopting foreign/redirected trees."""
    anchor = layout.project_root or layout.dsh_dir
    for parent in (layout.owned_dir, *layout.owned_dir.parents):
        if parent.is_relative_to(anchor) and (
            parent.is_symlink() or (parent.exists() and not parent.is_dir())
        ):
            return False
    for path in (layout.provenance_path, layout.local_registry_path):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            value = json.loads(path.read_bytes())
        except (OSError, ValueError):
            continue
        if (
            isinstance(value, dict)
            and value.get("managed_by") == "ai-dotfiles"
            and value.get("target") == "dsh"
        ):
            return True
    return False


def plan_dsh_full_lifecycle(
    project_root: Path | None,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    *,
    mode: InstallMode = "link",
    strict: bool = False,
) -> DshReconcilePlan | None:
    """Plan full fresh reconciliation for opted-in or explicitly owned scopes.

    Unlike catalog mutations, full reconciliation discovers new local originals
    after migration has opted the project in. Disabled foreign trees are ignored;
    our recorded local custody still participates independently of targets.
    """
    from ai_dotfiles.core.dsh_reconcile import plan_dsh_reconciliation

    layout = project_layout(project_root) if project_root else global_layout()
    enabled_targets = tuple(target for target in Target if target.value in targets)
    enabled = Target.DSH in enabled_targets
    if not enabled and not _has_dsh_catalog_custody(layout):
        return None
    return plan_dsh_reconciliation(
        layout,
        packages,
        catalog,
        targets=enabled_targets,
        include_catalog=enabled,
        mode=mode,
        strict=strict,
    )


def migrate_project_to_dsh(
    project_root: Path,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    *,
    mode: InstallMode = "link",
    dry_run: bool = False,
    strict: bool = False,
) -> DshMigrateReport:
    """Merge fresh selected catalog/native inputs with full local migration.

    A local migration does not enable the catalog target in the manifest. It
    retains every currently selected DSH catalog contribution in the one plan.
    """
    layout = project_layout(project_root)
    enabled_targets = tuple(target for target in Target if target.value in targets)
    selected = parse_elements(list(packages)) if Target.DSH in enabled_targets else []
    catalog_plan = collect_dsh_elements(
        selected, layout, catalog, targets=enabled_targets, mode=mode, strict=strict
    )
    return migrate_to_dsh(
        project_root,
        manifest_packages=packages,
        catalog_plan=catalog_plan,
        config_sources=collect_dsh_config_sources(selected, catalog, layout),
        mode=mode,
        dry_run=dry_run,
        strict=strict,
    )


def plan_dsh_catalog_lifecycle(
    project_root: Path | None,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    *,
    mode: InstallMode = "link",
    strict: bool = False,
) -> DshReconcilePlan | None:
    """Preflight catalog changes while refreshing only registered local sources.

    Disabled DSH still retires previous catalog custody and retains migrated
    local originals. Untouched scopes with no DSH ownership remain untouched.
    Call again after a Claude ownership rebuild: merged JSON and its ledgers are
    fresh originals, so a plan must never survive an earlier target mutation.
    """
    from ai_dotfiles.core.dsh_reconcile import plan_dsh_reconciliation

    layout = project_layout(project_root) if project_root else global_layout()
    enabled_targets = tuple(target for target in Target if target.value in targets)
    enabled = Target.DSH in enabled_targets
    if not enabled and not _has_dsh_catalog_custody(layout):
        return None
    selected = parse_elements(list(packages)) if enabled else []
    local_inputs = None
    if project_root is not None and layout.local_registry_path.exists():
        catalog_plan = collect_dsh_elements(
            selected, layout, catalog, targets=enabled_targets, mode=mode, strict=strict
        )
        local_inputs = collect_dsh_local_inputs(
            project_root,
            manifest_packages=packages,
            catalog_plan=catalog_plan,
            mode=mode,
            registered_only=True,
            strict=strict,
        )
    return plan_dsh_reconciliation(
        layout,
        packages,
        catalog,
        targets=enabled_targets,
        include_catalog=enabled,
        mode=mode,
        local_inputs=local_inputs,
        strict=strict,
    )


def apply_dsh_catalog_lifecycle(
    project_root: Path | None,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
    *,
    mode: InstallMode = "link",
    strict: bool = False,
) -> DshReconcileReport | None:
    """Apply one fresh registered-local/catalog plan before Codex shared writes."""
    from ai_dotfiles.core.dsh_reconcile import apply_dsh_reconciliation

    plan = plan_dsh_catalog_lifecycle(
        project_root, packages, catalog, targets, mode=mode, strict=strict
    )
    return apply_dsh_reconciliation(plan, strict=strict) if plan is not None else None


def catalog_instruction_blocks(
    project_root: Path | None,
    packages: Sequence[str],
    catalog: Path,
    targets: Sequence[str],
) -> dict[Path, set[str]]:
    """Return the surviving shared union before Codex remove/prune.

    Project protection includes both independent local registries even when
    their catalog target is disabled. Global scopes have separate instruction
    roots; their explicit DSH inventory protects a coincident Codex home too.
    """
    parsed = parse_elements(list(packages))
    if project_root is not None:
        enabled = tuple(target for target in Target if target.value in targets)
        return project_instruction_plan(
            parsed, enabled, project_root, catalog
        ).keep_blocks
    layout = global_layout()
    if not _has_dsh_catalog_custody(layout):
        return {}
    return {
        (layout.dsh_dir / relative).resolve(): set(names)
        for relative, names in read_dsh_inventory(layout).rule_blocks.items()
    }


def remove_codex_catalog_blocks(
    element: Element,
    layout: CodexLayout,
    catalog: Path,
    packages: Sequence[str],
    targets: Sequence[str],
    *,
    rule_plans: Sequence[CodexRulePlan] | None = None,
) -> None:
    """Remove only rule spans absent from the surviving shared ownership union."""
    from ai_dotfiles.core.agents_md import rule_name_of

    keep = catalog_instruction_blocks(layout.project_root, packages, catalog, targets)
    if layout.project_root is None and "codex" in targets:
        for remaining in parse_elements(list(packages)):
            for plan in iter_codex_rule_plans(remaining, layout, catalog):
                for path in plan.agents_md_paths:
                    keep.setdefault(path.resolve(), set()).add(
                        rule_name_of(plan.source)
                    )
    for plan in (
        iter_codex_rule_plans(element, layout, catalog)
        if rule_plans is None
        else rule_plans
    ):
        name = rule_name_of(plan.source)
        for path in plan.agents_md_paths:
            if name not in keep.get(path.resolve(), set()):
                codex_install.remove_codex_rule_blocks(path, name)


def catalog_managed_paths(project_root: Path, claude_dir: Path) -> list[str]:
    """Combine exact managed links without ignoring user instruction documents."""
    from ai_dotfiles.core.gitignore import (
        anchored_path_pattern,
        collect_dsh_managed_paths,
        collect_managed_paths,
    )
    from ai_dotfiles.core.pi_install import iter_pi_local_paths

    return sorted(
        set(collect_managed_paths(claude_dir, paths.storage_root()))
        | (
            set(collect_dsh_managed_paths(project_root))
            if _has_dsh_catalog_custody(project_layout(project_root))
            else set()
        )
        | {anchored_path_pattern(path) for path in iter_pi_local_paths(project_root)}
    )


@contextmanager
def stage_catalog_source_removal(source: Path, catalog: Path) -> Iterator[Path]:
    """Hide one original outside catalog resources; restore it on refusal.

    Successful callers retire target custody before the staged original is
    deleted. Classification collected beforehand is never activation input.
    """
    if not source.parent.resolve().is_relative_to(catalog.resolve()):
        raise ConfigError(f"Catalog source is outside the catalog: {source}")
    holding = Path(tempfile.mkdtemp(prefix="ai-dotfiles-retire-", dir=catalog.parent))
    staged = holding / source.name
    retired = False
    try:
        source.rename(staged)
        try:
            yield staged
            retired = True
        except BaseException:
            if source.exists() or source.is_symlink():
                raise LinkError(
                    f"Cannot restore catalog source {source}; "
                    f"original retained at {staged}"
                ) from None
            staged.rename(source)
            raise
    except OSError as exc:
        raise LinkError(f"Cannot stage catalog source {source}: {exc}") from exc
    finally:
        # A concurrent replacement must not destroy the retained original.
        if retired or not (staged.exists() or staged.is_symlink()):
            shutil.rmtree(holding)


@dataclass(frozen=True)
class DomainCatalogScope:
    """An installed domain's existing global or current-project target scope."""

    label: str
    manifest_path: Path
    project_root: Path | None
    claude_dir: Path
    packages: tuple[str, ...] | None
    targets: tuple[str, ...]
    mode: InstallMode
    pi_packages: tuple[str, ...] | None
    pi_manifest: PiGlobalManifestSnapshot | None


@dataclass(frozen=True)
class DomainCatalogMutation:
    """Target changes and diagnostics for the thin domain command."""

    linked: tuple[tuple[str, Path], ...] = ()
    unlinked: tuple[tuple[str, Path], ...] = ()
    warnings: tuple[str, ...] = ()
    reports: tuple[DshReconcileReport, ...] = ()
    pi_reports: tuple[PiReport, ...] = ()


def _domain_is_reachable(catalog: Path, packages: list[str], specifier: str) -> bool:
    """Find an affected domain before validating that scope's full selection."""
    pending = []
    for package in packages:
        try:
            pending.append(parse_element(package))
        except ElementError:
            # The full manifest is checked only if a valid path reaches this domain.
            continue
    seen: set[str] = set()
    while pending:
        element = pending.pop()
        if element.raw == specifier:
            return True
        if element.raw in seen:
            continue
        seen.add(element.raw)
        try:
            pending.extend(read_depends(catalog, element))
        except AiDotfilesError:
            # Invalid dependency metadata is reported when this scope is planned.
            continue
    return False


def _domain_catalog_scopes(name: str, catalog: Path) -> tuple[DomainCatalogScope, ...]:
    root = paths.find_project_root()
    candidates: list[tuple[str, Path, Path | None, Path]] = [
        ("global", paths.global_manifest_path(), None, paths.claude_global_dir())
    ]
    if root is not None:
        candidates.append(
            (
                root.name,
                paths.project_manifest_path(root),
                root,
                paths.project_claude_dir(root),
            )
        )
    scopes = []
    specifier = f"@{name}"
    for label, manifest_path, project_root, claude_dir in candidates:
        packages = manifest.get_packages(manifest_path)
        if project_root is not None and specifier not in packages:
            continue
        try:
            targets = manifest.get_targets(manifest_path)
        except ConfigError:
            if specifier in packages:
                raise
            continue
        pi_manifest = None
        pi_packages: tuple[str, ...] | None = None
        explicit = specifier in packages
        affects_global_pi = project_root is None and (
            explicit
            or ("pi" in targets and _domain_is_reachable(catalog, packages, specifier))
        )
        if affects_global_pi and pi_global_applicable(targets):
            pi_manifest = read_pi_global_manifest()
            packages, targets = list(pi_manifest.packages), list(pi_manifest.targets)
            if "pi" in targets and _domain_is_reachable(catalog, packages, specifier):
                effective = resolve_transitive(catalog, parse_elements(packages))
                pi_packages = tuple(element.raw for element in effective)
            elif "pi" not in targets and specifier in packages:
                pi_packages = ()
        elif project_root is not None and "pi" in targets:
            pi_packages = tuple(packages)

        explicit = specifier in packages
        if not explicit and pi_packages is None:
            continue
        ordered = (
            tuple(
                element.raw
                for element in topological_sort(catalog, parse_elements(packages))
            )
            if explicit
            else None
        )
        scopes.append(
            DomainCatalogScope(
                label,
                manifest_path,
                project_root,
                claude_dir,
                ordered,
                tuple(targets),
                (
                    "copy"
                    if project_root and manifest.get_link_mode(manifest_path) == "copy"
                    else "link"
                ),
                pi_packages,
                pi_manifest,
            )
        )
    return tuple(scopes)


def _domain_member_source(
    name: str, element_type: str, element_name: str, catalog: Path
) -> tuple[Element, Element, Path]:
    domain = parse_element(f"@{name}")
    member = parse_element(f"{element_type}:{element_name}")
    domain_root = catalog / name
    if not domain_root.is_dir():
        raise ElementError(f"Domain @{name} not found at {domain_root}")
    sub = f"{element_type}s"
    leaf = element_name if member.type is ElementType.SKILL else f"{element_name}.md"
    source = domain_root / sub / leaf
    if not source.parent.resolve().is_relative_to(catalog.resolve()):
        raise ConfigError(
            f"Catalog member parent is redirected outside catalog: {source}"
        )
    return domain, member, source


def _rebuild_domain_claude(
    scope: DomainCatalogScope,
    packages: Sequence[str],
    catalog: Path,
    warnings: list[str],
) -> None:
    if scope.project_root is not None:
        from ai_dotfiles.core.mcp_apply import rebuild_claude_config

        rebuild_claude_config(
            manifest_path=scope.manifest_path,
            claude_dir=scope.claude_dir,
            catalog=catalog,
            project_root=scope.project_root,
            backup_root=paths.backup_dir(),
            warn=warnings.append,
        )
        return
    fragments = settings_merge.collect_domain_fragments(list(packages), catalog)
    target = scope.claude_dir / "settings.json"
    existing = (
        settings_merge.load_fragment(target)
        if target.is_file() and not target.is_symlink()
        else {}
    )
    base = strip_owned(
        existing, settings_ownership.load_settings_ownership(scope.claude_dir)
    )
    settings = settings_merge.assemble_settings(fragments, base=base)
    owned = settings_merge.collect_fragment_contributions(fragments)
    if target.is_symlink():
        target.unlink()
    if settings:
        settings_merge.write_settings(settings, target)
    elif target.exists():
        target.unlink()
    if settings_ownership.is_empty(owned):
        settings_ownership.delete_settings_ownership(scope.claude_dir)
    else:
        settings_ownership.save_settings_ownership(scope.claude_dir, owned)


def _refresh_domain_targets(
    domain: Element,
    member: Element,
    source: Path,
    catalog: Path,
    scopes: Sequence[DomainCatalogScope],
    *,
    removing: bool,
    old_pairs: Mapping[DomainCatalogScope, Sequence[CodexPair]],
    old_rules: Mapping[DomainCatalogScope, Sequence[CodexRulePlan]],
) -> DomainCatalogMutation:
    pi_plans: list[tuple[DomainCatalogScope, PiPlan]] = []
    for scope in scopes:
        if scope.pi_packages is None:
            continue
        if scope.pi_manifest is not None:
            pi_plan = plan_pi_global(
                scope.pi_packages,
                catalog,
                scope.targets,
                manifest_update=PiGlobalManifestUpdate(scope.pi_manifest.raw),
            )
        else:
            pi_plan = plan_pi_project(
                scope.project_root, scope.pi_packages, catalog, scope.targets
            )
        if pi_plan is not None:
            pi_plans.append((scope, pi_plan))
    for scope in scopes:
        if scope.packages is None:
            continue
        plan_dsh_catalog_lifecycle(
            scope.project_root, scope.packages, catalog, scope.targets, mode=scope.mode
        )
        if pi_plans and "codex" in scope.targets:
            layout = (
                codex_layout.project_layout(scope.project_root)
                if scope.project_root
                else codex_layout.global_layout()
            )
            packages = list(scope.packages)
            preflight_codex_pairs(parse_elements(packages), layout, catalog)
            fragments = settings_merge.collect_domain_fragments(packages, catalog)
            contributions = [(path.parent.name, path) for path in fragments]
            codex_config.config_state(
                layout.codex_dir,
                contributions,
                collect_mcp_fragments(packages, catalog),
            )
            codex_hooks.preflight_codex_hooks(layout.codex_dir, contributions)
        if pi_plans and "claude" in scope.targets:
            fragments = settings_merge.collect_domain_fragments(
                list(scope.packages), catalog
            )
            settings_merge.assemble_settings(fragments)
            settings_path = scope.claude_dir / "settings.json"
            if not settings_path.is_symlink() and settings_path.exists():
                settings_merge.load_fragment(settings_path)

    touched: set[Path | None] = set()
    try:
        return _apply_domain_targets(
            domain,
            member,
            source,
            catalog,
            scopes,
            pi_plans,
            removing=removing,
            old_pairs=old_pairs,
            old_rules=old_rules,
            touched=touched,
        )
    except (AiDotfilesError, OSError) as exc:
        if not pi_plans or not touched:
            raise
        commands = []
        if None in touched:
            commands.append("'ai-dotfiles install -g --prune'")
        if any(root is not None for root in touched):
            commands.append("'ai-dotfiles install --prune' in the affected project")
        raise LinkError(
            f"{exc} Run {' and '.join(commands)} to refresh the restored catalog."
        ) from exc


def _apply_domain_targets(
    domain: Element,
    member: Element,
    source: Path,
    catalog: Path,
    scopes: Sequence[DomainCatalogScope],
    pi_plans: Sequence[tuple[DomainCatalogScope, PiPlan]],
    *,
    removing: bool,
    old_pairs: Mapping[DomainCatalogScope, Sequence[CodexPair]],
    old_rules: Mapping[DomainCatalogScope, Sequence[CodexRulePlan]],
    touched: set[Path | None],
) -> DomainCatalogMutation:
    linked: list[tuple[str, Path]] = []
    unlinked: list[tuple[str, Path]] = []
    warnings: list[str] = []
    reports = []
    for scope in scopes:
        packages = scope.packages
        if packages is None:
            continue
        if {"claude", "codex", "dsh"}.intersection(scope.targets):
            touched.add(scope.project_root)
        selected = parse_elements(list(packages))
        if "claude" in scope.targets:
            sub = source.relative_to(catalog / domain.name)
            target = scope.claude_dir / sub
            wanted = {
                target
                for element in selected
                for _, target in resolve_target_paths(
                    element, scope.claude_dir, catalog
                )
            }
            if removing and target not in wanted:
                if scope.mode == "copy":
                    removed = claude_copy.remove_copied_element(
                        member, scope.claude_dir, catalog
                    )
                    if removed:
                        unlinked.append((scope.label, sub))
                elif target.is_symlink() and target.resolve() == source.resolve():
                    symlinks.remove_symlink(target)
                    unlinked.append((scope.label, sub))
            for element in selected:
                if scope.mode == "copy":
                    claude_copy.copy_element(element, scope.claude_dir, catalog)
                else:
                    for original, destination in resolve_target_paths(
                        element, scope.claude_dir, catalog
                    ):
                        symlinks.safe_symlink(original, destination, paths.backup_dir())
            if not removing:
                linked.append((scope.label, sub))
            _rebuild_domain_claude(scope, packages, catalog, warnings)
        report = apply_dsh_catalog_lifecycle(
            scope.project_root, packages, catalog, scope.targets, mode=scope.mode
        )
        if report is not None:
            reports.append(report)
            if report.changed_paths:
                touched.add(scope.project_root)
        if "codex" not in scope.targets:
            continue
        layout = (
            codex_layout.project_layout(scope.project_root)
            if scope.project_root
            else codex_layout.global_layout()
        )
        pairs = [
            pair
            for element in selected
            for pair in iter_codex_pairs(element, layout, catalog)
        ]
        wanted_pairs = {pair.target for pair in pairs}
        for pair in old_pairs.get(scope, ()):
            if pair.target in wanted_pairs:
                continue
            if pair.element_type is ElementType.AGENT:
                codex_install.remove_codex_agent(pair.target)
            elif pair.target.is_symlink():
                codex_install.remove_codex_skill_link(pair.target, catalog)
            else:
                codex_install.remove_codex_skill(pair.target)
        remove_codex_catalog_blocks(
            domain,
            layout,
            catalog,
            packages,
            scope.targets,
            rule_plans=old_rules.get(scope, ()),
        )
        for pair in pairs:
            if pair.element_type is ElementType.AGENT:
                codex_install.install_codex_agent(pair.source, pair.target)
            elif pair.element_type is ElementType.RULE:
                codex_install.install_codex_rule_skill(pair.source, pair.target)
            elif layout.project_root is None and codex_install.skill_symlink_ok(
                pair.source, pair.target.name
            ):
                codex_install.symlink_codex_skill(
                    pair.source, pair.target, relative=False
                )
            else:
                codex_install.install_codex_skill(pair.source, pair.target)
        for element in selected:
            for plan in iter_codex_rule_plans(element, layout, catalog):
                if layout.project_root is None:
                    from ai_dotfiles.core.codex_global import ensure_not_reserved

                    ensure_not_reserved(plan.source)
                codex_install.apply_codex_rule_blocks(plan.source, plan.agents_md_paths)
        fragments = settings_merge.collect_domain_fragments(list(packages), catalog)
        contributions = [(path.parent.name, path) for path in fragments]
        codex_config.write_codex_config(layout.codex_dir, contributions)
        codex_config.write_codex_mcp(
            layout.codex_dir, collect_mcp_fragments(list(packages), catalog)
        )
        codex_hooks.write_codex_hooks(layout.codex_dir, contributions)
        codex_rules.write_codex_rules(layout.codex_dir, contributions)
    from ai_dotfiles.core.gitignore import sync_gitignore

    pi_reports = []
    for scope, planned in pi_plans:
        try:
            pi_report = (
                apply_pi_global(planned)
                if scope.project_root is None
                else apply_pi_project(planned)
            )
        except (AiDotfilesError, OSError):
            if touched:
                touched.add(scope.project_root)
            raise
        pi_reports.append(pi_report)
        if pi_report.changed_paths:
            touched.add(scope.project_root)
        if scope.project_root is None:
            continue
        if manifest.get_flag(scope.manifest_path, "manage_gitignore", True) and (
            manifest.get_flag(paths.global_manifest_path(), "manage_gitignore", True)
        ):
            try:
                sync_gitignore(
                    planned.root, catalog_managed_paths(planned.root, scope.claude_dir)
                )
            except (AiDotfilesError, OSError) as exc:
                warnings.append(f"Cannot refresh managed .gitignore paths: {exc}")
    if any(scope.packages is not None for scope in scopes):
        from ai_dotfiles.core.runtime import provision_domain_runtime

        try:
            runtime = provision_domain_runtime(catalog, domain.name)
            warnings.extend(
                f"@{domain.name}: bin/{name} skipped — {reason}"
                for name, reason in runtime.shims_skipped
            )
            warnings.extend(
                f"@{domain.name}: CLI tool '{tool}' is required but not on PATH"
                for tool in runtime.missing_cli
            )
        except AiDotfilesError as exc:
            warnings.append(f"@{domain.name}: runtime provisioning failed — {exc}")
    return DomainCatalogMutation(
        tuple(linked),
        tuple(unlinked),
        tuple(warnings),
        tuple(reports),
        tuple(pi_reports),
    )


def mutate_domain_member(
    name: str, element_type: str, element_name: str, catalog: Path, *, removing: bool
) -> DomainCatalogMutation:
    """Refresh installed selected targets from fresh originals after a member edit."""
    domain, member, source = _domain_member_source(
        name, element_type, element_name, catalog
    )
    exists = source.is_dir() if member.type is ElementType.SKILL else source.is_file()
    if not removing:
        exists = source.exists() or source.is_symlink()
    if exists != removing:
        reason = "not found" if removing else "already exists"
        error = ElementError if removing else ConfigError
        raise error(
            f"{element_type.capitalize()} {element_name!r} {reason} in domain @{name}"
        )
    scopes = _domain_catalog_scopes(name, catalog)
    old_pairs: dict[DomainCatalogScope, Sequence[CodexPair]] = {}
    old_rules: dict[DomainCatalogScope, Sequence[CodexRulePlan]] = {}
    if removing:
        for scope in scopes:
            if scope.packages is None or "codex" not in scope.targets:
                continue
            layout = (
                codex_layout.project_layout(scope.project_root)
                if scope.project_root
                else codex_layout.global_layout()
            )
            old_pairs[scope] = tuple(
                pair
                for pair in iter_codex_pairs(domain, layout, catalog)
                if pair.source == source
            )
            old_rules[scope] = tuple(
                plan
                for plan in iter_codex_rule_plans(domain, layout, catalog)
                if plan.source == source
            )
        with stage_catalog_source_removal(source, catalog):
            return _refresh_domain_targets(
                domain,
                member,
                source,
                catalog,
                scopes,
                removing=True,
                old_pairs=old_pairs,
                old_rules=old_rules,
            )
    source.parent.mkdir(parents=True, exist_ok=True)
    generate_element_from_template(element_type, element_name, source)
    try:
        return _refresh_domain_targets(
            domain,
            member,
            source,
            catalog,
            scopes,
            removing=False,
            old_pairs={},
            old_rules={},
        )
    except BaseException:
        if source.is_dir():
            shutil.rmtree(source)
        else:
            source.unlink()
        raise
