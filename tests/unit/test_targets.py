"""Unit tests for ai_dotfiles.core.targets."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_dotfiles.core.elements import ElementType
from ai_dotfiles.core.manifest import get_targets, write_manifest
from ai_dotfiles.core.targets import (
    RENDER_POLICY,
    RenderMode,
    Target,
    render_policy_for,
)


def test_target_values() -> None:
    assert Target.CLAUDE.value == "claude"
    assert Target.CODEX.value == "codex"
    assert Target.DSH.value == "dsh"
    assert Target.PI.value == "pi"


def test_render_policy_covers_every_target_and_element_type() -> None:
    for target in Target:
        assert target in RENDER_POLICY
        for element_type in ElementType:
            assert element_type in RENDER_POLICY[target]


def test_claude_policy_is_all_symlink() -> None:
    for element_type in ElementType:
        assert render_policy_for(Target.CLAUDE, element_type).mode is RenderMode.SYMLINK


@pytest.mark.parametrize(
    ("element_type", "expected_mode", "expected_subdir"),
    [
        (ElementType.SKILL, RenderMode.RENDER, "skills"),
        (ElementType.AGENT, RenderMode.RENDER, "agents"),
        (ElementType.RULE, RenderMode.DISPATCH, None),
        (ElementType.DOMAIN, RenderMode.SYMLINK, None),
    ],
)
def test_codex_policy(
    element_type: ElementType,
    expected_mode: RenderMode,
    expected_subdir: str | None,
) -> None:
    policy = render_policy_for(Target.CODEX, element_type)
    assert policy.mode is expected_mode
    assert policy.subdir == expected_subdir


@pytest.mark.parametrize(
    ("element_type", "expected_mode", "expected_subdir"),
    [
        (ElementType.SKILL, RenderMode.SYMLINK, "skills"),
        (ElementType.AGENT, RenderMode.RENDER, "ai-dotfiles"),
        (ElementType.RULE, RenderMode.DISPATCH, None),
        (ElementType.DOMAIN, RenderMode.DISPATCH, None),
    ],
)
def test_dsh_policy(
    element_type: ElementType,
    expected_mode: RenderMode,
    expected_subdir: str | None,
) -> None:
    policy = render_policy_for(Target.DSH, element_type)
    assert policy.mode is expected_mode
    assert policy.subdir == expected_subdir


@pytest.mark.parametrize(
    ("element_type", "expected_mode", "expected_subdir"),
    [
        (ElementType.SKILL, RenderMode.SYMLINK, "skills"),
        (ElementType.AGENT, RenderMode.RENDER, "ai-dotfiles"),
        (ElementType.RULE, RenderMode.RENDER, "ai-dotfiles"),
        (ElementType.DOMAIN, RenderMode.DISPATCH, None),
    ],
)
def test_pi_policy(
    element_type: ElementType,
    expected_mode: RenderMode,
    expected_subdir: str | None,
) -> None:
    policy = render_policy_for(Target.PI, element_type)
    assert policy.mode is expected_mode
    assert policy.subdir == expected_subdir


@pytest.mark.parametrize("filename", ["ai-dotfiles.json", "global.json"])
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({}, ["claude"]),
        ({"targets": ["dsh"]}, ["dsh"]),
        (
            {"targets": ["codex", "future-target", "pi"]},
            ["codex", "future-target", "pi"],
        ),
        ({"targets": ["claude", "codex", "dsh"]}, ["claude", "codex", "dsh"]),
        ({"targets": []}, []),
        ({"targets": ["future-target", "dsh"]}, ["future-target", "dsh"]),
    ],
)
def test_manifest_targets_preserve_scope_and_default_contract(
    tmp_path: Path,
    filename: str,
    data: dict[str, list[str]],
    expected: list[str],
) -> None:
    path = tmp_path / filename
    write_manifest(path, data)
    assert get_targets(path) == expected


def test_skip_policy_has_no_subdir() -> None:
    # A SKIP element type has no destination — subdir must be None.
    for target in Target:
        for element_type in ElementType:
            policy = render_policy_for(target, element_type)
            if policy.mode is RenderMode.SKIP:
                assert policy.subdir is None


def test_codex_rule_policy_is_dispatch_not_skip() -> None:
    # Phase 2: rules are no longer a blanket skip for Codex — the
    # command layer dispatches per RuleClass.
    policy = render_policy_for(Target.CODEX, ElementType.RULE)
    assert policy.mode is RenderMode.DISPATCH
    assert policy.mode is not RenderMode.SKIP


def test_policy_objects_are_frozen() -> None:
    policy = render_policy_for(Target.CODEX, ElementType.SKILL)
    with pytest.raises(AttributeError):
        policy.mode = RenderMode.SYMLINK  # type: ignore[misc]
