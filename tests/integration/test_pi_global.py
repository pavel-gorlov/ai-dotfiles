"""Global Pi lifecycle through the public CLI."""

from __future__ import annotations

import errno
import importlib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from ai_dotfiles.core import pi_install
from tests.integration.test_pi_target import invoke, make_skill, write_project

pytestmark = pytest.mark.integration
OWNERSHIP = ".ai-dotfiles-ownership.json"


@dataclass(frozen=True)
class Scope:
    catalog: Path
    manifest: Path
    home: Path
    profile: Path
    claude: Path
    codex: Path
    dsh: Path


@pytest.fixture
def scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Scope:
    home = tmp_path / "home"
    home.mkdir()
    storage = tmp_path / "storage with spaces"
    catalog = storage / "catalog"
    make_skill(catalog / "skills" / "fixture")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("AI_DOTFILES_HOME", str(storage))
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setenv("DSH_HOME", str(home / ".dsh"))
    monkeypatch.delenv("PI_CODING_AGENT_DIR", raising=False)
    return Scope(
        catalog,
        storage / "global.json",
        home,
        home / ".pi" / "agent",
        home / ".claude",
        home / ".codex",
        home / ".dsh",
    )


def _write(path: Path, **fields: object) -> bytes:
    payload = (" " + json.dumps(fields) + "\n").encode()
    path.write_bytes(payload)
    return payload


def _tree(root: Path) -> dict[Path, bytes | str | None]:
    return {
        path.relative_to(root): (
            os.readlink(path)
            if path.is_symlink()
            else path.read_bytes() if path.is_file() else None
        )
        for path in root.rglob("*")
    }


def _legacy(scope: Scope) -> dict[Path, dict[Path, bytes | str | None]]:
    return {path: _tree(path) for path in (scope.claude, scope.codex, scope.dsh)}


def _domain(catalog: Path, name: str, *deps: str) -> Path:
    domain = catalog / name
    domain.mkdir()
    _write(domain / "domain.json", name=name, depends=deps)
    return domain


def test_enable_default_retains_raw_packages_and_only_updates_pi(scope: Scope) -> None:
    base = make_skill(scope.catalog / "skills" / "base")
    member = make_skill(
        scope.catalog / "skills" / "member", depends="depends: [skill:base]\n"
    )
    one_target = ["skill:member"]
    before = _write(
        scope.manifest, dsh_permission_mode="native", packages=one_target, extra=42
    )
    (scope.manifest.parent / "global").mkdir()
    (scope.manifest.parent / "global" / "CLAUDE.md").write_text("Claude only\n")
    baseline = _legacy(scope)

    denied = invoke(
        "install", "-g", "--enable-target", "pi", "--strict-deps", expected=1
    )
    assert "missing transitive dependencies: skill:base" in denied.output
    assert "ai-dotfiles add -g" in denied.output
    assert scope.manifest.read_bytes() == before
    assert not scope.profile.exists()

    invoke("install", "--enable-target", "pi", "-g", "--prune")
    assert json.loads(scope.manifest.read_bytes()) == {
        "dsh_permission_mode": "native",
        "packages": one_target,
        "extra": 42,
        "targets": ["claude", "pi"],
    }
    assert (scope.profile / "skills" / "base").resolve(strict=True) == base
    assert (scope.profile / "skills" / "member").resolve(strict=True) == member
    assert _legacy(scope) == baseline

    before = _write(scope.manifest, packages=one_target, targets=["claude", "pi"])
    invoke("install", "-g", "--enable-target", "pi")
    assert scope.manifest.read_bytes() == before
    assert _legacy(scope) == baseline

    invoke("install", "-g")
    assert json.loads(scope.manifest.read_bytes())["packages"] == [
        "skill:member",
        "skill:base",
    ]
    assert (scope.claude / "skills" / "base").is_symlink()
    assert (scope.claude / "CLAUDE.md").is_symlink()


def test_ordinary_pi_only_install_provisions_domain_runtime(scope: Scope) -> None:
    domain = _domain(scope.catalog, "runtime")
    make_skill(domain / "skills" / "member")
    (domain / "bin").mkdir()
    script = domain / "bin" / "fixture-tool"
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o755)
    _write(scope.manifest, targets=[], packages=["@runtime"])
    shim = scope.manifest.parent / "bin" / script.name

    invoke("install", "-g", "--enable-target", "pi")
    assert not shim.exists()
    invoke("install", "-g")
    assert shim.is_file()
    assert (scope.profile / "skills" / "member").is_symlink()

    shim.unlink()
    before = _write(scope.manifest, targets=[], packages=["@runtime"])
    invoke("install", "-g")
    assert not shim.exists()
    assert not (scope.profile / OWNERSHIP).exists()
    assert scope.manifest.read_bytes() == before


def test_deduplicate_disable_and_keep_peer_selectors(scope: Scope) -> None:
    peers = ["codex", "future", "dsh", "future"]
    _write(
        scope.manifest,
        targets=[peers[0], "pi", *peers[1:3], "pi", peers[3]],
        packages=["skill:fixture"],
    )
    scope.codex.write_bytes(b"Use no Codex operations")
    scope.dsh.write_bytes(b"Use no DSH operations")
    invoke("install", "-g", "--enable-target", "pi")
    assert json.loads(scope.manifest.read_bytes())["targets"] == [
        peers[0],
        "pi",
        *peers[1:],
    ]

    private = scope.profile / "settings.json"
    private.write_bytes(b'{"private": true}')
    invoke("install", "-g", "--disable-target", "pi")
    assert json.loads(scope.manifest.read_bytes())["targets"] == peers
    assert private.read_bytes() == b'{"private": true}'
    assert not (scope.profile / OWNERSHIP).exists()
    assert not scope.claude.exists()
    assert scope.codex.read_bytes() == b"Use no Codex operations"
    assert scope.dsh.read_bytes() == b"Use no DSH operations"

    before = _write(scope.manifest, targets=peers, packages=["@unavailable"])
    invoke("install", "-g", "--disable-target", "pi", "--strict-deps")
    assert scope.manifest.read_bytes() == before
    _write(scope.manifest, targets=["pi"])
    invoke("install", "-g", "--disable-target", "pi")
    assert json.loads(scope.manifest.read_bytes()) == {"targets": []}


@pytest.mark.parametrize(
    "args",
    [
        ("--enable-target", "pi"),
        ("--disable-target", "pi"),
        ("-g", "--enable-target", "pi", "--disable-target", "pi"),
        ("-g", "--enable-target", "codex"),
    ],
)
def test_invalid_selector_options_write_nothing(
    scope: Scope, args: tuple[str, ...]
) -> None:
    before = _write(scope.manifest, packages=["skill:fixture"])
    invoke("install", *args, expected=2)
    assert scope.manifest.read_bytes() == before
    assert not list(scope.home.iterdir())


@pytest.mark.parametrize("targets", [[], ["claude"], None])
def test_disable_absent_retires_owned_profile_without_dependencies(
    scope: Scope, targets: list[str] | None
) -> None:
    _write(scope.manifest, targets=["pi"], packages=["skill:fixture"])
    invoke("install", "-g")
    fields = {"targets": targets} if targets is not None else {}
    before = _write(scope.manifest, packages=["@unavailable"], **fields)
    invoke("install", "-g", "--disable-target", "pi", "--strict-deps")
    assert scope.manifest.read_bytes() == before
    assert not (scope.profile / OWNERSHIP).exists()
    assert not (scope.profile / "skills" / "fixture").is_symlink()
    assert not scope.claude.exists()


def test_global_status_check_and_reconcile_use_nonpersisted_closure(
    scope: Scope,
) -> None:
    _domain(scope.catalog, "prerequisite")
    make_skill(scope.catalog / "prerequisite" / "skills" / "member")
    _domain(scope.catalog, "outer", "@prerequisite")
    before = _write(scope.manifest, targets=["pi"], packages=["@outer"])
    status = invoke("status", "-g", expected=1).output
    assert "Pi target (global)" in status and "skills/member MISSING" in status
    check = invoke("reconcile", "-g", "--check", "--strict", expected=1).output
    assert "Pi drift detected" in check and "reconcile -g" in check
    assert "nothing to reconcile" not in check
    assert not scope.profile.exists()
    invoke("reconcile", "-g", "--strict")
    assert (scope.profile / "skills" / "member").is_symlink()
    invoke("status", "-g")
    invoke("reconcile", "-g", "--check")
    assert scope.manifest.read_bytes() == before

    before = _write(scope.manifest, targets=[], packages=["@unavailable"])
    check = invoke("reconcile", "-g", "--check", expected=1).output
    assert "skills/member RETIRED" in check and "nothing to reconcile" not in check
    assert (scope.profile / "skills" / "member").is_symlink()
    invoke("reconcile", "-g")
    assert not (scope.profile / OWNERSHIP).exists()
    assert scope.manifest.read_bytes() == before


@pytest.mark.parametrize("mixed", [False, True])
def test_package_deltas_and_forced_dependency_removal(
    scope: Scope, mixed: bool
) -> None:
    make_skill(scope.catalog / "skills" / "base")
    make_skill(scope.catalog / "skills" / "leaf", depends="depends: [skill:base]\n")
    _write(scope.manifest, targets=["pi", "claude"] if mixed else ["pi"], packages=[])
    assert (
        "skill:base (pulled in as a dependency)"
        in invoke("add", "-g", "skill:leaf", "--strict").output
    )
    before = scope.manifest.read_bytes()
    assert json.loads(before)["packages"] == ["skill:base", "skill:leaf"]
    assert "already installed" in invoke("add", "-g", "skill:leaf").output
    assert "depend on them" in invoke("remove", "-g", "skill:base", expected=1).output
    assert scope.manifest.read_bytes() == before
    assert (scope.profile / "skills" / "base").is_symlink()

    invoke("remove", "-g", "--force", "skill:base")
    assert json.loads(scope.manifest.read_bytes())["packages"] == ["skill:leaf"]
    assert not (scope.profile / "skills" / "base").is_symlink()
    assert not (scope.claude / "skills" / "base").is_symlink()
    invoke("install", "-g")
    assert json.loads(scope.manifest.read_bytes())["packages"] == [
        "skill:leaf",
        "skill:base",
    ]
    assert (scope.profile / "skills" / "base").is_symlink()
    assert (scope.claude / "skills" / "base").is_symlink() == mixed
    invoke("remove", "-g", "skill:leaf", "skill:base")
    assert not (scope.profile / OWNERSHIP).exists()
    assert "None of these packages" in invoke("remove", "-g", "skill:base").output


@pytest.mark.parametrize("base_absent", [False, True])
def test_forced_dependency_removal_retires_owned_rows_after_source_loss(
    scope: Scope,
    base_absent: bool,
) -> None:
    base = _domain(scope.catalog, "base")
    leaf = _domain(scope.catalog, "leaf", "@base")
    make_skill(base / "skills" / "base-member")
    make_skill(leaf / "skills" / "leaf-member")
    _write(scope.manifest, targets=["pi"], packages=["@base", "@leaf"])
    invoke("install", "-g")
    stale = scope.profile / "skills" / "base-member"
    assert stale.is_symlink()
    if base_absent:
        shutil.rmtree(base)
    else:
        _write(base / "domain.json", name="base", depends=["@base-only-missing"])

    _write(leaf / "domain.json", name="leaf", depends=["@base", "@unrelated"])
    before = scope.manifest.read_bytes()
    denied = invoke("remove", "-g", "--force", "@base", expected=1)
    assert "dependency '@unrelated'" in denied.output
    assert stale.is_symlink() and scope.manifest.read_bytes() == before

    _write(leaf / "domain.json", name="leaf", depends=["@base"])
    invoke("remove", "-g", "--force", "@base")
    assert json.loads(scope.manifest.read_bytes())["packages"] == ["@leaf"]
    assert not stale.is_symlink()
    assert (scope.profile / "skills" / "leaf-member").is_symlink()


@pytest.mark.parametrize("command", ["install", "add", "remove"])
def test_mixed_manifest_publication_preserves_a_concurrent_user_edit(
    scope: Scope, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    make_skill(scope.catalog / "skills" / "base")
    make_skill(scope.catalog / "skills" / "leaf", depends="depends: [skill:base]\n")
    args = () if command == "install" else ("skill:fixture",)
    if command == "install":
        packages = ["skill:leaf"]
    elif command == "add":
        packages = []
    else:
        packages = ["skill:fixture"]
    _write(scope.manifest, targets=["pi", "claude"], packages=packages)
    invoke("install", "-g", "--enable-target", "pi")
    previous_pi = _tree(scope.profile)
    previous_legacy = _legacy(scope)
    competing = (
        json.dumps(
            {"targets": ["pi", "claude"], "packages": packages, "user_edit": True}
        )
        + "\n"
    ).encode()
    move_leaf = pi_install._move_leaf

    def competing_capture(
        source: Path, destination: Path, **handles: int | None
    ) -> None:
        if source == scope.manifest and destination.suffix == ".old":
            source.write_bytes(competing)
        move_leaf(source, destination, **handles)

    monkeypatch.setattr(pi_install, "_move_leaf", competing_capture)
    output = invoke(command, "-g", *args, expected=1).output
    assert "Pi manifest update failed" in output and "changed at publication" in output
    assert scope.manifest.read_bytes() == competing
    assert _tree(scope.profile) == previous_pi
    assert _legacy(scope) == previous_legacy


@pytest.mark.parametrize("command", ["install", "add", "remove"])
def test_pi_preflight_precedes_every_mixed_write(scope: Scope, command: str) -> None:
    make_skill(scope.catalog / "skills" / "second")
    packages = (
        ["skill:fixture"] if command == "add" else ["skill:fixture", "skill:second"]
    )
    before = _write(
        scope.manifest, targets=["claude", "codex", "pi"], packages=packages
    )
    foreign = scope.profile / "skills" / ("second" if command == "add" else "fixture")
    foreign.parent.mkdir(parents=True)
    foreign.write_bytes(b"user file")
    legacy = _legacy(scope)
    args = {
        "install": (),
        "add": ("skill:second",),
        "remove": ("skill:second",),
    }[command]
    outcome = invoke(command, "-g", *args, expected=1)
    assert "foreign" in outcome.output
    assert scope.manifest.read_bytes() == before
    assert _legacy(scope) == legacy
    assert foreign.read_bytes() == b"user file"
    assert not (scope.profile / OWNERSHIP).exists()


@pytest.mark.parametrize("collision", ["skill", "config", "hooks"])
def test_legacy_preflight_blocks_mixed_pi_publication(
    scope: Scope, collision: str
) -> None:
    make_skill(scope.catalog / "skills" / "base")
    make_skill(scope.catalog / "skills" / "leaf", depends="depends: [skill:base]\n")
    before = _write(
        scope.manifest, targets=["claude", "pi", "codex"], packages=["skill:leaf"]
    )
    if collision == "skill":
        foreign = scope.codex / "skills" / "leaf"
        foreign.mkdir(parents=True)
        (foreign / "SKILL.md").write_text("user-owned")
    elif collision == "config":
        scope.codex.mkdir()
        (scope.codex / "config.toml").write_text("[invalid\n")
    else:
        scope.codex.mkdir()
        (scope.codex / "hooks.json").write_text("{invalid\n")
    legacy = _legacy(scope)
    expected_error = {"skill": "Codex", "config": "Invalid TOML", "hooks": "hooks.json"}
    assert expected_error[collision] in invoke("install", "-g", expected=1).output
    assert scope.manifest.read_bytes() == before
    assert not scope.profile.exists()
    assert _legacy(scope) == legacy


@pytest.mark.parametrize("command", ["add", "remove"])
def test_mixed_package_changes_preflight_existing_codex_hooks(
    scope: Scope, command: str
) -> None:
    make_skill(scope.catalog / "skills" / "new")
    before = _write(scope.manifest, targets=["pi", "codex"], packages=["skill:fixture"])
    invoke("install", "-g")
    (scope.codex / "hooks.json").write_text("{invalid\n")
    before_pi = _tree(scope.profile)
    before_legacy = _legacy(scope)

    package = "skill:new" if command == "add" else "skill:fixture"
    output = invoke(command, "-g", package, expected=1).output
    assert "Invalid JSON" in output and "hooks.json" in output
    assert scope.manifest.read_bytes() == before
    assert _tree(scope.profile) == before_pi
    assert _legacy(scope) == before_legacy


@pytest.mark.parametrize("command", ["install", "add", "remove"])
def test_mixed_package_changes_preflight_claude_settings_ownership(
    scope: Scope, command: str
) -> None:
    make_skill(scope.catalog / "skills" / "new")
    before = _write(
        scope.manifest, targets=["pi", "claude"], packages=["skill:fixture"]
    )
    invoke("install", "-g")
    ledger = scope.claude / ".ai-dotfiles-settings-ownership.json"
    ledger.write_text("{invalid\n")
    before_pi = _tree(scope.profile)
    before_legacy = _legacy(scope)
    packages = {"install": (), "add": ("skill:new",), "remove": ("skill:fixture",)}

    output = invoke(command, "-g", *packages[command], expected=1).output
    assert ledger.name in output
    assert scope.manifest.read_bytes() == before
    assert _tree(scope.profile) == before_pi
    assert _legacy(scope) == before_legacy


@pytest.mark.parametrize("mixed", [False, True], ids=["pi-only", "mixed"])
@pytest.mark.parametrize("command", ["install", "add", "remove"])
def test_late_publish_rolls_back_pi_and_retries(
    scope: Scope, monkeypatch: pytest.MonkeyPatch, command: str, mixed: bool
) -> None:
    second = make_skill(scope.catalog / "skills" / "second")
    make_skill(scope.catalog / "skills" / "base")
    make_skill(scope.catalog / "skills" / "leaf", depends="depends: [skill:base]\n")
    targets = ["claude", "pi"] if mixed else ["pi"]
    initial = ["skill:fixture"]
    if command == "remove":
        initial.append("skill:second")
    _write(scope.manifest, targets=targets, packages=initial)
    invoke("install", "-g")
    if command == "install":
        _write(scope.manifest, targets=targets, packages=[*initial, "skill:leaf"])
        expected = [*initial, "skill:leaf", "skill:base"]
        arguments = ()
    elif command == "add":
        expected = [*initial, "skill:second"]
        arguments = ("skill:second",)
    else:
        expected = ["skill:fixture"]
        arguments = ("skill:second",)

    before = scope.manifest.read_bytes()
    previous_pi = _tree(scope.profile)
    legacy = _legacy(scope)
    destination_name = OWNERSHIP if mixed else scope.manifest.name
    publish = pi_install._publish_new

    def fail_publish(source: Path, destination: Path, **fds: int | None) -> None:
        if destination.name == destination_name and source.suffix == ".new":
            raise OSError(errno.EIO, "injected late Pi failure")
        publish(source, destination, **fds)

    with monkeypatch.context() as faults:
        faults.setattr(pi_install, "_publish_new", fail_publish)
        refused = invoke(command, "-g", *arguments, expected=1)
    assert "injected late Pi failure" in refused.output
    assert _tree(scope.profile) == previous_pi
    if mixed:
        assert "Run 'ai-dotfiles install -g'" in refused.output
        assert json.loads(scope.manifest.read_bytes())["packages"] == expected
        assert _legacy(scope) != legacy
    else:
        assert "Added to" not in refused.output and "Removed from" not in refused.output
        assert scope.manifest.read_bytes() == before
        assert _legacy(scope) == legacy
        if command != "install":
            invoke(command, "-g", *arguments)
    invoke("install", "-g")
    assert json.loads(scope.manifest.read_bytes())["packages"] == expected
    if command == "add":
        assert (scope.profile / "skills" / "second").resolve(strict=True) == second
    elif command == "remove":
        assert not (scope.profile / "skills" / "second").is_symlink()
    else:
        assert (scope.profile / "skills" / "base").is_symlink()
    invoke("reconcile", "-g", "--check")


@pytest.mark.parametrize(
    "arguments",
    [
        ("install", "-g", "--enable-target", "pi"),
        ("install", "-g"),
        ("add", "-g", "skill:second"),
        ("remove", "-g", "skill:fixture"),
        ("status", "-g"),
        ("reconcile", "-g", "--check"),
    ],
)
def test_pi_planning_rejects_formatting_changes_after_selection_read(
    scope: Scope, monkeypatch: pytest.MonkeyPatch, arguments: tuple[str, ...]
) -> None:
    make_skill(scope.catalog / "skills" / "second")
    before = _write(
        scope.manifest, targets=["claude", "pi"], packages=["skill:fixture"]
    )
    changed = b"\n" + before
    install = importlib.import_module("ai_dotfiles.commands.install")
    read = install.read_pi_global_manifest

    def read_then_edit() -> pi_install.PiGlobalManifestSnapshot:
        selection = read()
        scope.manifest.write_bytes(changed)
        return selection

    monkeypatch.setattr(install, "read_pi_global_manifest", read_then_edit)
    refused = invoke(*arguments, expected=1)
    assert "manifest changed before preflight" in refused.output
    assert scope.manifest.read_bytes() == changed
    assert not list(scope.home.iterdir())


@pytest.mark.parametrize("alias", [False, True], ids=["direct", "symlink"])
def test_global_commands_reject_managed_project_profile_alias(
    scope: Scope, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, alias: bool
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    project_manifest = write_project(project, ["pi"], ["skill:fixture"])
    monkeypatch.chdir(project)
    invoke("install")
    before = _write(scope.manifest, targets=["pi"], packages=["skill:fixture"])
    project_pi = project / ".pi"
    override = project_pi
    if alias:
        override = tmp_path / "profile alias"
        override.symlink_to(project_pi, target_is_directory=True)
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(override))
    baseline = _tree(project)
    inactive = _write(scope.manifest, targets=[], packages=[])
    invoke("status", "-g")
    invoke("reconcile", "-g", "--check")
    assert _tree(project) == baseline and scope.manifest.read_bytes() == inactive
    scope.manifest.write_bytes(before)
    for args in (
        ("install", "-g"),
        ("install", "-g", "--enable-target", "pi"),
        ("install", "-g", "--disable-target", "pi"),
        ("reconcile", "-g", "--check"),
        ("status", "-g"),
        ("install",),
    ):
        assert "aliases" in invoke(*args, expected=1).output
        assert scope.manifest.read_bytes() == before
        assert _tree(project) == baseline
    assert project_manifest.is_file()
    assert not scope.profile.exists()


@pytest.mark.parametrize("invalid", ["file-url", "loop", "non-directory"])
def test_inactive_pi_retains_legacy_symlink_manifest_behavior(
    scope: Scope, monkeypatch: pytest.MonkeyPatch, invalid: str
) -> None:
    make_skill(scope.catalog / "skills" / "second")
    selected = scope.manifest.with_name("selection.json")
    original = _write(selected, packages=["skill:fixture"])
    scope.manifest.symlink_to(selected.name)
    override = scope.home / "bad-profile"
    if invalid == "file-url":
        value = "file://unavailable.example/%2F"
    else:
        value = str(override)
        if invalid == "loop":
            override.symlink_to(override)
        else:
            override.write_bytes(b"private")
    monkeypatch.setenv("PI_CODING_AGENT_DIR", value)

    invoke("install", "-g")
    assert selected.read_bytes() == original
    assert (scope.claude / "skills" / "fixture").is_symlink()
    invoke("add", "-g", "skill:second")
    invoke("status", "-g")
    invoke("reconcile", "-g", "--check")
    invoke("remove", "-g", "skill:second")
    assert scope.manifest.is_symlink()
    assert json.loads(selected.read_bytes())["packages"] == ["skill:fixture"]
    assert not scope.profile.exists()
    refused = invoke("install", "-g", "--disable-target", "pi", expected=1)
    assert "regular manifest file" in refused.output


def test_transitive_global_domain_member_updates_only_pi(
    scope: Scope, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    domain = _domain(scope.catalog, "prerequisite")
    _domain(scope.catalog, "dependent", "@prerequisite")
    project = tmp_path / "project"
    project.mkdir()
    project_manifest = write_project(project, ["pi"], ["skill:fixture"])
    monkeypatch.chdir(project)
    invoke("install")
    baseline = _tree(project)
    before = _write(
        scope.manifest,
        targets=["claude", "codex", "dsh", "pi"],
        packages=["@dependent"],
    )
    legacy = _legacy(scope)
    invoke("domain", "add", "prerequisite", "skill", "member")
    source = domain / "skills" / "member"
    installed = scope.profile / "skills" / "member"
    assert installed.resolve(strict=True) == source
    assert _tree(project) == baseline and project_manifest.is_file()
    assert _legacy(scope) == legacy
    assert scope.manifest.read_bytes() == before

    invoke("domain", "remove", "prerequisite", "skill", "member")
    assert not source.exists()
    assert not installed.is_symlink()
    assert not (scope.profile / OWNERSHIP).exists()
    assert _tree(project) == baseline
    assert _legacy(scope) == legacy
    assert scope.manifest.read_bytes() == before


@pytest.mark.parametrize("project_selected", [False, True])
@pytest.mark.parametrize("global_package", ["@unrelated", "bad-specifier"])
def test_domain_mutation_skips_unrelated_invalid_global_pi_scope(
    scope: Scope,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    project_selected: bool,
    global_package: str,
) -> None:
    domain = _domain(scope.catalog, "edited")
    _domain(scope.catalog, "unrelated", "@missing")
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    if project_selected:
        write_project(project, ["pi"], ["@edited"])
    before = _write(scope.manifest, targets=["pi"], packages=[global_package])

    invoke("domain", "add", "edited", "skill", "member")
    source = domain / "skills" / "member"
    project_skill = project / ".pi" / "skills" / "member"
    assert source.is_dir()
    assert project_skill.is_symlink() == project_selected
    invoke("domain", "remove", "edited", "skill", "member")
    assert not source.exists()
    assert not project_skill.is_symlink()
    assert scope.manifest.read_bytes() == before
    assert not scope.profile.exists()


@pytest.mark.parametrize("selected", ["@edited", "@parent"])
def test_domain_mutation_checks_malformed_packages_when_global_pi_is_affected(
    scope: Scope, selected: str
) -> None:
    domain = _domain(scope.catalog, "edited")
    _domain(scope.catalog, "parent", "@edited")
    before = _write(
        scope.manifest, targets=["pi"], packages=["bad-specifier", selected]
    )

    result = invoke("domain", "add", "edited", "skill", "member", expected=1)
    assert "Invalid element specifier" in result.output
    assert not (domain / "skills" / "member").exists()
    assert not scope.profile.exists()
    assert scope.manifest.read_bytes() == before


def test_domain_preflights_project_before_global_publication(
    scope: Scope, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    domain = _domain(scope.catalog, "shared")
    project = tmp_path / "project"
    project.mkdir()
    write_project(project, ["pi"], ["@shared"])
    monkeypatch.chdir(project)
    before = _write(scope.manifest, targets=["pi"], packages=["@shared"])
    collision = project / ".pi" / "skills" / "member"
    collision.parent.mkdir(parents=True)
    collision.write_bytes(b"foreign fixture")

    assert (
        "foreign"
        in invoke("domain", "add", "shared", "skill", "member", expected=1).output
    )
    assert not (domain / "skills" / "member").exists()
    assert not scope.profile.exists()
    assert scope.manifest.read_bytes() == before
    assert collision.read_bytes() == b"foreign fixture"


@pytest.mark.parametrize("operation", ["add", "remove"])
def test_domain_late_project_failure_restores_source_and_both_scopes_can_retry(
    scope: Scope, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    domain = _domain(scope.catalog, "shared")
    make_skill(domain / "skills" / "stable")
    source = domain / "skills" / "member"
    if operation == "remove":
        make_skill(source)
    source_before = _tree(source)
    project = tmp_path / "project"
    project.mkdir()
    project_manifest = write_project(project, ["pi"], ["@shared"])
    monkeypatch.chdir(project)
    before = _write(scope.manifest, targets=["pi"], packages=["@shared"])
    invoke("install", "-g")
    invoke("install")
    global_baseline = _tree(scope.profile)
    project_baseline = _tree(project)
    publish = pi_install._publish_new

    def fail_project(source: Path, destination: Path, **fds: int | None) -> None:
        if destination == project / ".pi" / OWNERSHIP and source.suffix == ".new":
            raise OSError(errno.EIO, "injected project Pi failure")
        publish(source, destination, **fds)

    with monkeypatch.context() as faults:
        faults.setattr(pi_install, "_publish_new", fail_project)
        refused = invoke("domain", operation, "shared", "skill", "member", expected=1)

    assert "injected project Pi failure" in refused.output
    assert "ai-dotfiles install -g --prune" in refused.output
    assert "ai-dotfiles install --prune" in refused.output
    assert source.is_dir() == (operation == "remove")
    assert _tree(source) == source_before
    assert _tree(project) == project_baseline
    assert _tree(scope.profile) != global_baseline
    assert scope.manifest.read_bytes() == before

    invoke("install", "-g", "--prune")
    invoke("install", "--prune")
    assert _tree(scope.profile) == global_baseline
    assert _tree(project) == project_baseline
    assert project_manifest.is_file()
    assert scope.manifest.read_bytes() == before
