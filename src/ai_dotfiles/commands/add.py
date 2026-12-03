"""``ai-dotfiles add`` — append packages to manifest and link them.

Thin wrapper over ``core``:

1. Parse specifiers and validate they exist in the catalog.
2. Append to manifest (``add_packages`` skips duplicates).
3. Symlink newly added elements into the Claude dir.
4. Reassemble ``settings.json`` from ALL packages in the manifest.
"""

from __future__ import annotations

import sys
from pathlib import Path

import click

from ai_dotfiles import ui
from ai_dotfiles.commands._codex_config_writer import (
    write_codex_config,
    write_codex_hooks,
    write_codex_mcp,
    write_codex_rules,
)
from ai_dotfiles.commands.install import (
    _plan_effective_global_pi,
    _preflight_codex_config,
    _preflight_global_claude,
    _read_global_targets,
    _report_codex_skips,
    _report_dsh_result,
    _report_pi_result,
)
from ai_dotfiles.core import (
    claude_copy,
    codex_global,
    codex_install,
    manifest,
    symlinks,
)
from ai_dotfiles.core.catalog_admission import (
    CodexAdmissionReport,
    apply_admitted_codex_pair,
    preflight_codex_pairs,
)
from ai_dotfiles.core.codex_layout import CodexLayout, global_layout, project_layout
from ai_dotfiles.core.codex_targets import (
    codex_skipped_domain_subdirs,
    global_demoted_rules,
    iter_codex_pairs,
    iter_codex_rule_plans,
)
from ai_dotfiles.core.completions import (
    complete_available_specifiers,
    make_completer,
)
from ai_dotfiles.core.dependencies import resolve_transitive
from ai_dotfiles.core.dsh_migrate import (
    apply_dsh_catalog_lifecycle,
    catalog_managed_paths,
    plan_dsh_catalog_lifecycle,
)
from ai_dotfiles.core.elements import (
    Element,
    ElementType,
    parse_elements,
    resolve_target_paths,
    validate_element_exists,
)
from ai_dotfiles.core.errors import AiDotfilesError, ConfigError
from ai_dotfiles.core.gitignore import sync_gitignore
from ai_dotfiles.core.mcp_apply import rebuild_claude_config
from ai_dotfiles.core.paths import (
    backup_dir,
    catalog_dir,
    claude_global_dir,
    find_project_root,
    global_manifest_path,
    project_claude_dir,
    project_manifest_path,
)
from ai_dotfiles.core.pi_install import (
    apply_pi_global,
    apply_pi_project,
    plan_pi_project,
    publish_pi_global_manifest,
)
from ai_dotfiles.core.settings_merge import (
    assemble_settings,
    collect_domain_fragments,
    collect_fragment_contributions,
    load_fragment,
    strip_owned,
    write_settings,
)
from ai_dotfiles.core.settings_ownership import (
    delete_settings_ownership,
    load_settings_ownership,
    save_settings_ownership,
)
from ai_dotfiles.core.settings_ownership import (
    is_empty as settings_ownership_is_empty,
)


def _resolve_scope(is_global: bool) -> tuple[Path, Path, Path | None]:
    """Return ``(manifest_path, claude_dir, project_root)`` for the scope.

    ``project_root`` is ``None`` for the global scope.
    """
    if is_global:
        return global_manifest_path(), claude_global_dir(), None

    root = find_project_root()
    if root is None:
        raise ConfigError(
            "No project found. Run 'ai-dotfiles init' first or pass -g for global."
        )
    return project_manifest_path(root), project_claude_dir(root), root


def _link_element(
    element: Element, claude_dir: Path, catalog: Path, link_mode: str
) -> None:
    """Materialise a single element into ``claude_dir``.

    In ``copy`` mode the element's content is copied (a self-contained
    snapshot); in ``symlink`` mode it is symlinked into the catalog.
    """
    if link_mode == "copy":
        claude_copy.copy_element(element, claude_dir, catalog)
        return
    pairs = resolve_target_paths(element, claude_dir, catalog)
    for source, target in pairs:
        symlinks.safe_symlink(source, target, backup_dir())


def _link_codex_element(
    element: Element,
    layout: CodexLayout,
    catalog: Path,
    *,
    admission: CodexAdmissionReport | None = None,
) -> None:
    """Render and write Codex artefacts for a single element.

    Skills become ``<skills_dir>/<name>/`` (generated ``SKILL.md`` +
    copied support files) — at global scope an in-limits skill is
    symlinked into the catalog instead (the gated-symlink rule); agents
    become ``<agents_dir>/<name>.toml``. Rules dispatch by ``RuleClass``
    (ADR ai-1-2): always-on / path-scoped rules write managed blocks
    into one or more ``AGENTS.md`` files, description-only rules render
    as synthetic ``rule-<name>`` skills (path-scoped ones join them at
    global scope — warned). Domain ``hooks/`` has no Codex surface — the
    skip is reported.
    """
    admission = admission or preflight_codex_pairs([element], layout, catalog)
    for sub in codex_skipped_domain_subdirs(element, catalog):
        ui.warn(
            f"@{element.name}: {sub}/ skipped for the Codex target "
            f"(Codex has no hook harness)."
        )
    if layout.project_root is None:
        for name in global_demoted_rules(element, catalog):
            ui.warn(
                f"rule:{name} is path-scoped — the global scope has no "
                f"per-directory AGENTS.md surface; rendering as "
                f"skills/rule-{name} instead."
            )
    for pair in iter_codex_pairs(element, layout, catalog):
        entry = admission.by_pair[pair]
        if entry.error is not None:
            ui.warn(f"[SKIPPED ERROR] Codex {pair.source}: {entry.error}")
            continue
        apply_admitted_codex_pair(pair, global_scope=layout.project_root is None)
    for plan in iter_codex_rule_plans(element, layout, catalog):
        if layout.project_root is None:
            codex_global.ensure_not_reserved(plan.source)
        codex_install.apply_codex_rule_blocks(plan.source, plan.agents_md_paths)


def _rebuild_settings(manifest_path: Path, claude_dir: Path, catalog: Path) -> None:
    """Reassemble ``settings.json`` from fragments while preserving user edits.

    Used for the global scope (no MCP wiring). Strips entries that the
    previous rebuild owned (per ownership file), then merges current
    fragments into the user-only base, then records new ownership.
    """
    packages = manifest.get_packages(manifest_path)
    fragments = collect_domain_fragments(packages, catalog)
    settings_path = claude_dir / "settings.json"

    existing = (
        load_fragment(settings_path)
        if settings_path.is_file() and not settings_path.is_symlink()
        else {}
    )
    prev_ownership = load_settings_ownership(claude_dir)
    user_base = strip_owned(existing, prev_ownership)
    settings = assemble_settings(fragments, base=user_base)
    new_ownership = collect_fragment_contributions(fragments)

    if settings:
        if settings_path.is_symlink():
            settings_path.unlink()
        write_settings(settings, settings_path)
    elif settings_path.exists() or settings_path.is_symlink():
        settings_path.unlink()

    if settings_ownership_is_empty(new_ownership):
        delete_settings_ownership(claude_dir)
    else:
        save_settings_ownership(claude_dir, new_ownership)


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
    if not manifest.get_flag(global_manifest_path(), "manage_gitignore", True):
        return
    paths = catalog_managed_paths(project_root, claude_dir)
    sync_gitignore(project_root, paths)


@click.command()
@click.argument(
    "packages",
    nargs=-1,
    required=True,
    shell_complete=make_completer(complete_available_specifiers),
)
@click.option(
    "-g", "--global", "is_global", is_flag=True, help="Operate on global manifest."
)
@click.option(
    "--no-gitignore",
    is_flag=True,
    help="Do not touch .gitignore even if the project manages vendored "
    "symlink paths.",
)
@click.option(
    "--strict",
    is_flag=True,
    help="Refuse source/adaptation errors instead of installing the supported subset.",
)
def add(
    packages: tuple[str, ...],
    is_global: bool,
    no_gitignore: bool,
    strict: bool = False,
) -> None:
    """Add PACKAGES to the manifest and install them for selected targets."""
    try:
        user_elements = parse_elements(list(packages))

        catalog = catalog_dir()
        for element in user_elements:
            validate_element_exists(element, catalog)

        manifest_path, claude_dir, project_root = _resolve_scope(is_global)
        # Both scopes honour the manifest's `targets` (the global Codex
        # target landed with the codex-global-target work, superseding
        # ADR ai-1-3's project-only restriction). Copy mode stays a
        # project concern — the global `.claude/` sits next to the
        # catalog, so symlinks always resolve there.
        targets, snapshot = (
            _read_global_targets(manifest_path)
            if is_global
            else (manifest.get_targets(manifest_path), None)
        )
        link_mode = "symlink" if is_global else manifest.get_link_mode(manifest_path)
        codex_layout = (
            (
                project_layout(project_root)
                if project_root is not None
                else global_layout()
            )
            if "codex" in targets
            else None
        )
        # Expand each user-supplied element to include its transitive deps,
        # in topological order (deps appear first). The user's explicit
        # ones come at the end of each subtree so the manifest reads
        # naturally — base layer first, leaf last.
        expanded = resolve_transitive(catalog, user_elements)
        explicit_set = {el.raw for el in user_elements}

        raw_items = [element.raw for element in expanded]
        manifest_name = manifest_path.name
        existing_packages = (
            list(snapshot.packages)
            if snapshot is not None
            else manifest.get_packages(manifest_path)
        )
        if all(raw in existing_packages for raw in raw_items):
            ui.info(f"All packages already installed in {manifest_name}")
            return
        new_items = list(
            dict.fromkeys(raw for raw in raw_items if raw not in existing_packages)
        )
        updated_packages = [*existing_packages, *new_items]
        all_packages = list(dict.fromkeys(updated_packages))
        global_pi_plan = _plan_effective_global_pi(
            snapshot, updated_packages, catalog, update_packages=True
        )
        project_pi_plan = plan_pi_project(
            project_root,
            updated_packages,
            catalog,
            targets,
            original_packages=existing_packages,
        )
        pi_plan = global_pi_plan or project_pi_plan
        defer_manifest = pi_plan is not None and not pi_plan.has_legacy_target
        codex_admission = (
            preflight_codex_pairs(
                parse_elements(all_packages), codex_layout, catalog, strict=strict
            )
            if codex_layout is not None
            else None
        )
        plan_dsh_catalog_lifecycle(
            project_root,
            all_packages,
            catalog,
            targets,
            mode="copy" if link_mode == "copy" else "link",
            strict=strict,
        )
        if global_pi_plan is not None and "claude" in targets:
            _preflight_global_claude(all_packages, claude_dir, catalog)
        if global_pi_plan is not None and codex_layout is not None:
            _preflight_codex_config(all_packages, codex_layout, catalog)

        pi_report = (
            apply_pi_global(global_pi_plan)
            if global_pi_plan is not None and defer_manifest
            else None
        )
        if global_pi_plan is not None and not defer_manifest:
            publish_pi_global_manifest(global_pi_plan)
        added = (
            new_items
            if defer_manifest or global_pi_plan is not None
            else manifest.add_packages(manifest_path, raw_items)
        )
        added_set = set(added)
        ui.info(f"Added to {manifest_name}:")
        if "claude" in targets:
            claude_dir.mkdir(parents=True, exist_ok=True)
        for element in expanded:
            if element.raw not in added_set:
                continue
            if "claude" in targets:
                _link_element(element, claude_dir, catalog, link_mode)
            if element.raw in explicit_set:
                ui.success(element.raw)
            else:
                ui.success(f"{element.raw} (pulled in as a dependency)")

        has_domain = any(el.type is ElementType.DOMAIN for el in expanded)
        if "claude" in targets:
            if project_root is not None:
                rebuild_claude_config(
                    manifest_path=manifest_path,
                    claude_dir=claude_dir,
                    catalog=catalog,
                    project_root=project_root,
                    backup_root=backup_dir(),
                    warn=ui.warn,
                )
            else:
                _rebuild_settings(manifest_path, claude_dir, catalog)
            if has_domain:
                ui.info(f"Settings: rebuilt {claude_dir.name}/settings.json")

        _report_dsh_result(
            apply_dsh_catalog_lifecycle(
                project_root,
                all_packages,
                catalog,
                targets,
                mode="copy" if link_mode == "copy" else "link",
                strict=strict,
            )
        )
        if codex_layout is not None:
            if codex_admission is not None:
                _report_codex_skips(codex_admission)
            for element in expanded:
                if element.raw in added_set:
                    _link_codex_element(
                        element, codex_layout, catalog, admission=codex_admission
                    )
            # The codex_config writers round-trip the WHOLE managed region,
            # so feed them every package now in the manifest — not just the
            # freshly-added ones. Passing a delta would drop a sibling
            # domain's [ai_dotfiles] / [mcp_servers] content.
            ui.info("Codex target:")
            all_packages = manifest.get_packages(manifest_path)
            write_codex_config(all_packages, codex_layout.codex_dir, catalog)
            write_codex_mcp(all_packages, codex_layout.codex_dir, catalog)
            write_codex_hooks(all_packages, codex_layout.codex_dir, catalog)
            write_codex_rules(all_packages, codex_layout.codex_dir, catalog)

        if global_pi_plan is not None:
            if pi_report is None:
                pi_report = apply_pi_global(global_pi_plan, manifest_mode="legacy")
            _report_pi_result(pi_report)
        elif project_pi_plan is not None:
            _report_pi_result(
                apply_pi_project(
                    project_pi_plan,
                    manifest_change=updated_packages if defer_manifest else None,
                )
            )

        _maybe_sync_gitignore(
            project_root=project_root,
            claude_dir=claude_dir,
            manifest_path=manifest_path,
            no_gitignore=no_gitignore,
        )

    except AiDotfilesError as exc:
        ui.error(str(exc))
        sys.exit(exc.exit_code)
