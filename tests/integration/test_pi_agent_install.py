"""Transactional publication of callable Pi roles in disposable scopes."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from ai_dotfiles.cli import cli
from ai_dotfiles.core import pi_install

REGISTRY = Path("ai-dotfiles/agents.json")
EXTENSION = Path("extensions/ai-dotfiles-agents.js")
OWNERSHIP = Path(".ai-dotfiles-ownership.json")
ROLE = "---\nname: tester\ndescription: Check changes.\n---\nRun tests."
TEMPLATE = b"export default function() {}"


def invoke(*args: str, expected: int = 0) -> str:
    result = CliRunner().invoke(cli, list(args))
    assert result.exit_code == expected, (result.output, result.exception)
    return result.output


@pytest.fixture(params=["project", "user"])
def scope(
    tmp_project: Path,
    tmp_storage: Path,
    tmp_claude_home: Path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> tuple[Path, Path, Path, list[str]]:
    profile = tmp_claude_home / "profile"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    monkeypatch.setattr(pi_install, "_extension_template", lambda name: TEMPLATE)
    monkeypatch.chdir(tmp_project)
    source = tmp_storage / "catalog/agents/tester.md"
    source.parent.mkdir(parents=True)
    source.write_text(ROLE)
    if request.param == "project":
        root, manifest, flags = (
            tmp_project / ".pi",
            tmp_project / "ai-dotfiles.json",
            [],
        )
    else:
        root, manifest, flags = profile, tmp_storage / "global.json", ["-g"]
    manifest.write_text('{"targets":["pi"],"packages":[]}')
    return root, manifest, source, flags


def test_agent_lifecycle(scope: tuple[Path, Path, Path, list[str]]) -> None:
    root, manifest, source, flags = scope
    invoke("add", *flags, "agent:tester")
    registry = root / REGISTRY
    extension = root / EXTENSION
    ownership = root / OWNERSHIP
    data = json.loads(registry.read_bytes())
    assert data["scope"] == ("user" if flags else "project")
    assert data["version"] == 1
    assert data["roles"]["tester"]["prompt"] == "Run tests."
    assert extension.read_bytes() == TEMPLATE
    if not flags:
        patterns = (root.parent / ".gitignore").read_text().splitlines()
        assert {f"/.pi/{REGISTRY}", f"/.pi/{EXTENSION}"} <= set(patterns)
    stamps = [path.stat() for path in (registry, extension, ownership)]
    invoke("install", *flags)
    invoke("reconcile", *flags, "--check", "--strict")
    assert stamps == [path.stat() for path in (registry, extension, ownership)]
    source.write_text(ROLE + " Again.")
    extension.unlink()
    assert str(REGISTRY) in invoke("status", *flags, expected=1)
    assert str(EXTENSION) in invoke("reconcile", *flags, "--check", expected=1)
    invoke("reconcile", *flags)
    assert extension.read_bytes() == TEMPLATE
    assert "Again." in registry.read_text()
    invoke("remove", *flags, "agent:tester")
    assert not any(path.exists() for path in (registry, extension, ownership))
    invoke("add", *flags, "agent:tester")
    manifest.write_text('{"targets":["claude"],"packages":[]}')
    invoke("reconcile", *flags)
    assert not any(path.exists() for path in (registry, extension, ownership))


@pytest.mark.parametrize("path", [REGISTRY, EXTENSION])
def test_foreign_agent_resource(
    scope: tuple[Path, Path, Path, list[str]], path: Path
) -> None:
    root, manifest, _, flags = scope
    before = manifest.read_bytes()
    target = root / path
    target.parent.mkdir(parents=True)
    target.write_bytes(b"private")
    assert "foreign" in invoke("add", *flags, "agent:tester", expected=1)
    assert target.read_bytes() == b"private"
    assert manifest.read_bytes() == before
    assert not (root / OWNERSHIP).exists()


@pytest.mark.parametrize("peer", ["claude", "codex", "dsh"])
def test_peer_agent_alias(
    scope: tuple[Path, Path, Path, list[str]],
    peer: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, manifest, source, flags = scope
    home = source.parents[3] / f".{peer}" if flags else root.parent / f".{peer}"
    if flags and peer != "claude":
        monkeypatch.setenv(f"{peer.upper()}_HOME", str(home))
    agents = home / "agents"
    agents.mkdir(parents=True)
    root.mkdir()
    (root / EXTENSION.parent).symlink_to(agents, target_is_directory=True)
    before = manifest.read_bytes()
    invoke("add", *flags, "agent:tester", expected=1)
    assert not list(agents.iterdir())
    assert manifest.read_bytes() == before


@pytest.mark.parametrize("when", ["replace", "ownership", "rollback", "source"])
def test_agent_transaction_preserves_intervening_changes(
    scope: tuple[Path, Path, Path, list[str]],
    when: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, manifest, source, flags = scope
    invoke("add", *flags, "agent:tester")
    registry = root / REGISTRY
    original = registry.read_bytes()
    ownership = (root / OWNERSHIP).read_bytes()
    before = manifest.read_bytes()
    source.write_text(ROLE + " Again.")
    move = pi_install._move_leaf

    def race(src: Path, dst: Path, **kwargs: int | None) -> None:
        if src == registry and when == "replace":
            registry.write_bytes(b"foreign")
        if src == root / OWNERSHIP:
            if when == "source":
                source.write_text(ROLE + " Changed.")
            elif when != "replace":
                registry.write_bytes(b"foreign")
                if when == "rollback":
                    raise OSError("injected failure")
        move(src, dst, **kwargs)

    monkeypatch.setattr(pi_install, "_move_leaf", race)
    invoke("install", *flags, expected=1)
    assert registry.read_bytes() == (original if when == "source" else b"foreign")
    assert (root / OWNERSHIP).read_bytes() == ownership
    assert manifest.read_bytes() == before
    assert (root / EXTENSION).read_bytes() == TEMPLATE


def test_scope_isolation_and_old_ownership(
    tmp_project: Path,
    tmp_storage: Path,
    tmp_claude_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_project)
    profile = tmp_claude_home / "profile"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    monkeypatch.setattr(pi_install, "_extension_template", lambda name: TEMPLATE)
    catalog = tmp_storage / "catalog"
    for name in ("local", "shared"):
        agent = catalog / "agents" / f"{name}.md"
        agent.parent.mkdir(parents=True, exist_ok=True)
        agent.write_text(ROLE.replace("tester", name))
    project = tmp_project / ".pi"
    project.mkdir()
    (project / OWNERSHIP).write_text('{"version":1,"skills":{}}')
    (tmp_project / "ai-dotfiles.json").write_text(
        '{"targets":["pi"],"packages":["agent:local"]}'
    )
    (tmp_storage / "global.json").write_text(
        '{"targets":["pi"],"packages":["agent:shared"]}'
    )
    invoke("install")
    invoke("install", "-g")
    assert set(json.loads((project / REGISTRY).read_bytes())["roles"]) == {"local"}
    shared = (profile / REGISTRY).read_bytes()
    assert set(json.loads(shared)["roles"]) == {"shared"}
    invoke("remove", "agent:local")
    assert (profile / REGISTRY).read_bytes() == shared
    assert (profile / EXTENSION).read_bytes() == TEMPLATE
    assert not (project / EXTENSION).exists()


def test_agent_owner_schema_refusal(scope: tuple[Path, Path, Path, list[str]]) -> None:
    root, _, _, flags = scope
    invoke("add", *flags, "agent:tester")
    ownership = root / OWNERSHIP
    record = json.loads(ownership.read_bytes())
    record["version"] += 1
    ownership.write_text(json.dumps(record))
    original = (root / REGISTRY).read_bytes()
    assert "Invalid Pi ownership" in invoke(
        "remove", *flags, "agent:tester", expected=1
    )
    assert (root / REGISTRY).read_bytes() == original


RULE_DATA = Path("ai-dotfiles/rules.json")
RULE_EXTENSION = Path("extensions/ai-dotfiles-rules.js")


@pytest.mark.skipif(sys.platform == "win32", reason="backslash is a separator")
def test_invalid_domain_rule_id(scope: tuple[Path, Path, Path, list[str]]) -> None:
    root, manifest, source, flags = scope
    domain = source.parents[1] / "suite"
    rules = domain / "rules"
    rules.mkdir(parents=True)
    (domain / "domain.json").write_text('{"name":"suite"}')
    (rules / "good.md").write_text("Good policy")
    invoke("add", *flags, "@suite")
    files = [manifest, root / RULE_DATA, root / RULE_EXTENSION, root / OWNERSHIP]
    before = [file.read_bytes() for file in files]
    (rules / r"a\b.md").write_text("Invalid ID")
    for args in [("install",), ("reconcile", "--check")]:
        assert "Invalid Pi rule" in invoke(*args, *flags, expected=1)
        assert [file.read_bytes() for file in files] == before


def test_rule_lifecycle(scope: tuple[Path, Path, Path, list[str]]) -> None:
    root, _, source, flags = scope
    rule = source.parent.parent / "rules/policy.md"
    rule.parent.mkdir()
    content = (
        '---\npaths:\n  - "**/.env*"\n---\nKeep `tokens` and secrets safe. ${example}'
    )
    rule.write_text(content)
    invoke("add", *flags, "rule:policy")
    registry = root / RULE_DATA
    extension = root / RULE_EXTENSION
    data = json.loads(registry.read_bytes())
    assert data["scope"] == ("user" if flags else "project")
    assert data["version"] == 2
    assert data["rules"] == [
        {
            "scope": data["scope"],
            "source": rule.relative_to(source.parents[1]).as_posix(),
            "paths": ["**/.env*"],
            "always_on": False,
            "description": "",
            "body": content.split("---\n")[-1],
        }
    ]
    assert "secrets safe" not in extension.read_text()
    if not flags:
        patterns = (root.parent / ".gitignore").read_text().splitlines()
        assert {f"/.pi/{RULE_DATA}", f"/.pi/{RULE_EXTENSION}"} <= set(patterns)
    stamps = [path.stat() for path in (registry, extension)]
    invoke("install", *flags)
    assert stamps == [path.stat() for path in (registry, extension)]
    rule.write_text("New instructions.")
    extension.unlink()
    assert str(RULE_DATA) in invoke("reconcile", *flags, "--check", expected=1)
    invoke("reconcile", *flags)
    assert "New instructions." in registry.read_text()
    assert extension.exists()
    registry.write_text("manual edit")
    invoke("remove", *flags, "rule:policy", expected=1)
    assert registry.read_text() == "manual edit"
    assert extension.exists()


@pytest.mark.parametrize("problem", ["symlink", "empty", "utf8", "foreign"])
def test_rule_refusal_is_atomic(
    scope: tuple[Path, Path, Path, list[str]], problem: str
) -> None:
    root, manifest, source, flags = scope
    rule = source.parent.parent / "rules/policy.md"
    rule.parent.mkdir()
    original = manifest.read_bytes()
    if problem == "symlink":
        rule.symlink_to(source)
    elif problem == "foreign":
        rule.write_text("Rules")
        (root / RULE_EXTENSION.parent).mkdir(parents=True)
        (root / RULE_EXTENSION).write_text("// private")
    else:
        rule.write_bytes(b"\xff" if problem == "utf8" else b" ")
    invoke("add", *flags, "rule:policy", expected=1)
    assert manifest.read_bytes() == original
    assert not (root / RULE_DATA).exists()
    assert not (root / OWNERSHIP).exists()
    if problem == "foreign":
        assert (root / RULE_EXTENSION).read_text() == "// private"


@pytest.fixture
def installed_rule(
    scope: tuple[Path, Path, Path, list[str]]
) -> tuple[Path, Path, Path, list[str]]:
    root, manifest, source, flags = scope
    rule = source.parents[1] / "rules/policy.md"
    rule.parent.mkdir()
    rule.write_text("Original.")
    invoke("add", *flags, "rule:policy")
    return root, manifest, rule, flags


@pytest.mark.parametrize("old", ["missing", "v1"])
def test_rule_refresh_and_retirement(
    installed_rule: tuple[Path, Path, Path, list[str]], old: str
) -> None:
    root, manifest, _, flags = installed_rule
    registry = root / RULE_DATA
    ownership = root / OWNERSHIP
    original = registry.read_bytes()
    if old == "missing":
        registry.unlink()
    else:
        registry.write_text(
            json.dumps(
                {
                    "scope": json.loads(original)["scope"],
                    "version": 1,
                    "prompt": "Original.",
                }
            )
        )
        data = json.loads(ownership.read_bytes())
        digest = hashlib.sha256(registry.read_bytes()).hexdigest()
        data["rules"]["registry"].update(sha256=digest, fingerprint=digest)
        for record in data["rules"].values():
            record["generator"] = 1
        ownership.write_text(json.dumps(data))
    before = manifest.read_bytes()
    invoke("reconcile", *flags, "--check", expected=1)
    invoke("reconcile", *flags)
    assert registry.read_bytes() == original
    assert manifest.read_bytes() == before
    invoke("reconcile", *flags, "--check", "--strict")
    invoke("remove", *flags, "rule:policy")
    assert not any(
        path.exists() for path in (registry, root / RULE_EXTENSION, ownership)
    )


@pytest.mark.parametrize("when", ["move", "publish", "source"])
def test_rule_publication_race(
    installed_rule: tuple[Path, Path, Path, list[str]],
    when: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, manifest, rule, flags = installed_rule
    registry = root / RULE_DATA
    ownership = root / OWNERSHIP
    before = [
        path.read_bytes() for path in (ownership, manifest, root / RULE_EXTENSION)
    ]
    original = registry.read_bytes()
    rule.write_text("New body.")
    move = pi_install._move_leaf
    publish = pi_install._publish_new

    def race_move(src: Path, dst: Path, **kwargs: int | None) -> None:
        if src == registry and when == "move":
            registry.write_bytes(b"foreign")
        move(src, dst, **kwargs)

    def race_publish(source: Path, destination: Path, **kwargs: int | None) -> None:
        if destination == registry and when == "publish":
            registry.write_bytes(b"foreign")
        if destination == ownership and when == "source":
            rule.write_text("Changed again.")
        publish(source, destination, **kwargs)

    monkeypatch.setattr(pi_install, "_move_leaf", race_move)
    monkeypatch.setattr(pi_install, "_publish_new", race_publish)
    invoke("reconcile", *flags, expected=1)
    assert registry.read_bytes() == (original if when == "source" else b"foreign")
    assert before == [
        path.read_bytes() for path in (ownership, manifest, root / RULE_EXTENSION)
    ]


def test_rule_peer_alias(scope: tuple[Path, Path, Path, list[str]]) -> None:
    root, manifest, source, flags = scope
    home = source.parents[3] / ".claude" if flags else root.parent / ".claude"
    rules = source.parents[1] / "rules"
    rules.mkdir()
    (rules / "policy.md").write_text("Apply.")
    root.mkdir()
    home.mkdir(exist_ok=True)
    (home / RULE_DATA.parent).symlink_to(root, target_is_directory=True)
    before = manifest.read_bytes()
    assert "aliases" in invoke("add", *flags, "rule:policy", expected=1)
    assert manifest.read_bytes() == before
    assert not list(root.iterdir())
