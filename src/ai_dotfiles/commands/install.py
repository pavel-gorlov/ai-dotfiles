"""``ai-dotfiles install`` — symlink creation and settings assembly.

Thin wrapper over the ``core`` modules. Two modes:

* ``ai-dotfiles install`` — project install: reads ``ai-dotfiles.json`` at
  the project root, links packages into ``<root>/.claude/``, and writes
  ``<root>/.claude/settings.json`` from domain fragments.
* ``ai-dotfiles install -g`` — global install: links ``~/.ai-dotfiles/global/``
  files into ``~/.claude/``, then reads ``global.json`` and links its
  packages into ``~/.claude/``. With ``"codex"`` in ``global.json``'s
  ``targets`` the packages are also rendered into Codex's user scope
  (``$CODEX_HOME``).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from pathlib import Path

import click

from ai_dotfiles import ui
from ai_dotfiles.commands._codex_config_writer import (
    write_codex_config,
    write_codex_hooks,
    write_codex_mcp,
    write_codex_rules,
)
from ai_dotfiles.commands._dsh_report import print_dsh_diagnostics
from ai_dotfiles.core import (
    claude_copy,
    codex_config,
    codex_global,
    codex_hooks,
    codex_install,
    elements,
    manifest,
    paths,
    settings_merge,
    symlinks,
)
from ai_dotfiles.core.catalog_admission import (
    CodexAdmissionReport,
    apply_admitted_codex_pair,
    preflight_codex_pairs,
)
from ai_dotfiles.core.codex_config import ensure_project_doc_fallback
from ai_dotfiles.core.codex_layout import CodexLayout, global_layout, project_layout
from ai_dotfiles.core.codex_targets import (
    CodexRulePlan,
    codex_skipped_domain_subdirs,
    global_demoted_rules,
    iter_codex_pairs,
    iter_codex_rule_plans,
)
from ai_dotfiles.core.dependencies import resolve_transitive
from ai_dotfiles.core.dsh_migrate import (
    apply_dsh_catalog_lifecycle,
    catalog_instruction_blocks,
    catalog_managed_paths,
    plan_dsh_catalog_lifecycle,
)
from ai_dotfiles.core.dsh_reconcile import DshReconcileReport
from ai_dotfiles.core.elements import Element, ElementType
from ai_dotfiles.core.errors import AiDotfilesError, ConfigError, MissingDependencyError
from ai_dotfiles.core.gitignore import sync_gitignore
from ai_dotfiles.core.mcp_apply import rebuild_claude_config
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
    publish_pi_global_manifest,
    read_pi_global_manifest,
)
from ai_dotfiles.core.runtime import (
    ProvisionResult,
    bin_dir_on_path,
    provision_domain_runtime,
)
from ai_dotfiles.core.settings_ownership import (
    delete_settings_ownership,
    load_settings_ownership,
    save_settings_ownership,
)
from ai_dotfiles.core.settings_ownership import (
    is_empty as settings_ownership_is_empty,
)


@click.command("install")
@click.option(
    "-g",
    "--global",
    "is_global",
    is_flag=True,
    help="Install the global manifest instead of the project one.",
)
@click.option(
    "--prune",
    is_flag=True,
    help=(
        "After linking, remove stale symlinks that point into ai-dotfiles "
        "storage but no longer resolve (e.g. after renaming or deleting a "
        "catalog element)."
    ),
)
@click.option(
    "--no-gitignore",
    is_flag=True,
    help="Do not touch .gitignore even if the project manages vendored "
    "symlink paths.",
)
@click.option(
    "--strict-deps",
    is_flag=True,
    help=(
        "Refuse to install if the manifest is missing any transitive "
        "dependencies. Without this flag, missing deps are auto-added "
        "to the manifest and a warning is printed."
    ),
)
@click.option(
    "--strict",
    is_flag=True,
    help="Refuse source/adaptation errors instead of installing the supported subset.",
)
@click.option(
    "--enable-target",
    type=click.Choice(["pi"]),
    help="Enable and install one global target.",
)
@click.option(
    "--disable-target",
    type=click.Choice(["pi"]),
    help="Disable one global target and retire its managed resources.",
)
def install(
    is_global: bool,
    prune: bool,
    no_gitignore: bool,
    strict_deps: bool,
    strict: bool = False,
    enable_target: str | None = None,
    disable_target: str | None = None,
) -> None:
    """Install packages from the manifest (project by default, or global)."""
    if enable_target and disable_target:
        raise click.UsageError("--enable-target and --disable-target are exclusive.")
    if (enable_target or disable_target) and not is_global:
        raise click.UsageError("--enable-target and --disable-target require -g.")
    try:
        if is_global:
            _install_global(
                prune=prune,
                strict_deps=strict_deps,
                strict=strict,
                enable_target=enable_target,
                disable_target=disable_target,
            )
        else:
            _install_project(
                prune=prune,
                no_gitignore=no_gitignore,
                strict_deps=strict_deps,
                strict=strict,
            )
    except AiDotfilesError as exc:
        ui.error(str(exc))
        raise SystemExit(exc.exit_code) from exc


def _expand_manifest_deps(
    manifest_path: Path,
    catalog: Path,
    *,
    strict_deps: bool,
    persist: bool = True,
) -> list[str]:
    """Verify (and optionally repair) transitive deps of the manifest.

    Reads the current manifest, expands transitive deps, and:
      * raises :class:`MissingDependencyError` if ``strict_deps`` is set
        and the closure contains entries not in the manifest;
      * otherwise, appends missing entries to the manifest and warns
        once per pulled-in element.

    Returns the post-expansion list of packages.
    """
    packages = manifest.get_packages(manifest_path)
    _, missing = _resolve_install_deps(packages, catalog, strict_deps=strict_deps)
    if not missing:
        return packages
    _report_added_deps(missing)
    if persist:
        manifest.add_packages(manifest_path, missing)
        return manifest.get_packages(manifest_path)
    return [*packages, *missing]


def _resolve_install_deps(
    packages: Sequence[str],
    catalog: Path,
    *,
    strict_deps: bool,
    missing_hint: str = (
        "Add them with 'ai-dotfiles add', or rerun without --strict-deps "
        "to auto-add them."
    ),
) -> tuple[list[str], list[str]]:
    parsed = elements.parse_elements(list(packages))
    for element in parsed:
        elements.validate_element_exists(element, catalog)

    expanded = [element.raw for element in resolve_transitive(catalog, parsed)]
    existing_set = set(packages)
    missing = [package for package in expanded if package not in existing_set]
    if strict_deps and missing:
        names = ", ".join(missing)
        raise MissingDependencyError(
            f"Manifest is missing transitive dependencies: {names}. {missing_hint}"
        )
    return expanded, missing


def _report_added_deps(missing: Sequence[str]) -> None:
    for package in missing:
        ui.warn(
            f"Pulling in {package} (required by an entry already in the "
            "manifest); adding it to the manifest."
        )


def _read_global_targets(
    manifest_path: Path,
) -> tuple[list[str], PiGlobalManifestSnapshot | None]:
    targets = manifest.get_targets(manifest_path)
    if not pi_global_applicable(targets):
        return targets, None
    snapshot = read_pi_global_manifest()
    return list(snapshot.targets), snapshot


def _plan_effective_global_pi(
    snapshot: PiGlobalManifestSnapshot | None,
    packages: list[str],
    catalog: Path,
    *,
    update_packages: bool = False,
    excluded: Collection[str] = (),
) -> PiPlan | None:
    if snapshot is None:
        return None
    effective = (
        [
            element.raw
            for element in resolve_transitive(
                catalog, elements.parse_elements(packages), excluded=excluded
            )
        ]
        if "pi" in snapshot.targets
        else []
    )
    return plan_pi_global(
        effective,
        catalog,
        snapshot.targets,
        manifest_update=PiGlobalManifestUpdate(
            snapshot.raw, packages=packages if update_packages else None
        ),
    )


def _install_project(
    *,
    prune: bool = False,
    no_gitignore: bool = False,
    strict_deps: bool = False,
    strict: bool = False,
) -> None:
    root = paths.find_project_root()
    if root is None or not paths.project_manifest_path(root).is_file():
        raise ConfigError("ai-dotfiles.json not found. Run 'ai-dotfiles init' first.")

    manifest_path = paths.project_manifest_path(root)

    ui.info(f"Installing from {manifest_path.name}...")

    catalog = paths.catalog_dir()
    backup = paths.backup_dir()
    claude_dir = paths.project_claude_dir(root)
    targets = manifest.get_targets(manifest_path)
    link_mode = manifest.get_link_mode(manifest_path)
    original_packages = manifest.get_packages(manifest_path)
    packages = _expand_manifest_deps(
        manifest_path, catalog, strict_deps=strict_deps, persist=False
    )
    pi_plan = plan_pi_project(
        root,
        packages,
        catalog,
        targets,
        original_packages=original_packages,
    )
    defer_manifest = pi_plan is not None and not pi_plan.has_legacy_target
    if pi_plan is None and not strict and original_packages != packages:
        # Preserve the legacy non-strict dependency write before legacy preflight.
        manifest.add_packages(manifest_path, packages)
        packages = manifest.get_packages(manifest_path)
    parsed = elements.parse_elements(packages)
    codex_admission = (
        preflight_codex_pairs(parsed, project_layout(root), catalog, strict=strict)
        if "codex" in targets
        else None
    )
    plan_dsh_catalog_lifecycle(
        root,
        packages,
        catalog,
        targets,
        mode="copy" if link_mode == "copy" else "link",
        strict=strict,
    )
    if (strict or pi_plan is not None) and not defer_manifest:
        manifest.add_packages(manifest_path, packages)

    linked_items: list[str] = []
    fragment_count = 0
    settings_written = False

    any_shim = False
    if "claude" in targets:
        claude_dir.mkdir(parents=True, exist_ok=True)
    if packages:
        for element in parsed:
            elements.validate_element_exists(element, catalog)

        if "claude" in targets:
            for element in parsed:
                linked_items.extend(
                    _link_element(element, claude_dir, catalog, backup, link_mode)
                )

        any_shim = _provision_runtimes(parsed, catalog)

        fragments = settings_merge.collect_domain_fragments(packages, catalog)
        fragment_count = len(fragments)

    if "claude" in targets:
        # Always regenerate settings + MCP, even on an empty manifest, so any
        # stale state left by a crashed `add` / `remove` gets cleaned up.
        rebuild_claude_config(
            manifest_path=manifest_path,
            claude_dir=claude_dir,
            catalog=catalog,
            project_root=root,
            backup_root=backup,
            warn=ui.warn,
        )
        settings_written = (claude_dir / "settings.json").exists()

        if prune:
            _report_pruned(claude_dir, paths.storage_root(), parsed, catalog, link_mode)

    _report_dsh_result(
        apply_dsh_catalog_lifecycle(
            root,
            packages,
            catalog,
            targets,
            mode="copy" if link_mode == "copy" else "link",
            strict=strict,
        )
    )
    if "codex" in targets:
        _install_codex_target(
            parsed, packages, root, catalog, prune=prune, admission=codex_admission
        )
    if pi_plan is not None:
        _report_pi_result(
            apply_pi_project(
                pi_plan, manifest_change=packages if defer_manifest else None
            )
        )

    _maybe_sync_gitignore(
        project_root=root,
        claude_dir=claude_dir,
        manifest_path=manifest_path,
        no_gitignore=no_gitignore,
    )

    if not packages:
        ui.info("Nothing to install.")
        return

    _print_summary(parsed, linked_items, settings_written, fragment_count)
    _maybe_print_path_hint(any_shim)


def _install_global(
    *,
    prune: bool = False,
    strict_deps: bool = False,
    strict: bool = False,
    enable_target: str | None = None,
    disable_target: str | None = None,
) -> None:
    storage = paths.storage_root()
    if not storage.is_dir():
        raise ConfigError(
            f"Storage not found: {storage}. Run 'ai-dotfiles init -g' first."
        )

    catalog = paths.catalog_dir()
    if enable_target or disable_target:
        _install_pi_selector(
            catalog, enable=enable_target is not None, strict_deps=strict_deps
        )
        return

    manifest_path = paths.global_manifest_path()
    targets, snapshot = _read_global_targets(manifest_path)

    claude_dir = paths.claude_global_dir()
    backup = paths.backup_dir()
    global_dir = paths.global_dir()

    ui.info("Installing global configuration...")

    global_messages: list[str] = []
    pi_plan = None
    missing: list[str] = []
    if snapshot is None:
        packages = _expand_manifest_deps(
            manifest_path, catalog, strict_deps=strict_deps, persist=not strict
        )
    else:
        effective: list[str] = []
        if {"claude", "codex", "dsh", "pi"}.intersection(targets):
            effective, missing = _resolve_install_deps(
                snapshot.packages, catalog, strict_deps=strict_deps
            )
        packages = [*snapshot.packages, *missing]
        pi_plan = plan_pi_global(
            effective if "pi" in targets else [],
            catalog,
            targets,
            manifest_update=PiGlobalManifestUpdate(snapshot.raw, packages=packages),
        )
    parsed = elements.parse_elements(packages)
    codex_layout = global_layout() if "codex" in targets else None
    codex_admission = (
        preflight_codex_pairs(parsed, codex_layout, catalog, strict=strict)
        if codex_layout is not None
        else None
    )
    plan_dsh_catalog_lifecycle(None, packages, catalog, targets, strict=strict)
    if pi_plan is not None and "claude" in targets and packages:
        _preflight_global_claude(packages, claude_dir, catalog)
    if pi_plan is not None and codex_layout is not None:
        _preflight_codex_config(packages, codex_layout, catalog)

    if pi_plan is not None:
        _report_added_deps(missing)
        if missing and pi_plan.has_legacy_target:
            publish_pi_global_manifest(pi_plan)
    elif strict and snapshot is None:
        manifest.add_packages(manifest_path, packages)
    if "claude" in targets:
        claude_dir.mkdir(parents=True, exist_ok=True)
        if global_dir.is_dir():
            global_messages = symlinks.link_global_files(global_dir, claude_dir, backup)
            for msg in global_messages:
                ui.success(msg)

    linked_items: list[str] = []
    settings_written = False
    fragment_count = 0

    any_shim = False
    if packages and (pi_plan is None or pi_plan.has_legacy_target):
        for element in parsed:
            elements.validate_element_exists(element, catalog)

        if "claude" in targets:
            for element in parsed:
                linked_items.extend(
                    _link_element(element, claude_dir, catalog, backup, "symlink")
                )

        any_shim = _provision_runtimes(parsed, catalog)

        fragments = settings_merge.collect_domain_fragments(packages, catalog)
        fragment_count = len(fragments)
        if "claude" in targets:
            # Always rebuild settings.json with ownership-aware merge so
            # stale entries from prior installs get cleaned up and user
            # edits are preserved.
            settings_path = claude_dir / "settings.json"
            existing: dict[str, object] = {}
            if settings_path.is_file() and not settings_path.is_symlink():
                existing = settings_merge.load_fragment(settings_path)
            prev_ownership = load_settings_ownership(claude_dir)
            user_base = settings_merge.strip_owned(existing, prev_ownership)
            assembled = settings_merge.assemble_settings(fragments, base=user_base)
            new_ownership = settings_merge.collect_fragment_contributions(fragments)
            if assembled:
                if settings_path.is_symlink():
                    settings_path.unlink()
                settings_merge.write_settings(assembled, settings_path)
                settings_written = True
            elif settings_path.exists() or settings_path.is_symlink():
                settings_path.unlink()
            if settings_ownership_is_empty(new_ownership):
                delete_settings_ownership(claude_dir)
            else:
                save_settings_ownership(claude_dir, new_ownership)

    _report_dsh_result(
        apply_dsh_catalog_lifecycle(None, packages, catalog, targets, strict=strict)
    )
    if "codex" in targets:
        _install_codex_global(
            parsed,
            packages,
            catalog,
            prune=prune,
            admission=codex_admission,
        )

    if prune and "claude" in targets:
        # The global scope is always symlink-mode (the global `.claude/`
        # sits next to the catalog, so symlinks resolve); no copy prune.
        _report_pruned(claude_dir, storage, parsed, catalog, "symlink")

    if pi_plan is not None:
        _report_pi_result(
            apply_pi_global(
                pi_plan,
                manifest_mode="legacy" if pi_plan.has_legacy_target else "guarded",
            )
        )
        if pi_plan.enabled and not pi_plan.has_legacy_target:
            any_shim = _provision_runtimes(parsed, catalog)

    _print_summary(
        parsed,
        linked_items,
        settings_written,
        fragment_count,
        extra_global=len(global_messages),
    )
    _maybe_print_path_hint(any_shim)


def _install_pi_selector(catalog: Path, *, enable: bool, strict_deps: bool) -> None:
    snapshot = read_pi_global_manifest()
    effective: list[str] = []
    if enable:
        targets = list(snapshot.targets)
        if "pi" in targets:
            first = targets.index("pi")
            targets = targets[: first + 1] + [
                target for target in targets[first + 1 :] if target != "pi"
            ]
        else:
            targets.append("pi")
        effective, _ = _resolve_install_deps(
            snapshot.packages,
            catalog,
            strict_deps=strict_deps,
            missing_hint=(
                "Add them with 'ai-dotfiles add -g', or omit --strict-deps to "
                "resolve them for Pi without changing the packages list."
            ),
        )
    else:
        targets = [target for target in snapshot.targets if target != "pi"]
    plan = plan_pi_global(
        effective,
        catalog,
        targets,
        manifest_update=PiGlobalManifestUpdate(snapshot.raw, targets=targets),
    )
    assert plan is not None  # An explicit target update always plans the profile.
    _report_pi_result(apply_pi_global(plan))


def _preflight_global_claude(
    packages: list[str], claude_dir: Path, catalog: Path
) -> None:
    settings_path = claude_dir / "settings.json"
    if not settings_path.is_symlink() and settings_path.exists():
        settings_merge.load_fragment(settings_path)
    load_settings_ownership(claude_dir)
    for path in settings_merge.collect_domain_fragments(packages, catalog):
        settings_merge.load_fragment(path)


def _preflight_codex_config(
    packages: list[str], layout: CodexLayout, catalog: Path
) -> None:
    fragments = settings_merge.collect_domain_fragments(packages, catalog)
    contributions = [(path.parent.name, path) for path in fragments]
    codex_config.config_state(
        layout.codex_dir,
        contributions,
        collect_mcp_fragments(packages, catalog),
    )
    codex_hooks.preflight_codex_hooks(layout.codex_dir, contributions)


def _maybe_sync_gitignore(
    *,
    project_root: Path | None,
    claude_dir: Path,
    manifest_path: Path,
    no_gitignore: bool,
) -> None:
    """Regenerate the managed .gitignore block unless opted out.

    No-op in the global scope or when the user disabled the feature via
    ``--no-gitignore`` or ``manage_gitignore: false`` in either the
    project or the global manifest (project precedence).
    """
    if project_root is None or no_gitignore:
        return
    if not manifest.get_flag(manifest_path, "manage_gitignore", True):
        return
    if not manifest.get_flag(paths.global_manifest_path(), "manage_gitignore", True):
        return
    managed = catalog_managed_paths(project_root, claude_dir)
    sync_gitignore(project_root, managed)


def _report_pruned(
    claude_dir: Path,
    storage: Path,
    parsed: list[Element],
    catalog: Path,
    link_mode: str,
) -> None:
    """Prune stale Claude-target entries and print one line per removal.

    In ``symlink`` mode this removes dangling symlinks into storage; in
    ``copy`` mode it removes managed copies no longer backed by the
    manifest (``parsed``). User-authored files are never touched.
    """
    if link_mode == "copy":
        removed = claude_copy.prune_copies(parsed, claude_dir, catalog)
        noun = "copy" if len(removed) == 1 else "copies"
    else:
        removed = symlinks.prune_dangling(claude_dir, storage)
        noun = "dangling symlink" if len(removed) == 1 else "dangling symlinks"
    if not removed:
        return
    ui.info(f"Pruned {len(removed)} {noun}:")
    for label in removed:
        ui.info(f"  - {label}")


def _link_element(
    element: Element, claude_dir: Path, catalog: Path, backup: Path, link_mode: str
) -> list[str]:
    """Materialise a single element and return human-readable entries.

    In ``copy`` mode the element's content is copied into ``claude_dir``
    (a self-contained snapshot for non-symlink-capable hosts); in
    ``symlink`` mode it is symlinked into the catalog as before.
    """
    entries: list[str] = []
    if link_mode == "copy":
        if element.type is ElementType.DOMAIN:
            labels = claude_copy.copy_element(element, claude_dir, catalog)
            count = len(labels)
            ui.success(
                f"@{element.name} ({count} item{'s' if count != 1 else ''}, copied)"
            )
            entries.append(f"@{element.name}")
            return entries
        claude_copy.copy_element(element, claude_dir, catalog)
        ui.success(f"{element.raw} (copied)")
        entries.append(element.raw)
        return entries

    if element.type is ElementType.DOMAIN:
        source = elements.resolve_source_path(element, catalog)
        messages = symlinks.link_domain(source, claude_dir, backup)
        count = len(messages)
        ui.success(f"@{element.name} ({count} item{'s' if count != 1 else ''})")
        entries.append(f"@{element.name}")
        return entries

    pairs = elements.resolve_target_paths(element, claude_dir, catalog)
    for source, target in pairs:
        symlinks.link_standalone(source, target, backup)
    ui.success(element.raw)
    entries.append(element.raw)
    return entries


def _install_codex_target(
    parsed: list[Element],
    packages: list[str],
    project_root: Path,
    catalog: Path,
    *,
    prune: bool,
    admission: CodexAdmissionReport | None = None,
) -> None:
    """Render and write Codex artefacts for every element in ``parsed``.

    Skills become ``.agents/skills/<name>/`` (generated ``SKILL.md`` +
    copied support files); agents become ``.codex/agents/<name>.toml``.
    Rules dispatch by ``RuleClass`` (ADR ai-1-2): always-on / path-scoped
    rules write managed blocks into one or more ``AGENTS.md`` files;
    description-only rules render as synthetic ``rule-<name>`` skills.
    Domain ``settings.fragment.json`` permissions / sandbox keys land in
    the managed region of ``.codex/config.toml`` (ADR ai-1-5); ``hooks``
    and domain ``hooks/`` have no Codex surface — the skip is reported,
    not silent. With ``prune``, managed Codex files no longer backed by
    the manifest are removed.
    """
    ui.info("Codex target:")
    layout = project_layout(project_root)
    admission = admission or preflight_codex_pairs(parsed, layout, catalog)
    _report_codex_skips(admission)
    codex_dir = paths.project_codex_dir(project_root)
    wanted_skills: set[Path] = set()
    wanted_agents: set[Path] = set()
    wanted_rule_blocks: dict[Path, set[str]] = {}

    for element in parsed:
        for sub in codex_skipped_domain_subdirs(element, catalog):
            ui.info(
                f"@{element.name}: {sub}/ scripts are referenced by "
                f".codex/hooks.json but not copied — keep the Claude target "
                f"(.claude/{sub}/) installed so they resolve."
            )
        for pair in iter_codex_pairs(element, layout, catalog):
            entry = admission.by_pair[pair]
            if entry.error is not None:
                if pair.element_type is ElementType.AGENT:
                    wanted_agents.add(pair.target)
                else:
                    wanted_skills.add(pair.target)
                continue
            if (
                pair.element_type is ElementType.SKILL
                or pair.element_type is ElementType.RULE
            ):
                status = apply_admitted_codex_pair(pair)
                wanted_skills.add(pair.target)
                ui.success(f"skills/{pair.target.name} ({status})")
            else:
                status = apply_admitted_codex_pair(pair)
                wanted_agents.add(pair.target)
                ui.success(f"agents/{pair.target.name} ({status})")
        for plan in iter_codex_rule_plans(element, layout, catalog):
            _apply_codex_rule_plan(plan, project_root, wanted_rule_blocks)

    write_codex_config(packages, codex_dir, catalog)
    write_codex_mcp(packages, codex_dir, catalog)
    write_codex_hooks(packages, codex_dir, catalog)
    write_codex_rules(packages, codex_dir, catalog)

    if prune:
        # Local-origin artefacts (created by `ai-dotfiles migrate`) are not
        # backed by the manifest; protect them so prune keeps them.
        keep_skills, keep_agents, keep_blocks = _codex_local_protected(project_root)
        _prune_codex_target(
            project_root, wanted_skills | keep_skills, wanted_agents | keep_agents
        )
        _prune_codex_rule_blocks(
            project_root,
            _merge_block_maps(
                _merge_block_maps(wanted_rule_blocks, keep_blocks),
                catalog_instruction_blocks(
                    project_root,
                    packages,
                    catalog,
                    manifest.get_targets(paths.project_manifest_path(project_root)),
                ),
            ),
        )


def _install_codex_global(
    parsed: list[Element],
    packages: list[str],
    catalog: Path,
    *,
    prune: bool,
    admission: CodexAdmissionReport | None = None,
) -> None:
    """Render the global packages into Codex's user scope (``$CODEX_HOME``).

    The user-scope counterpart of :func:`_install_codex_target`, with the
    strategy differences the global scope dictates:

    * a catalog **skill** within Codex's limits is *symlinked* into the
      catalog (absolute link, auto-fresh — the machine-local global scope
      has no self-containment requirement); an over-cap / bad-name skill
      is rendered with the first-sentence trim, exactly like a project
      skill (a bare symlink would silently break it for every project);
    * a **path-scoped rule** demotes to a synthetic ``rule-<name>`` skill
      (no project tree, no per-directory ``AGENTS.md``) — warned, not
      silent;
    * ``~/.claude/CLAUDE.md`` is bridged into ``$CODEX_HOME/AGENTS.md``
      as a managed block, sharing the file with always-on rule blocks;
    * ``config.toml`` / ``hooks.json`` live directly in ``$CODEX_HOME`` —
      a file the user (and other tools) already own, so the managed-region
      and signature-sidecar discipline is what keeps their content safe.
    """
    layout = global_layout()
    ui.info("Codex target (global):")
    admission = admission or preflight_codex_pairs(parsed, layout, catalog)
    _report_codex_skips(admission)
    wanted_skills: set[Path] = set()
    wanted_agents: set[Path] = set()
    wanted_rule_blocks: dict[Path, set[str]] = {}

    for element in parsed:
        for sub in codex_skipped_domain_subdirs(element, catalog):
            ui.info(
                f"@{element.name}: {sub}/ scripts are referenced by "
                f"hooks.json but not copied — keep the Claude target "
                f"(~/.claude/{sub}/) installed so they resolve."
            )
        for name in global_demoted_rules(element, catalog):
            ui.warn(
                f"rule:{name} is path-scoped — the global scope has no "
                f"per-directory AGENTS.md surface; rendering as "
                f"skills/rule-{name} instead."
            )
        for pair in iter_codex_pairs(element, layout, catalog):
            entry = admission.by_pair[pair]
            if entry.error is not None:
                if pair.element_type is ElementType.AGENT:
                    wanted_agents.add(pair.target)
                else:
                    wanted_skills.add(pair.target)
                continue
            if (
                pair.element_type is ElementType.SKILL
                or pair.element_type is ElementType.RULE
            ):
                status = apply_admitted_codex_pair(pair, global_scope=True)
                wanted_skills.add(pair.target)
                ui.success(f"skills/{pair.target.name} ({status})")
            else:
                status = apply_admitted_codex_pair(pair, global_scope=True)
                wanted_agents.add(pair.target)
                ui.success(f"agents/{pair.target.name} ({status})")
        for plan in iter_codex_rule_plans(element, layout, catalog):
            codex_global.ensure_not_reserved(plan.source)
            _apply_codex_rule_plan(plan, layout.codex_dir, wanted_rule_blocks)

    bridge = codex_global.upsert_bridge(layout.root_agents_md)
    if bridge != "absent":
        wanted_rule_blocks.setdefault(layout.root_agents_md, set()).add(
            codex_global.GLOBAL_INSTRUCTIONS_NAME
        )
        if bridge == "written":
            ui.success(
                "AGENTS.md (global instructions bridged from ~/.claude/CLAUDE.md)"
            )

    write_codex_config(packages, layout.codex_dir, catalog)
    write_codex_mcp(packages, layout.codex_dir, catalog)
    write_codex_hooks(packages, layout.codex_dir, catalog)
    write_codex_rules(packages, layout.codex_dir, catalog)
    if ensure_project_doc_fallback(layout.codex_dir, "CLAUDE.md"):
        ui.success("config.toml (project_doc_fallback_filenames += CLAUDE.md)")

    if prune:
        _prune_codex_global(
            layout,
            wanted_skills,
            wanted_agents,
            _merge_block_maps(
                wanted_rule_blocks,
                catalog_instruction_blocks(
                    None,
                    packages,
                    catalog,
                    manifest.get_targets(paths.global_manifest_path()),
                ),
            ),
        )


def _prune_codex_global(
    layout: CodexLayout,
    wanted_skills: set[Path],
    wanted_agents: set[Path],
    wanted_rule_blocks: dict[Path, set[str]],
) -> None:
    """Prune ai-dotfiles-owned global Codex artefacts not in the wanted sets.

    Touches exactly three places — ``$CODEX_HOME/skills``,
    ``$CODEX_HOME/agents`` and ``$CODEX_HOME/AGENTS.md`` (never the
    project-scope ``rglob`` walk: rooted at the home it would crawl the
    user's whole tree). A skill entry is ours when it is a managed render
    (``.ai-dotfiles-meta`` sidecar) or a symlink resolving into the
    catalog; user-authored skills, agents and ``AGENTS.md`` text are
    never touched. The instructions-bridge block is in the wanted set
    while its source ``CLAUDE.md`` exists, so it survives.
    """
    from ai_dotfiles.core.agents_md import iter_rule_block_names

    catalog_root = paths.catalog_dir()
    removed: list[str] = []

    if layout.skills_dir.is_dir():
        for child in sorted(layout.skills_dir.iterdir()):
            if child in wanted_skills:
                continue
            if child.is_symlink():
                if codex_install.remove_codex_skill_link(child, catalog_root):
                    removed.append(f"skills/{child.name}")
            elif child.is_dir() and codex_install.remove_codex_skill(child):
                removed.append(f"skills/{child.name}")
    if layout.agents_dir.is_dir():
        for child in sorted(layout.agents_dir.iterdir()):
            if (
                child.suffix == ".toml"
                and child not in wanted_agents
                and codex_install.remove_codex_agent(child)
            ):
                removed.append(f"agents/{child.name}")

    agents_md_path = layout.root_agents_md
    if agents_md_path.is_file():
        wanted = wanted_rule_blocks.get(agents_md_path, set())
        for name in iter_rule_block_names(agents_md_path.read_text(encoding="utf-8")):
            if name in wanted:
                continue
            if codex_install.remove_codex_rule_blocks(agents_md_path, name):
                removed.append(f"rule block {name} from AGENTS.md")

    for label in removed:
        ui.info(f"  - pruned Codex {label}")


def _codex_local_protected(
    project_root: Path,
) -> tuple[set[Path], set[Path], dict[Path, set[str]]]:
    """Return local-origin Codex artefacts ``--prune`` must keep.

    Reads the local-provenance registry (:mod:`codex_local_registry`) written
    by ``ai-dotfiles migrate`` and maps its recorded names back to the skill
    directories, agent ``.toml`` files, and ``AGENTS.md`` rule blocks that
    prune should treat as wanted rather than orphaned.
    """
    from ai_dotfiles.core.codex_local_registry import load_local_registry

    registry = load_local_registry(project_root)
    skills_dir = paths.project_codex_skills_dir(project_root)
    agents_dir = paths.project_codex_agents_dir(project_root)
    skills = {skills_dir / name for name in registry.get("skills", {})}
    agents = {agents_dir / f"{name}.toml" for name in registry.get("agents", {})}
    blocks: dict[Path, set[str]] = {
        project_root / rel: set(names)
        for rel, names in registry.get("rule_blocks", {}).items()
    }
    return skills, agents, blocks


def _merge_block_maps(
    base: dict[Path, set[str]], extra: dict[Path, set[str]]
) -> dict[Path, set[str]]:
    """Union two ``AGENTS.md`` path -> rule-name maps."""
    merged: dict[Path, set[str]] = {k: set(v) for k, v in base.items()}
    for path, names in extra.items():
        merged.setdefault(path, set()).update(names)
    return merged


def _apply_codex_rule_plan(
    plan: CodexRulePlan,
    label_base: Path,
    wanted_rule_blocks: dict[Path, set[str]],
) -> None:
    """Apply one rule's ``AGENTS.md`` block plan and record ownership."""
    from ai_dotfiles.core.agents_md import rule_name_of

    name = rule_name_of(plan.source)
    codex_install.apply_codex_rule_blocks(plan.source, plan.agents_md_paths)
    for agents_md_path in plan.agents_md_paths:
        wanted_rule_blocks.setdefault(agents_md_path, set()).add(name)
        ui.success(f"rules/{name} -> {_codex_label(agents_md_path, label_base)}")


def _codex_label(path: Path, project_root: Path) -> str:
    """Return a short, project-relative label for an ``AGENTS.md`` path."""
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return path.name


def _prune_codex_target(
    project_root: Path,
    wanted_skills: set[Path],
    wanted_agents: set[Path],
) -> None:
    """Remove managed Codex files no longer backed by the manifest.

    Only files carrying the ``# managed-by: ai-dotfiles`` header are
    touched — user-authored skills/agents in the same directories stay.
    Synthetic ``rule-<name>`` skills carry the header too, so an orphaned
    description-only rule's skill is pruned here like any other.
    """
    skills_dir = paths.project_codex_skills_dir(project_root)
    agents_dir = paths.project_codex_agents_dir(project_root)
    removed: list[str] = []

    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            if (
                child.is_dir()
                and child not in wanted_skills
                and codex_install.remove_codex_skill(child)
            ):
                removed.append(f"skills/{child.name}")
    if agents_dir.is_dir():
        for child in sorted(agents_dir.iterdir()):
            if (
                child.suffix == ".toml"
                and child not in wanted_agents
                and codex_install.remove_codex_agent(child)
            ):
                removed.append(f"agents/{child.name}")

    for label in removed:
        ui.info(f"  - pruned Codex {label}")


def _prune_codex_rule_blocks(
    project_root: Path, wanted_rule_blocks: dict[Path, set[str]]
) -> None:
    """Strip managed ``AGENTS.md`` blocks no longer backed by the manifest.

    Walks every ``AGENTS.md`` under the project that holds an ai-dotfiles
    managed block; any block whose rule is no longer wanted (for that
    file) is stripped. An ``AGENTS.md`` left whitespace-only is deleted.
    User-authored text is preserved.
    """
    from ai_dotfiles.core.agents_md import AGENTS_FILENAME, iter_rule_block_names

    removed: list[str] = []
    for agents_md_path in sorted(project_root.rglob(AGENTS_FILENAME)):
        if not agents_md_path.is_file():
            continue
        wanted = wanted_rule_blocks.get(agents_md_path, set())
        for name in iter_rule_block_names(agents_md_path.read_text(encoding="utf-8")):
            if name in wanted:
                continue
            if codex_install.remove_codex_rule_blocks(agents_md_path, name):
                removed.append(
                    f"{name} from {_codex_label(agents_md_path, project_root)}"
                )

    for label in removed:
        ui.info(f"  - pruned Codex rule block {label}")


def _provision_runtimes(parsed: list[Element], catalog: Path) -> bool:
    """Provision venv + shims for every domain in ``parsed``.

    Returns True if any shim was created/updated, so the caller knows to
    print the PATH hint once.
    """
    any_shim = False
    for element in parsed:
        if element.type is not ElementType.DOMAIN:
            continue
        try:
            result = provision_domain_runtime(catalog, element.name)
        except AiDotfilesError as exc:
            ui.warn(f"@{element.name}: runtime provisioning failed — {exc}")
            continue
        _report_provision_result(element.name, result)
        if result.shims_created or result.shims_updated:
            any_shim = True
    return any_shim


def _report_provision_result(domain_name: str, result: ProvisionResult) -> None:
    if result.python_packages and result.venv_path is not None:
        pkg_count = len(result.python_packages)
        noun = "package" if pkg_count == 1 else "packages"
        ui.info(
            f"  @{domain_name}: venv {result.venv_path.name} ready "
            f"({pkg_count} {noun})"
        )
    for name in result.shims_created:
        ui.info(f"  @{domain_name}: bin/{name} -> {paths.bin_dir() / name}")
    for name in result.shims_updated:
        ui.info(f"  @{domain_name}: bin/{name} updated")
    for name, reason in result.shims_skipped:
        ui.warn(f"  @{domain_name}: bin/{name} skipped — {reason}")
    for tool in result.missing_cli:
        ui.warn(
            f"  @{domain_name}: CLI tool '{tool}' is required but not on PATH — "
            "install it via your system package manager."
        )


def _maybe_print_path_hint(any_shim: bool) -> None:
    if not any_shim or bin_dir_on_path():
        return
    bin_path = paths.bin_dir()
    ui.warn(
        f"{bin_path} is not on PATH. Add this to your shell rc to use the "
        f"installed commands:\n"
        f'  export PATH="{bin_path}:$PATH"'
    )


def _print_summary(
    parsed: list[Element],
    linked_items: list[str],
    settings_written: bool,
    fragment_count: int,
    extra_global: int = 0,
) -> None:
    if settings_written:
        noun = "fragment" if fragment_count == 1 else "fragments"
        ui.info(f"  Settings: merged {fragment_count} domain {noun} -> settings.json")
    pkg_count = len(parsed)
    if pkg_count == 0 and extra_global == 0:
        ui.info("Nothing to install.")
        return
    if pkg_count == 0:
        ui.info(f"Linked {extra_global} global file{'s' if extra_global != 1 else ''}.")
        return
    ui.info(f"Installed {pkg_count} package{'s' if pkg_count != 1 else ''}.")


def _report_dsh_result(report: DshReconcileReport | None) -> None:
    """Format the core DSH lifecycle result and its precise limitations."""
    if report is None:
        return
    ui.info("DSH target:")
    print_dsh_diagnostics(report.diagnostics)
    for path in report.changed_paths:
        ui.success(str(path))


def _report_pi_result(report: PiReport) -> None:
    """Show the exact native paths and unsupported contributions."""
    ui.info("Pi target:")
    for skipped in report.skipped:
        ui.warn(f"  [SKIPPED] Pi {skipped}")
    changed = set(report.changed_paths)
    resources = set(report.resources)
    for path in report.resources:
        state = "updated" if path in changed else "up to date"
        ui.success(f"  {path} ({state})")
    for path in report.changed_paths:
        if path not in resources:
            ui.info(f"  {path} (ownership or retirement updated)")


def _report_codex_skips(report: CodexAdmissionReport) -> None:
    """Show source failures without claiming the skipped artefacts installed."""
    for entry in report.skipped:
        ui.warn(f"[SKIPPED ERROR] Codex {entry.pair.source}: {entry.error}")
    if report.skipped:
        ui.warn(
            f"Codex installation: PARTIAL ({len(report.skipped)} source errors). "
            "Supported entries continue; use --strict to refuse source errors."
        )
