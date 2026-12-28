"""Acceptance gate for named Pi roles in a disposable two-scope installation."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest

from tests.integration.test_pi_agent_install import EXTENSION, REGISTRY, invoke
from tests.integration.test_pi_agent_runtime import provider, run_pi  # noqa: F401


@pytest.fixture
def installed(
    tmp_project: Path,
    tmp_storage: Path,
    tmp_claude_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Path, Path, Path]:
    monkeypatch.chdir(tmp_project)
    profile = tmp_claude_home / "isolated profile"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    catalog = tmp_storage / "catalog"
    for scope, root, manifest, flags, packages in [
        (
            "user",
            catalog,
            tmp_storage / "global.json",
            ["-g"],
            [
                "skill:orchestrate",
                "agent:team-lead",
                "agent:git-workflow-assistant",
                "rule:policy",
            ],
        ),
        (
            "project",
            catalog / "suite",
            tmp_project / "ai-dotfiles.json",
            [],
            ["@suite"],
        ),
    ]:
        skill = root / "skills/orchestrate"
        (skill / "references").mkdir(parents=True)
        (skill / "references/runner.md").write_text("Worker instructions")
        (skill / "SKILL.md").write_text(
            "---\nname: orchestrate\ndescription: Coordinate.\n---\n"
            f"PRELOAD_{scope} Read ./references/runner.md"
        )
        (root / "rules").mkdir()
        (root / "rules/policy.md").write_text(f"Apply RULE_{scope} once.")
        agents = root / "agents"
        agents.mkdir()
        (agents / "team-lead.md").write_text(
            "---\nname: team-lead\ndescription: Lead\nskills: [orchestrate]\n"
            f"model: opus\ntools: [read, ai_dotfiles_agent]\n---\nLEAD_{scope}"
        )
        (agents / "git-workflow-assistant.md").write_text(
            "---\nname: git-workflow-assistant\ndescription: Check changes\n"
            f"model: sonnet\ntools: [read, bash]\n---\nGIT_{scope}"
        )
        if scope == "project":
            (root / "domain.json").write_text('{"name":"suite"}')
        manifest.write_text(json.dumps({"targets": ["pi"], "packages": packages}))
        invoke("install", *flags)
        invoke("install", *flags)
        invoke("reconcile", *flags, "--check", "--strict")
    (profile / "trust.json").write_text(json.dumps({str(tmp_project.resolve()): True}))
    (tmp_project / "AGENTS.md").write_text("PROJECT_SENTINEL")
    (profile / "APPEND_SYSTEM.md").write_text("PROFILE_SENTINEL")
    return tmp_project, profile, catalog


@pytest.mark.parametrize(
    "scope,worker",
    [
        ("user", "git-workflow-assistant"),
        ("project", "git-workflow-assistant"),
        ("project", "team-lead"),
        ("user", "missing-skill"),
        ("user", None),
    ],
)
def test_named_roles(
    scope: str,
    worker: str | None,
    installed: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],  # noqa: F811
) -> None:
    project, profile, catalog = installed
    binary = shutil.which(os.environ.get("PI_BIN", "pi"))
    assert binary, "Set PI_BIN to Pi 1.6.1"
    version = subprocess.check_output(
        [binary, "--version"],
        text=True,
        timeout=15,
        env={
            "HOME": str(profile.parent),
            "PATH": os.environ["PATH"],
            "PI_CODING_AGENT_DIR": str(profile),
            "PI_OFFLINE": "1",
        },
    )
    assert version.strip() == "1.6.1"
    url, requests, params = provider
    params.update(name="team-lead", task="Coordinate review")
    skill = (catalog if scope == "user" else catalog / "suite") / "skills/orchestrate"
    if scope == "project":
        params["scope"] = scope
    if worker == "missing-skill":
        (skill / "SKILL.md").unlink()
    elif worker is None:
        params["name"] = "git-workflow-assistant"
    else:
        params["worker"] = worker
    output = run_pi(project, profile, url)
    assert requests, output[-1500:]
    assert all(r["model"] == "fixture" for r in requests)
    assert not list(profile.parent.glob("ai-dotfiles-agent-*"))
    parent = json.dumps(requests[0])
    for origin in ("user", "project"):
        marker = f"RULE_{origin}"
        assert parent.count(marker) == 1
        assert json.dumps(requests[-1]).count(marker) == 1
        for request in requests[1:-1]:
            assert json.dumps(request).count(marker) == int(origin == scope)
    for marker in ["PROJECT_SENTINEL", "PROFILE_SENTINEL", "PARENT_HISTORY"]:
        assert marker in parent
        assert all(marker not in json.dumps(r) for r in requests[1:-1])
    if worker == "missing-skill":
        assert len(requests) == 2 and "SKILL.md" in json.dumps(requests[1])
        return
    assert "child-result" in json.dumps(requests[-1]["messages"][-1])
    if worker is None:
        assert len(requests) == 3
        assert "GIT_user" in json.dumps(requests[1])
        return
    lead = json.dumps(requests[1])
    assert f"LEAD_{scope}" in lead
    assert f"PRELOAD_{scope} Read ./references/runner.md" in lead
    assert f"Resolve relative paths against {skill}" in lead
    if worker == "team-lead":
        assert len(requests) == 4
        assert "same-scope worker" in json.dumps(requests[2])
        return
    assert len(requests) == 5, requests[2]["messages"][-1]
    child = requests[2]
    assert [t["function"]["name"] for t in child["tools"]] == ["read"]
    assert f"GIT_{scope}" in json.dumps(child) and "worker brief" in json.dumps(child)
    for marker in ["PRELOAD_", "LEAD_", "Coordinate review"]:
        assert marker not in json.dumps(child)
    assert "child-result" in json.dumps(requests[3]["messages"][-1])


@pytest.mark.parametrize("scope", ["user", "project"])
@pytest.mark.parametrize("grant", ["explicit", "parent-denied", "lead-denied", "empty"])
def test_worker_selection(
    installed: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],  # noqa: F811
    scope: str,
    grant: str,
) -> None:
    project, profile, catalog = installed
    root = catalog if scope == "user" else catalog / "suite"
    for filename, body in [
        ("manual", "---\ndescription: LOOKUP\n---\nPRIVATE_MANUAL"),
        ("secret", "---\npaths: ['**/.env*']\n---\nPRIVATE_PATH"),
    ]:
        (root / f"rules/{filename}.md").write_text(body)
    lead = root / "agents/team-lead.md"
    worker = root / "agents/git-workflow-assistant.md"
    if grant != "lead-denied":
        lead.write_text(lead.read_text().replace("[read,", "[read, ai_dotfiles_rule,"))
    tools = "[]" if grant == "empty" else "[read, ai_dotfiles_rule]"
    worker.write_text(worker.read_text().replace("[read, bash]", tools))
    if scope == "user":
        invoke("add", "-g", "rule:manual", "rule:secret")
    else:
        invoke("reconcile")
    (project / ".env").write_text("fixture")
    url, requests, params = provider
    rule_id = (
        "user:rules/manual.md" if scope == "user" else "project:suite/rules/manual.md"
    )
    lookup = ["ai_dotfiles_rule", {"id": rule_id}]
    delegate = [
        "ai_dotfiles_agent",
        {"name": "team-lead", "task": "lead", "scope": scope},
    ]
    work = [
        "ai_dotfiles_agent",
        {"name": "git-workflow-assistant", "task": "work", "scope": scope},
    ]
    script = [[delegate], [work]]
    if grant == "explicit":
        script.append([lookup, ["read", {"path": ".env"}]])
    params["script"] = json.dumps(script)
    flags = ["--tools", "read,ai_dotfiles_agent,ai_dotfiles_rule"]
    if grant == "parent-denied":
        flags = ["--tools", "read,ai_dotfiles_agent"]
    output = run_pi(project, profile, url, *flags, defaults=True)
    assert len(requests) == (6 if grant == "explicit" else 5), output[-1200:]
    for i, request in enumerate(requests):
        names = [tool["function"]["name"] for tool in request.get("tools", [])]
        prompt = request["messages"][0]["content"]
        assert ("LOOKUP" in prompt) == ("ai_dotfiles_rule" in names)
        assert (
            prompt.count("PRIVATE_MANUAL")
            == prompt.count("PRIVATE_PATH")
            == int(i == 3 and grant == "explicit")
        )
        if i == 2:
            assert f"GIT_{scope}" in prompt and "LEAD_" not in prompt
            assert (
                set(names)
                == {
                    "explicit": {"read", "ai_dotfiles_rule"},
                    "parent-denied": {"read"},
                    "lead-denied": {"read"},
                    "empty": set(),
                }[grant]
            )
    assert not list(profile.parent.glob("ai-dotfiles-agent-*"))


def test_untrusted_project_rules_stay_out_of_context(
    installed: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],  # noqa: F811
) -> None:
    project, profile, _ = installed
    (profile / "trust.json").unlink()
    url, requests, params = provider
    params["name"] = "git-workflow-assistant"
    run_pi(project, profile, url, "--no-approve")
    assert "RULE_user" in json.dumps(requests[0])
    assert "RULE_project" not in json.dumps(requests)


def test_retire_agents(installed: tuple[Path, Path, Path]) -> None:
    project, profile, _ = installed
    local = project / ".pi"
    for root in (local, profile):
        (root / "extensions/private.js").write_text("// private")
    for root, flags, packages in [
        (local, [], ["@suite"]),
        (
            profile,
            ["-g"],
            [
                "agent:team-lead",
                "agent:git-workflow-assistant",
                "skill:orchestrate",
                "rule:policy",
            ],
        ),
    ]:
        invoke("remove", *flags, *packages)
        for _ in range(2):
            invoke("reconcile", *flags)
            assert not (root / REGISTRY).exists()
            assert not (root / EXTENSION).exists()
            assert not (root / "ai-dotfiles/rules.json").exists()
            assert not (root / "extensions/ai-dotfiles-rules.js").exists()
            assert (root / "extensions/private.js").read_text() == "// private"
        if root == local:
            assert (profile / REGISTRY).is_file() and (profile / EXTENSION).is_file()


def test_rule_scopes_and_reset(
    installed: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],  # noqa: F811
) -> None:
    project, profile, catalog = installed
    for origin, root, flags in [
        ("user", catalog, ["-g"]),
        ("project", catalog / "suite", []),
    ]:
        (root / "rules/policy.md").write_text(
            f"---\ndescription: INDEX_{origin}\n---\nBODY_{origin}"
        )
        invoke("reconcile", *flags)
    url, requests, params = provider
    params["script"] = json.dumps(
        [
            [["ai_dotfiles_rule", {"id": "project:../rules/policy.md"}]],
            [["ai_dotfiles_rule", {"id": "user:rules/policy.md"}]],
        ]
    )
    output = run_pi(
        project,
        profile,
        url,
        "--tools",
        "read,ai_dotfiles_rule",
        defaults=True,
        next_turn=True,
    )
    assert len(requests) == 4, output[-1200:]
    prompts = [r["messages"][0]["content"] for r in requests]
    for prompt in prompts:
        assert prompt.count("INDEX_user") == prompt.count("INDEX_project") == 1
        assert "BODY_project" not in prompt
        assert "PROJECT_SENTINEL" in prompt and "PROFILE_SENTINEL" in prompt
    assert [prompt.count("BODY_user") for prompt in prompts] == [0, 0, 1, 0]
    assert "Unknown or unavailable rule ID" in json.dumps(requests[1])
    assert "SECOND_TURN" in json.dumps(requests[-1])


@pytest.mark.parametrize("scope", ["user", "project"])
def test_rule_registry_refusal(installed: tuple[Path, Path, Path], scope: str) -> None:
    project, profile, _ = installed
    root = profile if scope == "user" else project / ".pi"
    data = root / "ai-dotfiles/rules.json"
    owner = root / ".ai-dotfiles-ownership.json"
    ownership = json.loads(owner.read_text())
    registry = json.dumps({"version": 1, "scope": scope, "prompt": "OBSOLETE"}).encode()
    data.write_bytes(registry)
    node = shutil.which("node")
    if not node:
        pytest.skip("requires Node")
    for diagnostic in [
        "check ownership",
        "ai-dotfiles reconcile" + (" -g" if scope == "user" else ""),
    ]:
        result = subprocess.run(
            [
                node,
                "--input-type=module",
                "-e",
                "import run from './extensions/ai-dotfiles-rules.js'; run({});",
            ],
            cwd=root,
            env={"HOME": str(profile.parent)},
            timeout=5,
            capture_output=True,
            text=True,
        )
        assert result.returncode and diagnostic in result.stderr, result.stderr
        ownership["rules"]["registry"]["sha256"] = hashlib.sha256(registry).hexdigest()
        owner.write_text(json.dumps(ownership))


@pytest.mark.parametrize("mode", ["both", "untrusted", "disabled"])
def test_rules_report(
    installed: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],  # noqa: F811
    mode: str,
) -> None:
    project, profile, catalog = installed
    binary = os.environ.get("PI_BIN")
    if not binary:
        pytest.skip("Set PI_BIN to Pi 1.6.1")
    url, requests, params = provider
    params["script"] = json.dumps([[["read", {"path": ".env"}]]])
    (project / ".env").write_text("fixture")
    (catalog / "rules/policy.md").write_text("---\npaths: ['**/.env*']\n---\nСекрет")
    invoke("reconcile", "-g")
    (catalog / "suite/rules/policy.md").write_text(
        "---\ndescription: Подсказка\n---\nPRIVATE"
    )
    (catalog / "suite/rules/extra.md").write_text("---\npaths: ['.env']\n---\nLocal")
    invoke("reconcile")
    if mode == "untrusted":
        (profile / "trust.json").unlink()
    model = {
        "baseUrl": url,
        "apiKey": "fixture",
        "api": "openai-completions",
        "models": [{"id": "fixture"}],
    }
    (profile / "models.json").write_text(json.dumps({"providers": {"local": model}}))
    args = [
        binary,
        "--offline",
        "--no-session",
        "--no-mcp",
        "--mode",
        "rpc",
        "--model",
        "local/fixture",
        "--no-approve" if mode == "untrusted" else "--approve",
    ]
    if mode == "disabled":
        args.append("--no-extensions")
    with subprocess.Popen(
        args,
        cwd=project,
        text=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        env={
            "HOME": str(profile.parent),
            "PATH": os.environ["PATH"],
            "PI_CODING_AGENT_DIR": str(profile),
            "PI_OFFLINE": "1",
        },
    ) as process:
        deadline = threading.Timer(30, process.kill)
        deadline.start()

        def rpc(command: str, **fields: str) -> dict[str, Any]:
            assert process.stdin and process.stdout
            process.stdin.write(json.dumps({"type": command, **fields}) + "\n")
            process.stdin.flush()
            notification = None
            for line in process.stdout:
                event = json.loads(line)
                if event["type"] == "response":
                    assert event["success"], event
                    if event["command"] == command and fields.get("message") != "ping":
                        return notification or event
                if event.get("method") == "notify":
                    notification = event
                if event["type"] == "agent_end" and fields.get("message") == "ping":
                    return event
            pytest.fail("Pi exited during RPC")

        try:
            commands = rpc("get_commands")["data"]["commands"]
            assert sum(c["name"] == "rules" for c in commands) == int(
                mode != "disabled"
            )
            if mode == "disabled":
                return
            empty = "No model request yet."
            assert rpc("prompt", message="/rules").get("message") == empty
            rpc("prompt", message="ping")
            section = "\n\nRule user:rules/policy.md\nСекрет"
            local = (
                "\n\nRule project:suite/rules/extra.md\nLocal" if mode == "both" else ""
            )
            index = (
                "\n\nAvailable via ai_dotfiles_rule:\n"
                "project:suite/rules/policy.md — Подсказка"
                if mode == "both"
                else ""
            )
            assert len(requests) == 2
            prompt = requests[1]["messages"][0]["content"]
            assert prompt.count(section) == 1
            assert prompt.count("\n\nRule project:") == int(mode == "both")
            assert "PRIVATE" not in prompt
            expected = [f"user:rules/policy.md (paths) — {len(section.encode())} bytes"]
            if local:
                assert local in prompt and index in prompt
                expected.append(
                    "project:suite/rules/extra.md (paths) — "
                    f"{len(local.encode())} bytes"
                )
            size = len((section + local + index).encode())
            expected.append(f"Total including discovery: {size} UTF-8 bytes")
            report = rpc("prompt", message="/rules")["message"]
            assert sorted(report.splitlines()) == sorted(expected)
            rpc("prompt", message="ping")
            assert len(requests) == 3
            assert "Секрет" not in requests[2]["messages"][0]["content"]
            assert rpc("prompt", message="/rules").get("message") == (
                "No active rules.\n"
                f"Total including discovery: {len(index.encode())} UTF-8 bytes"
            )
            rpc("new_session")
            assert rpc("prompt", message="/rules").get("message") == empty
            assert len(requests) == 3
        finally:
            deadline.cancel()
            process.kill()
