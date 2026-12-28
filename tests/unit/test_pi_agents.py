"""Pi role selection, dependency closure and registry serialization."""

import hashlib
import json
from pathlib import Path

import pytest

from ai_dotfiles.core.elements import parse_elements
from ai_dotfiles.core.errors import SourceError
from ai_dotfiles.core.pi_agents import render_registry, resolve_roles


def _agent(root: Path, name: str, fields: str = "", prompt: str = "Work.") -> Path:
    path = root / "agents" / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nname: {name}\ndescription: Help\n{fields}\n---\n{prompt}\n",
        encoding="utf-8",
    )
    return path


def test_scope_registry(tmp_path: Path) -> None:
    domain = tmp_path / "workflow"
    skill = domain / "skills" / "orchestrate"
    skill.mkdir(parents=True)
    text = "---\ndescription: Coordinate\n---\nRead ./references/plan.md"
    (skill / "SKILL.md").write_text(text, encoding="utf-8")
    fields = "model: opus\nskills:\n  - orchestrate"
    name = "team-lead"
    for root in (tmp_path, domain):
        _agent(root, name, fields)
        _agent(root, "git-workflow-assistant", "model: sonnet\ncolor: blue")
    explicit = parse_elements(["agent:team-lead", "agent:git-workflow-assistant"])
    skills = {"orchestrate": skill}
    roles = resolve_roles(explicit, tmp_path, skills)
    assert roles == resolve_roles(parse_elements(["@workflow"]), tmp_path, skills)
    assert list(roles) == ["git-workflow-assistant", name]
    assert roles[name].skills[0].root == str(skill)
    assert roles[name].skills[0].text == text
    assert (
        roles[name].sha256
        == hashlib.sha256((domain / "agents/team-lead.md").read_bytes()).hexdigest()
    )
    for scope in ("project", "user"):
        registry = json.loads(render_registry(scope, roles))
        assert registry["version"] == 1
        assert registry["scope"] == scope
        assert registry["roles"][name]["skills"][0]["text"] == text
        for role in registry["roles"].values():
            assert "model" not in role
            assert role["tools"] is None


def test_selected_skills_and_tool_order(tmp_path: Path) -> None:
    _agent(tmp_path, "worker", "tools: Read, Bash, ai_dotfiles_rule\nskills: [z, a]")
    roots = {}
    for name in ("a", "z"):
        root = tmp_path / "skills" / name
        root.mkdir(parents=True)
        (root / "SKILL.md").write_text(name, encoding="utf-8")
        roots[name] = root
    selection = parse_elements(["agent:worker", "agent:worker", "rule:other"])
    role = resolve_roles(selection, tmp_path, roots)["worker"]
    assert role.tools == ("read", "bash", "ai_dotfiles_rule")
    assert [skill.text for skill in role.skills] == ["z", "a"]


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ("skills: [orchestrate]", "orchestrate"),
        ("skills: [../escape]", "escape"),
        ("tools: [Read, WebFetch]", "unsupported tools"),
        ("tools: [Bash(git:*)]", "unsupported tools"),
        ("disallowedTools: Bash", "unsupported agent field"),
        ("tools: [Read]\ntools: [Bash]", "duplicate"),
        ("model: provider/model", "unsupported model"),
        ("tools: !!python/object:danger {}", "string"),
        ("name: other", "duplicate"),
        ("skills: [", "Invalid Pi agent"),
    ],
)
def test_invalid_definition(tmp_path: Path, fields: str, message: str) -> None:
    _agent(tmp_path, "team-lead", fields)
    with pytest.raises(SourceError, match=message):
        resolve_roles(parse_elements(["agent:team-lead"]), tmp_path, {})


def test_empty_and_ambiguous_roles(tmp_path: Path) -> None:
    selection = parse_elements(["@one", "@two"])
    _agent(tmp_path / "one", "worker")
    _agent(tmp_path / "two", "worker", prompt=" ")
    with pytest.raises(SourceError, match="prompt"):
        resolve_roles(selection, tmp_path, {})
    _agent(tmp_path / "two", "worker")
    with pytest.raises(SourceError, match="collision"):
        resolve_roles(selection, tmp_path, {})


def test_symlink_sources(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog"
    path = _agent(catalog, "worker", "skills: [guide]")
    bundle = catalog / "skills" / "guide"
    bundle.mkdir(parents=True)
    (bundle / "SKILL.md").symlink_to(tmp_path / "foreign")
    selected = parse_elements(["agent:worker"])
    with pytest.raises(SourceError, match="regular source"):
        resolve_roles(selected, catalog, {"guide": bundle})
    path.unlink()
    path.symlink_to(tmp_path / "foreign")
    with pytest.raises(SourceError, match="regular source"):
        resolve_roles(selected, catalog, {})
