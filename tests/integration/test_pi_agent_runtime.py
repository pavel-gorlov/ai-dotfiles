"""Exercise the packaged dispatcher against Pi and a local streaming provider."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from tests.integration.test_pi_agent_install import invoke


@pytest.fixture
def runtime(
    tmp_project: Path,
    tmp_storage: Path,
    tmp_claude_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Path, Path, Path]:
    monkeypatch.chdir(tmp_project)
    profile = tmp_claude_home / "test profile"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    catalog = tmp_storage / "catalog"
    skill = catalog / "skills/proof"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: proof\ndescription: Check.\n---\nPRELOAD ./data.txt"
    )
    agents = catalog / "agents"
    agents.mkdir()
    for scope, manifest, flags in [
        ("user", tmp_storage / "global.json", ["-g"]),
        ("project", tmp_project / "ai-dotfiles.json", []),
    ]:
        (agents / "check.md").write_text(
            "---\nname: check\ndescription: Test\nskills: [proof]\n"
            f"tools: [read, write]\nmodel: sonnet\n---\nROLE_{scope}"
        )
        manifest.write_text(
            '{"targets":["pi"],"packages":["skill:proof","agent:check"]}'
        )
        invoke("install", *flags)
    return tmp_project, profile, skill


@pytest.fixture
def provider() -> Iterator[tuple[str, list[dict[str, Any]], dict[str, str]]]:
    requests: list[dict[str, Any]] = []
    params = {"name": "check", "task": "--help $(false)"}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(request)
            first = len(requests) == 1
            delta: dict[str, Any] = {"role": "assistant", "content": "child-result"}
            if first:
                delta = {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": "test",
                            "type": "function",
                            "function": {
                                "name": "ai_dotfiles_agent",
                                "arguments": json.dumps(params),
                            },
                        }
                    ],
                }
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk, finish in [
                (delta, None),
                ({}, "tool_calls" if first else "stop"),
            ]:
                event = {
                    "id": "test",
                    "object": "chat.completion.chunk",
                    "model": "fixture",
                    "choices": [{"index": 0, "delta": chunk, "finish_reason": finish}],
                }
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1", requests, params
        finally:
            server.shutdown()
            thread.join()


def run_pi(project: Path, profile: Path, url: str, *flags: str) -> str:
    configured = os.environ.get("PI_BIN")
    if not configured:
        pytest.skip("Set PI_BIN to Pi 1.6.1")
    pi = shutil.which(configured)
    node = shutil.which("node")
    assert pi and node
    env = {
        "PATH": os.pathsep.join((str(Path(node).resolve().parent), "/usr/bin", "/bin")),
        "HOME": str(profile.parent),
        "TMPDIR": str(profile.parent),
        "PI_CODING_AGENT_DIR": str(profile),
        "PI_OFFLINE": "1",
        "PI_TELEMETRY": "0",
    }
    models = {
        "baseUrl": url,
        "apiKey": "fixture",
        "api": "openai-completions",
        "models": [{"id": "fixture"}],
    }
    (profile / "models.json").write_text(json.dumps({"providers": {"local": models}}))
    result = subprocess.run(
        [
            pi,
            "--offline",
            "--no-session",
            "--no-mcp",
            "--mode",
            "json",
            "--model",
            "local/fixture",
            "--tools",
            "read,ai_dotfiles_agent",
            *flags,
            "-p",
            "PARENT_HISTORY",
        ],
        env=env,
        cwd=project,
        capture_output=True,
        timeout=30,
        text=True,
    )
    assert result.returncode == 0, (result.stderr, result.stdout[-1500:])
    return result.stdout


@pytest.mark.parametrize("scope", ["user", "project"])
def test_native_dispatch(
    scope: str,
    runtime: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile, skill = runtime
    (profile / "trust.json").write_text(json.dumps({str(project.resolve()): True}))
    (project / "AGENTS.md").write_text("PROJECT_SENTINEL")
    (profile / "APPEND_SYSTEM.md").write_text("PROFILE_SENTINEL")
    url, requests, params = provider
    if scope == "project":
        params["scope"] = "project"
    output = run_pi(project, profile, url)
    assert len(requests) == 3, output[-2000:]
    parent, child, followup = requests
    assert [t["function"]["name"] for t in parent["tools"]].count(
        "ai_dotfiles_agent"
    ) == 1
    assert [t["function"]["name"] for t in child["tools"]] == ["read"]
    assert child["model"] == "fixture"
    body = json.dumps(child)
    assert f"ROLE_{scope}" in body and "PRELOAD" in body and str(skill) in body
    assert "--help $(false)" in body
    for marker in ["PROJECT_SENTINEL", "PROFILE_SENTINEL", "PARENT_HISTORY"]:
        assert marker in json.dumps(parent)
        assert marker not in body
    assert "child-result" in json.dumps(followup)
    assert not list(profile.parent.glob("ai-dotfiles-agent-*"))


@pytest.mark.parametrize(
    "case", ["missing", "unknown", "untrusted", "tampered", "disabled"]
)
def test_refuse_before_spawn(
    case: str,
    runtime: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile, skill = runtime
    url, requests, params = provider
    flags = ["--no-approve"]
    if case == "missing":
        (skill / "SKILL.md").unlink()
    elif case == "unknown":
        params["name"] = "absent"
    elif case == "untrusted":
        params["scope"] = "project"
    elif case == "tampered":
        (profile / "ai-dotfiles/agents.json").write_text("{}")
    else:
        flags = ["--no-extensions"]
    output = run_pi(project, profile, url, *flags)
    assert "ai-dotfiles-agent-" not in "".join(p.name for p in profile.parent.iterdir())
    assert all("ROLE_user" not in json.dumps(r) for r in requests)
    if case == "disabled":
        assert "ai_dotfiles_agent" not in json.dumps(requests[0].get("tools"))
    else:
        assert len(requests) == 2, output[-1500:]
        assert '"isError":true' in output


HARNESS = """
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
const source = readFileSync(process.env.EXTENSION,"utf8").replace(
  'import { getAgentDir } from "@earendil-works/pi-coding-agent";',
  'const getAgentDir = () => process.env.PI_CODING_AGENT_DIR;'
);
const {default:activate} = await import("data:text/javascript;base64,"+
  Buffer.from(source).toString("base64"));
if (process.env.AI_DOTFILES_PI_CHILD) {
  if (process.env.CASE === "cancel") setInterval(()=>{},1000);
  else if (process.env.CASE === "fallback") {
    activate({on(event,handler){
      if(event==="before_agent_start") {
        handler({}, {model:{provider:"local",id:"wrong"}});
      }
    }});
  } else {
    console.error("synthetic child failure");
    process.exitCode = 7;
  }
} else {
  let tool;
  const pi = {
    events:{emit(){},on(){}},
    getActiveTools:()=>["read"],
    registerTool(value){tool=value;}
  };
  activate(pi);
  const controller = new AbortController();
  const ctx = {cwd:process.cwd(), model:{provider:"local",id:"fixture"}};
  const result = tool.execute("t",{name:"check",task:"check"},
    controller.signal,null,ctx);
  if(process.env.CASE==="cancel") setTimeout(()=>controller.abort(),300);
  await assert.rejects(result,new RegExp(process.env.EXPECT));
}
"""


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("fallback", "fallback refused"),
        ("cancel", "aborted"),
        ("failure", "synthetic child failure"),
    ],
)
def test_child_cleanup(
    runtime: tuple[Path, Path, Path], case: str, expected: str
) -> None:
    project, profile, _ = runtime
    node = shutil.which("node")
    if not node:
        pytest.skip("requires Node")
    harness = profile.parent / "driver.mjs"
    harness.write_text(HARNESS)
    result = subprocess.run(
        [node, str(harness)],
        cwd=project,
        env={
            "HOME": str(profile.parent),
            "TMPDIR": str(profile.parent),
            "PI_CODING_AGENT_DIR": str(profile),
            "EXTENSION": str(profile / "extensions/ai-dotfiles-agents.js"),
            "CASE": case,
            "EXPECT": expected,
        },
        capture_output=True,
        timeout=10,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-1200:]
    assert not list(profile.parent.glob("ai-dotfiles-agent-*"))
