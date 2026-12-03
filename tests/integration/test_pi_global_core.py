"""Global Pi planning, bounded publication, and pinned native discovery."""

from __future__ import annotations

import errno
import inspect
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ai_dotfiles.core import pi_install
from ai_dotfiles.core.errors import ConfigError, LinkError, SourceError
from ai_dotfiles.core.paths import pi_agent_dir
from ai_dotfiles.core.pi_install import (
    PiGlobalManifestUpdate,
    apply_pi_global,
    apply_pi_project,
    plan_pi_global,
    plan_pi_project,
    read_pi_global_manifest,
)
from tests.integration.test_pi_mcp import (
    _STDIO_FIXTURE,
    _list_mcp,
    _mcp_result,
    fragment,
    write_json,
)
from tests.integration.test_pi_target import make_skill, write_project

pytestmark = pytest.mark.integration
OWNERSHIP = Path(".ai-dotfiles-ownership.json")
HOOKS = Path("extensions/ai-dotfiles-hooks.js")
MCP = Path("mcp.json")
SKILL = Path("skills/fixture")
PACKAGES = ["skill:fixture"]


@pytest.fixture
def scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PI_CODING_AGENT_DIR", raising=False)
    storage = tmp_path / "catalog with spaces"
    catalog = storage / "catalog"
    make_skill(catalog / SKILL)
    monkeypatch.setenv("AI_DOTFILES_HOME", str(storage))
    return home, catalog, storage / "global.json"


@pytest.mark.parametrize("peer", ["Claude", "Codex", "DSH"])
@pytest.mark.parametrize("alias", ["profile", "skills", "late"])
def test_global_profile_rejects_shared_target_skills(
    scope: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    peer: str,
    alias: str,
) -> None:
    home, catalog, manifest = scope
    peer_home = home / f".{peer.lower()}"
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setenv("DSH_HOME", str(home / ".dsh"))
    peer_skills = peer_home / "skills"
    peer_skills.mkdir(parents=True)
    profile = pi_agent_dir()
    if alias == "profile":
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(peer_home))
    elif alias == "skills":
        profile.mkdir(parents=True)
        (profile / "skills").symlink_to(peer_skills, target_is_directory=True)
    if alias == "late":
        plan = _enable(PACKAGES, catalog)
        profile.mkdir(parents=True)
        (profile / "skills").symlink_to(peer_skills, target_is_directory=True)
        with pytest.raises(LinkError, match=f"aliases {peer} skills"):
            apply_pi_global(plan)
    else:
        with pytest.raises(ConfigError, match=f"aliases {peer} skills"):
            _enable(PACKAGES, catalog)
    assert not list(peer_skills.iterdir())
    assert not manifest.exists()


def _enable(packages: list[str], catalog: Path) -> pi_install.PiPlan:
    current = read_pi_global_manifest()
    targets = [*current.targets, "pi"]
    plan = plan_pi_global(
        packages,
        catalog,
        targets,
        manifest_update=PiGlobalManifestUpdate(current.raw, targets=targets),
    )
    assert plan is not None
    return plan


def test_missing_filesystem_root_stops_directory_preflight(
    scope: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    home, _, _ = scope
    filesystem_root = Path(home.anchor)
    missing = filesystem_root / "missing" / "profile"
    checked: list[Path] = []

    def missing_lstat(path: Path) -> None:
        assert path not in checked
        checked.append(path)

    monkeypatch.setattr(pi_install, "_lstat", missing_lstat)
    with pytest.raises(ConfigError, match="filesystem root is unavailable"):
        pi_install._plan_directory(missing)
    assert checked == [missing, missing.parent, filesystem_root]


def _hook_domain(catalog: Path) -> None:
    domain = catalog / "gitflow"
    hooks = domain / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    for name in ("route-to-agent.sh", "pr-review-nudge.sh"):
        (hooks / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    prefix = "$CLAUDE_PROJECT_DIR/.claude/hooks/"
    route = prefix + "route-to-agent.sh"
    write_json(domain / "domain.json", {"name": "gitflow"})
    write_json(
        domain / "settings.fragment.json",
        {
            "hooks": {
                "PreToolUse": [
                    {
                        "matcher": "Bash",
                        "hooks": [
                            {"type": "command", "command": route, "if": "Bash(git *)"},
                            {"type": "command", "command": route, "if": "Bash(gh *)"},
                        ],
                    }
                ],
                "PostToolUse": [
                    {
                        "matcher": "Bash",
                        "hooks": [
                            {
                                "type": "command",
                                "command": prefix + "pr-review-nudge.sh",
                            }
                        ],
                    }
                ],
            }
        },
    )


def test_native_profile_spelling(
    scope: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    home, _, _ = scope
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "")
    assert pi_agent_dir() == home / ".pi/agent"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", "~/ profile ")
    assert pi_agent_dir() == home / " profile "
    monkeypatch.setenv("PI_CODING_AGENT_DIR", " subdir/../ profile ")
    assert pi_agent_dir() == Path.cwd() / " profile "
    monkeypatch.setenv("PI_CODING_AGENT_DIR", (home / "file URI").as_uri())
    assert pi_agent_dir() == home / "file URI"
    alias = Path.cwd() / "profile alias"
    alias.symlink_to(home, target_is_directory=True)
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(alias))
    assert pi_agent_dir() == alias


@pytest.mark.parametrize("override", [False, True])
def test_global_install_and_owned_retirement(
    scope: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch, override: bool
) -> None:
    home, catalog, manifest = scope
    profile = home / ("override with spaces" if override else ".pi/agent")
    if override:
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    _hook_domain(catalog)
    fragment(catalog, "mcp", {"fixture": {"command": "fixture-mcp"}})
    packages = [*PACKAGES, "@gitflow", "@mcp"]
    original = b' {"packages":["skill:fixture"],"other":{"keep":"value"}}\r\n'
    manifest.write_bytes(original)
    gitignore = Path.cwd() / ".gitignore"
    gitignore.write_bytes(b"fixture contents\n")

    plan = _enable(packages, catalog)
    assert plan.report.resources == (HOOKS, MCP, SKILL)
    assert not profile.exists()
    assert manifest.read_bytes() == original
    report = apply_pi_global(plan)
    assert set(report.changed_paths) == {HOOKS, MCP, SKILL, OWNERSHIP}
    assert (profile / SKILL).is_symlink()
    assert os.readlink(profile / SKILL) == str((catalog / SKILL).resolve())
    assert (profile / HOOKS).is_file()
    assert json.loads((profile / OWNERSHIP).read_bytes())["scope"] == "user"
    selected = read_pi_global_manifest()
    assert selected.packages == tuple(PACKAGES)
    assert selected.targets == ("claude", "pi")
    assert list(json.loads(manifest.read_bytes())) == ["packages", "other", "targets"]

    plan = plan_pi_global(packages, catalog, selected.targets)
    assert plan is not None
    assert plan.report.drift == apply_pi_global(plan).changed_paths == ()

    settings = profile / "settings.json"
    settings.write_bytes(b'{"foreign": true}\n')
    foreign_skill = make_skill(profile / "skills/foreign")
    data = json.loads((profile / MCP).read_bytes())
    data["mcpServers"]["foreign"] = {"command": "private"}
    data["autoEnableCodemode"] = False
    write_json(profile / MCP, data)
    shutil.rmtree(catalog / SKILL)
    desired = ["claude"]
    plan = plan_pi_global(
        (),
        catalog,
        desired,
        manifest_update=PiGlobalManifestUpdate(selected.raw, targets=desired),
    )
    assert plan is not None
    assert any("RETIRED" in item for item in plan.report.drift)
    assert (profile / SKILL).is_symlink()
    apply_pi_global(plan)
    assert not (profile / SKILL).is_symlink()
    assert not (profile / HOOKS).exists()
    assert not (profile / OWNERSHIP).exists()
    assert foreign_skill.is_dir()
    assert json.loads((profile / MCP).read_bytes()) == {
        "mcpServers": {"foreign": {"command": "private"}},
        "autoEnableCodemode": False,
    }
    assert settings.read_bytes() == b'{"foreign": true}\n'
    assert gitignore.read_bytes() == b"fixture contents\n"
    assert read_pi_global_manifest().targets == ("claude",)


def test_manifest_absence_and_noop_leave_raw_fields_untouched(
    scope: tuple[Path, Path, Path],
) -> None:
    home, catalog, manifest = scope
    missing = read_pi_global_manifest()
    assert missing == (None, (), ("claude",))
    assert plan_pi_global((), catalog, missing.targets) is None
    plan = plan_pi_global(
        (),
        catalog,
        missing.targets,
        manifest_update=PiGlobalManifestUpdate(
            missing.raw, packages=(), targets=["claude"]
        ),
    )
    assert plan is not None
    assert apply_pi_global(plan).changed_paths == ()
    assert not manifest.exists()
    assert not (home / ".pi").exists()

    manifest.write_bytes(b' { "other": 1 }\r\n')
    before = read_pi_global_manifest()
    plan = plan_pi_global(
        (),
        catalog,
        before.targets,
        manifest_update=PiGlobalManifestUpdate(before.raw, targets=["claude"]),
    )
    assert plan is not None
    apply_pi_global(plan)
    assert manifest.read_bytes() == before.raw
    apply_pi_global(_enable([], catalog))
    assert json.loads(manifest.read_bytes()) == {
        "other": 1,
        "targets": ["claude", "pi"],
    }


def test_unselected_pi_leaves_a_non_directory_destination_to_its_owner(
    scope: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, catalog, _ = scope
    project = Path.cwd()
    profile = project / "profile"
    local_config = project / ".pi"
    profile.write_bytes(b"global user data")
    local_config.write_bytes(b"project user data")
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    assert plan_pi_global([], catalog, ["claude"]) is None
    assert plan_pi_project(project, [], catalog, ["claude"]) is None
    assert profile.read_bytes() == b"global user data"
    assert local_config.read_bytes() == b"project user data"


def test_preimage_conflict_including_formatting_only_edits(
    scope: tuple[Path, Path, Path],
) -> None:
    _, catalog, manifest = scope
    for new in (b"{}", b"{ }\r\n"):
        before = read_pi_global_manifest()
        manifest.write_bytes(new)
        with pytest.raises(ConfigError, match="manifest changed before preflight"):
            plan_pi_global(
                PACKAGES,
                catalog,
                ["claude", "pi"],
                manifest_update=PiGlobalManifestUpdate(
                    before.raw, targets=["claude", "pi"]
                ),
            )
    assert manifest.read_bytes() == b"{ }\r\n"
    assert not pi_agent_dir().exists()


@pytest.mark.parametrize("alias", ["lexical", "canonical", "current-project"])
def test_profile_rejects_managed_project_aliases(
    scope: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    alias: str,
) -> None:
    _, catalog, manifest = scope
    project = tmp_path / "project"
    project.mkdir()
    project_manifest = write_project(project, ["pi"], ["@mcp"])
    fragment(catalog, "mcp", {"fixture": {"command": "fixture-mcp"}})
    plan = plan_pi_project(project, ["@mcp"], catalog, ["pi"])
    assert plan is not None
    apply_pi_project(plan)
    registry = project / ".pi" / OWNERSHIP
    original = registry.read_bytes()
    assert json.loads(original)["skills"] == {}
    if alias == "canonical":
        project_manifest.unlink()  # The project ownership alone is sufficient.
        override = tmp_path / "indirect"
        override.symlink_to(project / ".pi", target_is_directory=True)
    elif alias == "current-project":
        override = project / "elsewhere"
        (project / ".pi").rename(override)
        (project / ".pi").symlink_to(override, target_is_directory=True)
        monkeypatch.chdir(project)
    else:
        override = project / ".pi"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(override))
    with pytest.raises(ConfigError, match="aliases a project directory"):
        _enable([], catalog)
    with pytest.raises(ConfigError, match="aliases a project directory"):
        plan_pi_global(
            (),
            catalog,
            ["claude"],
            manifest_update=PiGlobalManifestUpdate(None, targets=["claude"]),
        )
    assert not manifest.exists()
    assert registry.read_bytes() == original


def test_project_rejects_user_profile_even_when_alias_added_after_plan(
    scope: tuple[Path, Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, catalog, _ = scope
    fragment(catalog, "mcp", {"fixture": {"command": "fixture-mcp"}})
    apply_pi_global(_enable(["@mcp"], catalog))
    profile = pi_agent_dir()
    original = (profile / OWNERSHIP).read_bytes()
    assert json.loads(original)["skills"] == {}
    assert json.loads(original)["scope"] == "user"
    project = tmp_path / "project"
    project.mkdir()
    write_project(project, ["pi"], PACKAGES)
    plan = plan_pi_project(project, PACKAGES, catalog, ["pi"])
    assert plan is not None
    (project / ".pi").symlink_to(profile, target_is_directory=True)
    with pytest.raises(LinkError, match="aliases the user profile"):
        apply_pi_project(plan)
    with pytest.raises(ConfigError, match="aliases the user profile"):
        plan_pi_project(project, PACKAGES, catalog, ["pi"])
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(project / ".pi"))
    with pytest.raises(ConfigError, match="aliases a project directory"):
        plan_pi_global(["@mcp"], catalog, ["claude", "pi"])
    assert (profile / OWNERSHIP).read_bytes() == original


def test_global_apply_rechecks_user_profile_alias(
    scope: tuple[Path, Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, catalog, manifest = scope
    project = tmp_path / "project"
    project.mkdir()
    profile = project / ".pi"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    plan = _enable(PACKAGES, catalog)
    write_project(project, ["pi"], [])
    with pytest.raises(LinkError, match="aliases a project directory"):
        apply_pi_global(plan)
    assert not profile.exists()
    assert not manifest.exists()


def test_foreign_mcp_collisions_and_invalid_config_name_user_path(
    scope: tuple[Path, Path, Path],
) -> None:
    _, catalog, manifest = scope
    fragment(catalog, "mcp", {"fixture-name": {"command": "fixture-mcp"}})
    profile = pi_agent_dir()
    profile.mkdir(parents=True)
    config = profile / MCP
    write_json(config, {"mcpServers": {"fixture_name": {"command": "foreign"}}})
    before = config.read_bytes()
    with pytest.raises(ConfigError, match=r"name collision: mcp\.json.*fixture_name"):
        _enable(["@mcp"], catalog)
    assert config.read_bytes() == before
    config.write_text('{"mcpServers": []}', encoding="utf-8")
    with pytest.raises(ConfigError, match=r"mcp\.json: mcpServers must"):
        _enable(["@mcp"], catalog)
    assert not manifest.exists()
    assert not (profile / OWNERSHIP).exists()


def test_malicious_destination_parent_is_refused(
    scope: tuple[Path, Path, Path],
    tmp_path: Path,
) -> None:
    _, catalog, manifest = scope
    profile = pi_agent_dir()
    profile.mkdir(parents=True)
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (profile / SKILL.parent).symlink_to(foreign, target_is_directory=True)
    with pytest.raises(ConfigError, match="requires a real directory"):
        _enable(PACKAGES, catalog)
    assert not list(foreign.iterdir())
    assert not manifest.exists()


def test_unchanged_mcp_edit_rolls_back_a_global_package_update(
    scope: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, catalog, manifest = scope
    profile = pi_agent_dir()
    fragment(catalog, "mcp", {"fixture": {"command": "original-mcp"}})
    write_json(manifest, {"targets": ["pi"], "packages": ["@mcp"]})
    current = read_pi_global_manifest()
    initial = plan_pi_global(current.packages, catalog, current.targets)
    assert initial is not None
    apply_pi_global(initial)
    ownership_before = (profile / OWNERSHIP).read_bytes()
    packages = ["@mcp", *PACKAGES]
    plan = plan_pi_global(
        packages,
        catalog,
        current.targets,
        manifest_update=PiGlobalManifestUpdate(current.raw, packages=packages),
    )
    assert plan is not None
    assert all(change.path != MCP for change in plan.changes)

    publish = pi_install._publish_new
    mcp = profile / MCP
    competing = b'{"mcpServers":{"fixture":{"command":"edited-mcp"}}}\n'

    def publish_with_edit(source: Path, destination: Path, **fds: int | None) -> None:
        if destination == manifest:
            edited = mcp.with_suffix(".user-edit")
            edited.write_bytes(competing)
            edited.replace(mcp)
        publish(source, destination, **fds)

    monkeypatch.setattr(pi_install, "_publish_new", publish_with_edit)
    with pytest.raises(LinkError, match="destination changed.*mcp.json"):
        apply_pi_global(plan)
    assert manifest.read_bytes() == current.raw
    assert (profile / OWNERSHIP).read_bytes() == ownership_before
    assert not (profile / SKILL).is_symlink()
    assert mcp.read_bytes() == competing


@pytest.mark.parametrize(
    "failure",
    [
        "late-write",
        "first-creator",
        "capture-race",
        "blocked-restore",
        "source-race",
        "interrupt",
    ],
)
def test_manifest_publication_rolls_back_and_preserves_custody(
    scope: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    home, catalog, manifest = scope
    original = b' {"packages":["skill:fixture"]}\r\n'
    competing = b'{"private":true}\n'
    if failure != "first-creator":
        manifest.write_bytes(original)
    plan = _enable(PACKAGES, catalog)
    publish = pi_install._publish_new
    move = pi_install._move_leaf
    fired = False

    def publish_fault(source: Path, destination: Path, **fds: int | None) -> None:
        nonlocal fired
        if destination == manifest and not fired:
            fired = True
            if failure in ("first-creator", "blocked-restore"):
                destination.write_bytes(competing)
            elif failure == "late-write":
                raise OSError("injected late manifest publication")
            elif failure == "source-race":
                (catalog / SKILL / "SKILL.md").write_text(
                    "---\nname: fixture\ndescription: Concurrently changed.\n---\n"
                )
            elif failure == "interrupt":
                publish(source, destination, **fds)
                raise KeyboardInterrupt
        publish(source, destination, **fds)

    def move_fault(source: Path, destination: Path, **fds: int | None) -> None:
        nonlocal fired
        if source == manifest and not fired and failure == "capture-race":
            fired = True
            source.write_bytes(competing)
        move(source, destination, **fds)

    monkeypatch.setattr(pi_install, "_publish_new", publish_fault)
    monkeypatch.setattr(pi_install, "_move_leaf", move_fault)
    with pytest.raises(
        KeyboardInterrupt if failure == "interrupt" else LinkError
    ) as error:
        apply_pi_global(plan)
    assert fired
    assert not (home / ".pi").exists()
    assert manifest.read_bytes() == (
        competing
        if failure in ("first-creator", "capture-race", "blocked-restore")
        else original
    )
    assert not list(home.rglob(".ai-dotfiles-pi-*"))
    custody = list(manifest.parent.glob(".ai-dotfiles-pi-*"))
    if failure == "blocked-restore":
        assert f"files retained at {custody[0]}" in str(error.value)
        assert [leaf.read_bytes() for leaf in custody[0].glob("*.old")] == [original]
    else:
        assert custody == []


@pytest.mark.parametrize("shared_root", [True, False])
def test_staging_on_destination_filesystems_and_deduplicated_locks(
    scope: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
    shared_root: bool,
) -> None:
    _, catalog, manifest = scope
    if shared_root:
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(manifest.parent))
    profile = pi_agent_dir()
    manifest.write_bytes(b"{}")
    plan = _enable(PACKAGES, catalog)
    publish = pi_install._publish_new
    move = pi_install._move_leaf
    seen: list[Path] = []

    def device(path: Path) -> int:
        return int(not shared_root and path.is_relative_to(profile))

    def publish_same_filesystem(
        source: Path,
        destination: Path,
        **fds: int | None,
    ) -> None:
        if device(source) != device(destination):
            raise OSError(errno.EXDEV, "simulated different devices")
        seen.append(destination)
        publish(source, destination, **fds)

    def move_same_filesystem(
        source: Path,
        destination: Path,
        **fds: int | None,
    ) -> None:
        if device(source) != device(destination):
            raise OSError(errno.EXDEV, "simulated different devices")
        move(source, destination, **fds)

    monkeypatch.setattr(pi_install, "_publish_new", publish_same_filesystem)
    monkeypatch.setattr(pi_install, "_move_leaf", move_same_filesystem)
    apply_pi_global(plan)
    assert seen == [profile / SKILL, profile / OWNERSHIP, manifest]


def test_legacy_apply_validates_committed_bytes_and_preserves_packages_on_failure(
    scope: tuple[Path, Path, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, catalog, manifest = scope
    write_json(manifest, {"targets": ["claude", "pi"], "packages": []})
    snapshot = read_pi_global_manifest()
    assert snapshot.raw is not None
    plan = plan_pi_global(
        PACKAGES,
        catalog,
        snapshot.targets,
        manifest_update=PiGlobalManifestUpdate(snapshot.raw, packages=PACKAGES),
    )
    assert plan is not None and plan.updated_manifest is not None
    with pytest.raises(LinkError, match="manifest changed after preflight"):
        apply_pi_global(plan, manifest_mode="legacy")
    previous = plan.updated_manifest.replace(b"\n", b"\r\n")
    manifest.write_bytes(previous)
    publish = pi_install._publish_new

    def fault(source: Path, destination: Path, **fds: int | None) -> None:
        if destination.name == OWNERSHIP.name:
            raise OSError("late Pi publication failure")
        publish(source, destination, **fds)

    with monkeypatch.context() as faults:
        faults.setattr(pi_install, "_publish_new", fault)
        with pytest.raises(LinkError, match="ai-dotfiles install -g"):
            apply_pi_global(plan, manifest_mode="legacy")
    assert manifest.read_bytes() == previous
    assert not pi_agent_dir().exists()
    assert SKILL in apply_pi_global(plan, manifest_mode="legacy").changed_paths
    assert manifest.read_bytes() == previous


def _native_pi(home: Path, *, override: bool) -> tuple[Path, Path, dict[str, str]]:
    configured = os.environ.get("PI_BIN")
    if configured is None:
        pytest.skip("set PI_BIN to the isolated Pi 1.6.1 executable")
    pi = Path(configured).absolute()
    node = shutil.which("node")
    assert node is not None
    env = {
        "PATH": os.pathsep.join((str(Path(node).resolve().parent), "/usr/bin", "/bin")),
        "HOME": str(home),
        "TMPDIR": str(home),
        "PI_OFFLINE": "1",
        "PI_TELEMETRY": "0",
    }
    profile = pi_agent_dir()
    if override:
        env["PI_CODING_AGENT_DIR"] = str(profile)
    version = subprocess.run(
        [pi, "--version"],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    assert version.stdout.strip() == "1.6.1"
    return pi, profile, env


def _rpc_skill(
    pi: Path,
    project: Path,
    env: dict[str, str],
    *,
    trusted: bool = False,
) -> tuple[dict[str, Any], str]:
    result = subprocess.run(
        [
            pi,
            "--offline",
            "--no-session",
            "--no-context-files",
            "--no-prompt-templates",
            "--mode",
            "rpc",
            "--approve" if trusted else "--no-approve",
            "--no-mcp",
            "--model",
            "fixture/fixture",
        ],
        cwd=project,
        env=env,
        input='{"type":"get_commands","id":"fixture"}\n',
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    response = next(
        record
        for line in result.stdout.splitlines()
        if (record := json.loads(line)).get("id") == "fixture"
    )
    assert response["success"]
    skills = [
        command
        for command in response["data"]["commands"]
        if command["name"] == "skill:fixture"
    ]
    assert len(skills) == 1, (skills, result.stderr)
    return skills[0], result.stderr


def _skill_diagnostics(
    pi: Path, project: Path, profile: Path, env: dict[str, str]
) -> list[dict[str, Any]]:
    sdk = pi.resolve().parents[1] / "index.js"
    node = shutil.which("node")
    assert node is not None and sdk.is_file()
    result = subprocess.run(
        [node, "--input-type=module", "-", sdk.as_uri(), str(profile)],
        cwd=project,
        env=env,
        text=True,
        capture_output=True,
        timeout=20,
        check=True,
        input="""\
const { DefaultResourceLoader, SettingsManager } = await import(process.argv[2]);
const agentDir = process.argv[3];
const cwd = process.cwd();
const settingsManager = SettingsManager.create(cwd, agentDir);
settingsManager.setProjectTrusted(true);
const loader = new DefaultResourceLoader({ cwd, agentDir, settingsManager });
await loader.reload();
console.log(JSON.stringify(loader.getSkills().diagnostics));
""",
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("override", [False, True])
def test_native_global_skill_discovery_and_project_precedence(
    scope: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    override: bool,
) -> None:
    home, catalog, _ = scope
    if override:
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(home / "profile with spaces"))
    pi, profile, env = _native_pi(home, override=override)
    apply_pi_global(_enable(PACKAGES, catalog))
    write_json(
        profile / "models.json",
        {
            "providers": {
                "fixture": {
                    "baseUrl": "http://127.0.0.1:1/v1",
                    "apiKey": "fixture",
                    "api": "openai-completions",
                    "models": [{"id": "fixture"}],
                }
            },
        },
    )
    skill, errors = _rpc_skill(pi, Path.cwd(), env)
    assert skill["source"] == "skill"
    assert (
        Path(skill["sourceInfo"]["path"]).resolve()
        == (catalog / SKILL / "SKILL.md").resolve()
    )
    assert "collision" not in errors

    project = tmp_path / "trusted-project"
    project.mkdir()
    write_project(project, ["pi"], PACKAGES)
    plan = plan_pi_project(project, PACKAGES, catalog, ["pi"])
    assert plan is not None
    apply_pi_project(plan)
    write_json(profile / "trust.json", {str(project.resolve()): True})
    skill, errors = _rpc_skill(pi, project, env, trusted=True)
    assert (
        Path(skill["sourceInfo"]["path"]).resolve()
        == (catalog / SKILL / "SKILL.md").resolve()
    )
    assert "collision" not in errors
    assert _skill_diagnostics(pi, project, profile, env) == []

    project_catalog = tmp_path / "different catalog"
    project_bundle = make_skill(project_catalog / SKILL)
    metadata = project_bundle / "SKILL.md"
    metadata.write_text(
        metadata.read_text(encoding="utf-8").replace(
            "Fixture skill.", "Project fixture."
        ),
        encoding="utf-8",
    )
    plan = plan_pi_project(project, PACKAGES, project_catalog, ["pi"])
    assert plan is not None
    apply_pi_project(plan)
    skill, _ = _rpc_skill(pi, project, env, trusted=True)
    assert skill["description"] == "Project fixture."
    assert Path(skill["sourceInfo"]["path"]).resolve() == metadata.resolve()
    diagnostics = _skill_diagnostics(pi, project, profile, env)
    assert len(diagnostics) == 1
    assert diagnostics[0]["type"] == "collision"
    collision = diagnostics[0]["collision"]
    assert collision["name"] == "fixture"
    assert Path(collision["winnerPath"]).resolve() == metadata.resolve()
    assert (
        Path(collision["loserPath"]).resolve()
        == (catalog / SKILL / "SKILL.md").resolve()
    )


def test_global_stdio_resolves_relative_cwd_inside_catalog_domain(
    scope: tuple[Path, Path, Path],
) -> None:
    home, catalog, manifest = scope
    config = fragment(
        catalog, "mcp", {"fixture": {"command": "fixture-mcp", "cwd": "workspace"}}
    )
    cwd = config.parent / "workspace"
    cwd.mkdir()
    apply_pi_global(_enable(["@mcp"], catalog))
    native = home / ".pi" / "agent" / MCP
    old_mcp = native.read_bytes()
    before_manifest = manifest.read_bytes()
    assert json.loads(old_mcp)["mcpServers"]["fixture"]["cwd"] == str(cwd.resolve())

    fragment(catalog, "mcp", {"fixture": {"command": "fixture-mcp", "cwd": ".."}})
    with pytest.raises(
        SourceError, match="relative directory escapes the catalog domain"
    ):
        plan_pi_global(["@mcp"], catalog, ["pi"])
    assert native.read_bytes() == old_mcp
    assert manifest.read_bytes() == before_manifest


@pytest.mark.parametrize("override", [False, True])
def test_native_global_mcp_connection_and_project_precedence(
    scope: tuple[Path, Path, Path],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    override: bool,
) -> None:
    home, catalog, _ = scope
    if override:
        monkeypatch.setenv("PI_CODING_AGENT_DIR", str(home / "profile with spaces"))
    pi, profile, env = _native_pi(home, override=override)
    domain = catalog / "mcp"
    domain.mkdir(parents=True, exist_ok=True)
    stdio = domain / "stdio fixture.py"
    stdio.write_text(
        "from __future__ import annotations\n\n"
        + inspect.getsource(_mcp_result)
        + _STDIO_FIXTURE,
        encoding="utf-8",
    )
    server: dict[str, object] = {
        "command": sys.executable,
        "args": [stdio.name],
        "env": {"PI_MCP_FIXTURE_VALUE": "global"},
    }
    fragment(catalog, "mcp", {"fixture-name": server})
    profile.mkdir(parents=True)
    write_json(
        profile / MCP,
        {"mcpServers": {"foreign": {"command": "private", "enabled": False}}},
    )
    apply_pi_global(_enable(["@mcp"], catalog))
    native_config = (profile / MCP).read_bytes()
    assert json.loads(native_config)["mcpServers"]["fixture-name"]["cwd"] == str(
        domain.resolve()
    )

    def listed(
        cwd: Path,
        expected: tuple[int, str, str],
        *,
        conflict: bool = False,
    ) -> dict[str, Any]:
        status, listing = _list_mcp(pi, cwd, env)
        expected_status, expected_scope, expected_state = expected
        rows = {row["name"]: row for row in listing["servers"]}
        assert status == expected_status, listing
        assert set(rows) == {"fixture-name", "foreign"}
        installed = rows["fixture-name"]
        assert (installed["scope"], installed["state"]) == (
            expected_scope,
            expected_state,
        )
        if expected_state == "connected":
            assert installed["tools"] == ["fixture-echo"]
        assert rows["foreign"]["state"] == "disabled"
        if conflict:
            assert len(listing["errors"]) == 1
            assert (
                'server "fixture_name" conflicts with "fixture-name"'
                in listing["errors"][0]
            )
        else:
            assert listing["errors"] == []
        return installed

    listed(Path.cwd(), (0, "global", "connected"))
    project = tmp_path / "trusted-project"
    project.mkdir()
    (project / ".pi").mkdir()
    project_config = project / ".pi" / MCP
    write_json(
        project_config, {"mcpServers": {"fixture-name": {**server, "enabled": False}}}
    )
    listed(project, (0, "global", "connected"))
    write_json(profile / "trust.json", {str(project.resolve()): True})
    listed(project, (0, "project", "disabled"))

    write_json(project_config, {"mcpServers": {"fixture-name": {"enabled": False}}})
    listed(project, (0, "global", "disabled"))
    write_json(project_config, {"mcpServers": {"fixture-name": {"enabled": True}}})
    listed(project, (0, "global", "connected"))

    write_json(project_config, {"mcpServers": {"fixture_name": server}})
    listed(project, (1, "global", "connected"), conflict=True)
    assert (profile / MCP).read_bytes() == native_config
