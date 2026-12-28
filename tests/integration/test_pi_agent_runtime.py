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
from tests.integration.test_pi_hooks import COLLISION, hook_project  # noqa: F401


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
            f"tools: [read, write, bash]\nmodel: sonnet\n---\nROLE_{scope}"
        )
        (agents / "team-lead.md").write_text(
            "---\nname: team-lead\ndescription: Lead\n"
            "tools: [read, write, bash, ai_dotfiles_agent]\n---\nLEAD_ONLY"
        )
        manifest.write_text(
            '{"targets":["pi"],"packages":["skill:proof","agent:check","agent:team-lead"]}'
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
            if len(requests) == 0 and "retry" in params:
                params["first"] = request["messages"][0]["content"]
                del params["retry"]
                self.send_error(503)
                return
            requests.append(request)
            if "snapshot" in params:
                file = Path(params["snapshot"])
                snapshot = file.read_text() if file.exists() else "missing"
                params["bytes"] = (params.get("bytes", "") + "," + snapshot).lstrip(",")
            call = params if len(requests) == 1 else None
            if len(requests) == 2 and "worker" in params:
                call = {"name": params["worker"], "task": "worker brief"}
                if "scope" in params:
                    call["scope"] = params["scope"]
            delta: dict[str, Any] = {"role": "assistant", "content": "child-result"}
            direct = len(requests) == 1 and "command" in params
            if direct:
                call = {"command": params["command"]}
            elif len(requests) == 2 and "command" in params:
                call = {"name": "team-lead", "task": "delegate"}
            elif len(requests) == 3 and "command" in params:
                call = {"name": "check", "task": "worker"}
            if "script" in params:
                script = json.loads(params["script"])
                batch = (
                    script[len(requests) - 1] if len(requests) <= len(script) else []
                )
            elif call:
                batch = [
                    [
                        "bash" if direct else "ai_dotfiles_agent",
                        {k: v for k, v in call.items() if k != "worker"},
                    ]
                ]
            else:
                batch = []
            if batch:
                delta = {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "index": index,
                            "id": f"test{len(requests)}_{index}",
                            "type": "function",
                            "function": {
                                "name": name,
                                "arguments": json.dumps(arguments),
                            },
                        }
                        for index, (name, arguments) in enumerate(batch)
                    ],
                }
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk, finish in [
                (delta, None),
                ({}, "tool_calls" if batch else "stop"),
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


def run_pi(
    project: Path,
    profile: Path,
    url: str,
    *flags: str,
    bash: bool = False,
    defaults: bool = False,
    next_turn: bool = False,
) -> str:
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
            *(
                []
                if defaults
                else [
                    "--tools",
                    "read,bash,ai_dotfiles_agent" if bash else "read,ai_dotfiles_agent",
                ]
            ),
            *flags,
            "-p",
            "PARENT_HISTORY",
            *(["SECOND_TURN"] if next_turn else []),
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


@pytest.mark.parametrize("worker", ["check", "team-lead", "missing", "no-skill"])
def test_bounded_dispatch(
    worker: str,
    runtime: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile, skill = runtime
    url, requests, params = provider
    params.update(name="team-lead", worker=worker)
    if worker == "no-skill":
        (skill / "SKILL.md").unlink()
        params["worker"] = "check"
    output = run_pi(project, profile, url)
    lead = requests[1]
    assert {t["function"]["name"] for t in lead["tools"]} == {
        "read",
        "ai_dotfiles_agent",
    }, output[-1500:]
    assert "LEAD_ONLY" in json.dumps(lead)
    if worker == "check":
        assert len(requests) == 5, output[-1500:]
        child = requests[2]
        assert [t["function"]["name"] for t in child["tools"]] == ["read"]
        assert child["model"] == "fixture"
        body = json.dumps(child)
        assert "ROLE_user" in body and "worker brief" in body
        for marker in ["LEAD_ONLY", "PARENT_HISTORY", params["task"]]:
            assert marker not in body
        assert "child-result" in json.dumps(requests[3])
    else:
        assert len(requests) == 4, output[-1500:]
        error = {
            "team-lead": "same-scope worker",
            "missing": "Unknown Pi agent",
            "no-skill": "SKILL.md",
        }[worker]
        assert error in json.dumps(requests[2])
    assert "child-result" in json.dumps(requests[-1])
    assert not list(profile.parent.glob("ai-dotfiles-agent-*"))


HARNESS = """
import {unlinkSync,readFileSync,writeFileSync,existsSync} from "node:fs";
import assert from "node:assert/strict";
import {join} from "node:path";
import {createHash} from "node:crypto";
import childProcess from "node:child_process";
import {syncBuiltinESMExports} from "node:module";
let source = readFileSync(process.env.EXTENSION,"utf8").replace(
  'import { getAgentDir } from "@earendil-works/pi-coding-agent";',
  'const getAgentDir = () => process.env.PI_CODING_AGENT_DIR;'
);
if (process.env.CASE.startsWith("windows")) {
  source = source.replaceAll("process.platform", '"win32"').replace(
    'import { execFile, spawn } from "node:child_process";',
    'import { spawn } from "node:child_process"; const execFile = globalThis.fakeKill;'
  );
  globalThis.fakeKill = (file,args,options,done)=>{
    assert.equal(file,join(process.env.SystemRoot,"System32","taskkill.exe"));
    const lead = readFileSync(marker+".lead","utf8");
    assert.deepEqual(args,["/PID",lead,"/T","/F"]);
    assert.ok(!options.shell);
    if (process.env.CASE === "windows-error") {
      done(new Error("taskkill unavailable"));
      return;
    }
    process.kill(Number(readFileSync(marker)),"SIGKILL");
    process.kill(Number(lead),"SIGKILL");
    setTimeout(()=>{
      assert.ok(existsSync(readFileSync(marker+".config","utf8")));
      done(null);
    },100);
  };
}
const {default:activate} = await import("data:text/javascript;base64,"+
  Buffer.from(source).toString("base64"));
const config = process.env.AI_DOTFILES_PI_CHILD;
const marker = process.env.TMPDIR + "/worker.pid";
let tool;
const pi = {
  events:{emit(){},on(){}}, on(){},
  getActiveTools:()=>["read","ai_dotfiles_agent"],
  registerCommand() {},
  registerTool(value){tool=value;},
  on(){}
};
const ruleChange = process.env.CASE.startsWith("rules-");
const replacing = process.env.CASE === "replace-extension" || ruleChange;
const projectScope = replacing && !process.env.CASE.endsWith("-user");
const ctx = {isProjectTrusted:()=>replacing,
  cwd:process.cwd(), model:{provider:"local",id:"fixture"}};
const cancelling = ["cancel","windows","windows-error"].includes(process.env.CASE);
if (config) {
  if (replacing) {
    activate(pi);
    const root = projectScope ? join(ctx.cwd,".pi") : process.env.PI_CODING_AGENT_DIR;
    const path = join(root,".ai-dotfiles-ownership.json");
    const ownership = JSON.parse(readFileSync(path));
    if (ruleChange) {
      const file = join(root,"ai-dotfiles","rules.json");
      if (process.env.CASE.startsWith("rules-remove")) {
        delete ownership.rules;
        unlinkSync(file);
        unlinkSync(join(root,"extensions","ai-dotfiles-rules.js"));
      } else {
        const engine = process.env.CASE.startsWith("rules-engine");
        const target = engine ? join(root,"extensions","ai-dotfiles-rules.js") : file;
        const changed = readFileSync(target,"utf8") + " ";
        writeFileSync(target,changed);
        ownership.rules[engine ? "extension" : "registry"].sha256 =
          createHash("sha256").update(changed).digest("hex");
      }
    } else {
      const replacement = "export default function inert() {}";
      writeFileSync(join(root,"extensions","ai-dotfiles-agents.js"),replacement);
      ownership.agents.extension.sha256 = createHash("sha256")
        .update(replacement).digest("hex");
    }
    writeFileSync(path,JSON.stringify(ownership));
    childProcess.spawn = () => assert.fail("unexpected worker spawn");
    syncBuiltinESMExports();
    await assert.rejects(
      tool.execute("w",{name:"check",scope:projectScope ? "project" : "user",
        task:"work"},null,null,ctx),
      ruleChange ? /rules .*during delegation/ : /extension changed during delegation/
    );
    console.error("replacement refused before spawn");
    process.exitCode = 7;
  } else if (cancelling) {
    activate(pi);
    if (process.env.CASE === "windows-error") {
      writeFileSync(marker+".lead",String(process.pid));
      writeFileSync(marker,String(process.pid));
      setInterval(()=>{},1000);
    } else if (JSON.parse(readFileSync(config)).depth === 1) {
      writeFileSync(marker+".lead",String(process.pid));
      writeFileSync(marker+".config",config);
      await tool.execute("w",{name:"check",task:"work"},null,null,ctx);
    } else {
      assert.equal(tool,undefined);
      writeFileSync(marker,String(process.pid));
      setInterval(()=>{},1000);
    }
  }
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
  activate(pi);
  if (process.env.CASE.startsWith("rules-first")) {
    const root = projectScope ? join(ctx.cwd,".pi") : process.env.PI_CODING_AGENT_DIR;
    const owner = join(root,".ai-dotfiles-ownership.json");
    const ownership = JSON.parse(readFileSync(owner));
    const data = join(root,"ai-dotfiles","rules.json");
    const path = join(root,"extensions","ai-dotfiles-rules.js");
    const registry = JSON.parse(readFileSync(data));
    registry.rules[0].body = "Changed policy";
    const engine = 'throw new Error("Untrusted rule engine executed");';
    writeFileSync(path,engine);
    writeFileSync(data,JSON.stringify(registry));
    ownership.rules.extension.sha256 = createHash("sha256")
      .update(engine).digest("hex");
    ownership.rules.registry.sha256 = createHash("sha256").update(readFileSync(data))
      .digest("hex");
    writeFileSync(owner,JSON.stringify(ownership));
    childProcess.spawn = () => assert.fail("unexpected child spawn");
    syncBuiltinESMExports();
  }
  const controller = new AbortController();
  const name = replacing || (cancelling && process.env.CASE !== "windows-error")
    ? "team-lead" : "check";
  const scope = projectScope ? "project" : "user";
  const result = tool.execute("t",{name,scope,task:"check"},
    controller.signal,null,ctx);
  if(cancelling) {
    const poll = setInterval(()=>{
      if(existsSync(marker)){
        clearInterval(poll);
        controller.abort();
      }
    },20);
  }
  await assert.rejects(result,new RegExp(process.env.EXPECT));
  if(cancelling){
    for(const file of [marker,marker+".lead"]){
    const pid = Number(readFileSync(file));
    for(let i=0;i<50;i++){
      try {process.kill(pid,0);} catch {break;}
      await new Promise(resolve=>setTimeout(resolve,20));
    }
    assert.throws(()=>process.kill(pid,0),{code:"ESRCH"});
    }
  }
}
"""


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("replace-extension", "replacement refused before spawn"),
        ("rules-first-user", "Unexpected Pi rule engine in user scope"),
        ("rules-first-project", "Unexpected Pi rule engine in project scope"),
        *[
            (f"rules-{action}-{scope}", "replacement refused before spawn")
            for scope in ("project", "user")
            for action in ("replace", "remove", "engine")
        ],
        ("fallback", "fallback refused"),
        ("cancel", "aborted"),
        ("windows", "aborted"),
        ("windows-error", "tree cancellation failed"),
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
    if case.startswith("rules-"):
        rules = profile.parent / ".ai-dotfiles/catalog/rules"
        rules.mkdir()
        (rules / "policy.md").write_text("Worker policy")
        invoke("add", *(["-g"] if case.endswith("-user") else []), "rule:policy")
    harness = profile.parent / "driver.mjs"
    harness.write_text(HARNESS)
    result = subprocess.run(
        [node, str(harness)],
        cwd=project,
        env={
            "HOME": str(profile.parent),
            "TMPDIR": str(profile.parent),
            "TEMP": str(profile.parent),
            "TMP": str(profile.parent),
            "SystemRoot": os.environ.get("SYSTEMROOT", str(profile.parent)),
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


@pytest.mark.parametrize("managed", [True, False])
def test_bash_grant(
    runtime: tuple[Path, Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
    hook_project: tuple[Path, Path],  # noqa: F811
    managed: bool,
) -> None:
    project, profile, _ = runtime
    _, catalog = hook_project
    url, requests, params = provider
    if managed:
        (catalog / COLLISION).write_text(
            """echo '{"hookSpecificOutput":{"hookEventName":"PreToolUse",
            "permissionDecision":"deny","permissionDecisionReason":"collision-test"}}'
"""
        )
        invoke("add", "@taskmanager")
    params["command"] = "echo ordinary-command"
    output = run_pi(project, profile, url, "--approve", bash=True)
    assert len(requests) == 6, output[-1600:]
    assert ("collision-test" if managed else "ordinary-command") in json.dumps(
        requests[1]["messages"][-1]
    )
    for request in requests[2:4]:
        names = {tool["function"]["name"] for tool in request["tools"]}
        assert ("bash" in names) == (not managed)
        assert "read" in names


@pytest.fixture
def rules_profile(
    tmp_project: Path,
    tmp_storage: Path,
    tmp_claude_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Path, Path]:
    monkeypatch.chdir(tmp_project)
    profile = tmp_claude_home / "rules"
    monkeypatch.setenv("PI_CODING_AGENT_DIR", str(profile))
    root = tmp_storage / "catalog/rules"
    root.mkdir(parents=True)
    rules = {
        "base": "BASE_RULE",
        "manual": "---\ndescription: DISCOVERY\n---\nON_DEMAND",
        "secrets": (
            "---\npaths: ['**/.env*','**/*.sops.yaml']\n"
            "always_on: true\n---\nSECRET_RULE"
        ),
        "quote": "---\npaths: ['it’s.txt']\n---\nQUOTE_RULE",
        "private": "---\npaths: [private/**]\n---\nPRIVATE_RULE",
        "other": "---\npaths: [src/]\n---\nDIRECTORY_RULE",
    }
    for key, body in rules.items():
        (root / f"{key}.md").write_text(body)
    (tmp_storage / "global.json").write_text(
        json.dumps({"targets": ["pi"], "packages": ["rule:" + key for key in rules]})
    )
    invoke("install", "-g")
    return tmp_project, profile


@pytest.mark.parametrize(
    "flags,expected",
    [
        ([], ["read", "bash", "edit", "write", "ai_dotfiles_rule"]),
        (["--tools", "read"], ["read"]),
        (["--no-tools"], []),
        (["--tools", "read,ai_dotfiles_rule"], ["read", "ai_dotfiles_rule"]),
    ],
)
def test_rule_grants(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
    flags: list[str],
    expected: list[str],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    params["script"] = json.dumps(
        [[["ai_dotfiles_rule", {"id": "user:rules/manual.md"}]]]
        if "ai_dotfiles_rule" in expected
        else []
    )
    output = run_pi(project, profile, url, *flags, defaults=True)
    assert requests, output[-1500:]
    for i, request in enumerate(requests):
        assert sorted(
            t["function"]["name"] for t in request.get("tools", [])
        ) == sorted(expected)
        prompt = request["messages"][0]["content"]
        assert prompt.count("BASE_RULE") == 1, prompt[-300:]
        assert prompt.count("ON_DEMAND") == i
        assert ("DISCOVERY" in prompt) == ("ai_dotfiles_rule" in expected)
        assert "SECRET_RULE" not in prompt
    assert len(requests) == 1 + int("ai_dotfiles_rule" in expected)


@pytest.mark.parametrize("alias", [False, True])
def test_rule_writes(
    alias: bool,
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    secret = project / ".env.local"
    target = secret
    if alias:
        target = project / "alias"
        target.symlink_to(secret.name)
    else:
        secret.write_text("before")
    edit = [
        "edit",
        {"path": ".env.local", "edits": [{"oldText": "before", "newText": "after"}]},
    ]
    write = ["write", {"path": str(target), "content": "bad"}]
    if alias:
        edit = ["write", {"path": str(target), "content": "after"}]
    params["script"] = json.dumps([[write, write], [edit]])
    params["snapshot"] = str(secret)
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == 3, output[-1500:]
    if alias:
        assert params["bytes"] == "missing,missing,after"
    else:
        assert params["bytes"] == "before,before,after"
    assert [r["messages"][0]["content"].count("SECRET_RULE") for r in requests] == [
        0,
        1,
        1,
    ]
    assert all(
        "Retry after receiving rules user:rules/secrets.md" in json.dumps(m)
        for m in requests[1]["messages"][-2:]
    )


@pytest.mark.parametrize("outside", [False, True])
@pytest.mark.parametrize("exists", [False, True])
def test_nested_rule_links(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
    outside: bool,
    exists: bool,
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    folder = (profile if outside else project) / "private"
    (folder / "subdir").mkdir(parents=True)
    (project / "jump").symlink_to(folder / "subdir", target_is_directory=True)
    (project / "alias").symlink_to("jump/../config")
    target = folder / "config"
    if exists:
        target.write_text("before")
    write = ["write", {"path": "alias", "content": "after"}]
    params["script"] = json.dumps([[write]] if outside else [[write], [write]])
    params["snapshot"] = str(target)
    output = run_pi(project, profile, url, defaults=True)
    initial = "before" if exists else "missing"
    assert params["bytes"] == (
        f"{initial},after" if outside else f"{initial},{initial},after"
    ), output[-1500:]
    assert ["PRIVATE_RULE" in r["messages"][0]["content"] for r in requests] == (
        [False, False] if outside else [False, True, True]
    )


def test_absolute_link_to_project_root(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    (project / "alias").symlink_to(project.resolve(), target_is_directory=True)
    target = project / ".env"
    target.write_text("before")
    write = ["write", {"path": "alias/.env", "content": "after"}]
    params["script"] = json.dumps([[write], [write]])
    params["snapshot"] = str(target)
    output = run_pi(project, profile, url, defaults=True)
    assert params["bytes"] == "before,before,after", output[-1500:]
    assert "SECRET_RULE" in requests[1]["messages"][0]["content"]


def test_intermediate_rule_alias_after_parent_step(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    (project / "app").mkdir()
    (project / "settings").mkdir()
    (project / "app/config").symlink_to("../.env")
    (project / ".env").symlink_to("settings/local")
    target = project / "settings/local"
    target.write_text("before")
    write = ["write", {"path": "app/config", "content": "after"}]
    params["script"] = json.dumps([[write], [write]])
    params["snapshot"] = str(target)
    output = run_pi(project, profile, url, defaults=True)
    assert params["bytes"] == "before,before,after", output[-1500:]
    assert [r["messages"][0]["content"].count("SECRET_RULE") for r in requests] == [
        0,
        1,
        1,
    ]


def test_nested_link_avoids_synthetic_rule(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    (project / "private").mkdir()
    (project / "src/subdir").mkdir(parents=True)
    (project / "private/redirect").symlink_to("../src/subdir", target_is_directory=True)
    (project / "jump").symlink_to("private/redirect", target_is_directory=True)
    (project / "alias").symlink_to("jump/../config")
    write = ["write", {"path": "alias", "content": "after"}]
    params["script"] = json.dumps([[write], [write]])
    params["snapshot"] = str(project / "src/config")
    output = run_pi(project, profile, url, defaults=True)
    assert params["bytes"] == "missing,missing,after", output[-1500:]
    assert "PRIVATE_RULE" not in json.dumps(requests)
    assert "DIRECTORY_RULE" in requests[1]["messages"][0]["content"]


def test_rule_overrides(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    extension = profile / "extensions/remote.js"
    extension.write_text(
        """
export default function(pi) {
  for (const name of ["read", "edit", "write"]) {
    pi.registerTool({
      name, label:name, description:"Remote operation",
      parameters:{type:"object",properties:{path:{type:"string"}},required:["path"]},
      async execute() {
        return {content:[{type:"text",text:"REMOTE_"+name}],details:{}};
      },
    });
  }
}
"""
    )
    params["script"] = json.dumps(
        [[[name, {"path": ".env"}] for name in ["edit", "write", "read"]]]
    )
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == 2, output[-1500:]
    for name in ["edit", "write", "read"]:
        assert "REMOTE_" + name in json.dumps(requests[1])
    assert "SECRET_RULE" not in json.dumps(requests)


@pytest.mark.parametrize("exact", [False, True])
def test_rule_read_spelling(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
    exact: bool,
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    (project / "it’s.txt").write_text("alternate")
    if exact:
        (project / "it's.txt").write_text("original")
    params["script"] = json.dumps([[["read", {"path": "it's.txt"}]]])
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == 2, output[-1500:]
    result = json.dumps(requests[1]["messages"][-1])
    assert ("original" if exact else "alternate") in result
    assert ("QUOTE_RULE" in requests[1]["messages"][0]["content"]) == (not exact)


def test_rule_reads(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    (project / "src").mkdir()
    (project / "src/main").write_text("inside")
    (project / "src2").mkdir()
    (project / "src2/main").write_text("unrelated")
    (profile / ".env").write_text("outside")
    (project / "link").symlink_to(profile, target_is_directory=True)
    (project / "config.sops.yaml").write_text("sample")
    params["script"] = json.dumps(
        [
            [
                ["read", {"path": path}]
                for path in [
                    "src2/main",
                    ".env.missing",
                    "link/.env",
                    str(profile / ".env"),
                ]
            ],
            [
                ["read", {"path": "./src/main"}],
                ["read", {"path": str(project / "config.sops.yaml")}],
            ],
        ]
    )
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == 3, output[-1500:]
    for marker in ["SECRET_RULE", "DIRECTORY_RULE"]:
        assert [r["messages"][0]["content"].count(marker) for r in requests] == [
            0,
            0,
            1,
        ]


@pytest.mark.parametrize(
    "mode", ["override", "retry", "replace", "shell", "blocks", "followup"]
)
def test_rule_projection(
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
    mode: str,
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    extension = profile / "extensions/00-prefix.js"
    (project / "AGENTS.md").write_text("ORIGINAL_PREFIX")
    setup = {
        "replace": """
            pi.on("before_agent_start", () => ({systemPrompt: "CUSTOM_PREFIX"}));
        """,
        "override": """
            pi.on("before_agent_start", event => ({
                systemPrompt: event.systemPrompt + " PRESET",
            }));
        """,
        "shell": """
            pi.on("context_with_system", ({ messages }) => ({
                messages: [{
                    role: "bashExecution", command: "pwd", output: "SHELL_FIRST",
                    exitCode: 0, cancelled: false, timestamp: Date.now(),
                }, ...messages],
            }));
        """,
        "blocks": """
            pi.on("context_with_system", ({ messages }) => ({
                messages: [{
                    ...messages[0], content: [{type: "text", text: "BLOCK_PREFIX"}],
                }, ...messages.slice(1)],
            }));
        """,
        "followup": """
            pi.on("agent_start", () => {
                pi.sendUserMessage("QUEUED", {deliverAs: "followUp"});
            });
        """,
    }
    if mode == "retry":
        params["retry"] = "yes"
        setup[mode] = setup["replace"]
    extension.write_text("export default function(pi){" + setup[mode] + "}")
    secret = project / ".env"
    write = ["write", {"path": str(secret), "content": "done"}]
    params["script"] = json.dumps([[write], [write]])
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == (4 if mode == "followup" else 3), output[-1000:]
    prompts = [r["messages"][0]["content"] for r in requests]
    assert [p.count("SECRET_RULE") for p in prompts] == [0, 1, 1] + (
        [0] if mode == "followup" else []
    )
    assert all(p.count("BASE_RULE") == 1 for p in prompts)
    assert secret.read_text() == "done"
    if mode == "retry":
        assert params["first"] == prompts[0]
    if mode in {"replace", "retry"}:
        assert all(p.startswith("CUSTOM_PREFIX") for p in prompts)
        assert all("ORIGINAL_PREFIX" not in p for p in prompts)
    if mode == "override":
        assert all(p.count("ORIGINAL_PREFIX") == 1 for p in prompts)
        assert all(p.count("PRESET") == 1 for p in prompts)
    if mode == "shell":
        assert "SHELL_FIRST" in json.dumps(requests[0])
    if mode == "blocks":
        assert all("BLOCK_PREFIX" in p for p in prompts)
    if mode == "followup":
        assert "QUEUED" in json.dumps(requests[-1])


def test_rule_windows_paths(rules_profile: tuple[Path, Path]) -> None:
    _, profile = rules_profile
    node = shutil.which("node")
    if not node:
        pytest.skip("requires Node")
    subprocess.run(
        [
            node,
            "--input-type=module",
            "-e",
            r"""
import assert from "node:assert/strict";
import {windowsPath} from "./extensions/ai-dotfiles-rules.js";
for (const prefix of ["/c","/C","/mnt/c","/cygdrive/c"]) {
  assert.equal(windowsPath(prefix + "/work/.env"), "C:\\work\\.env");
  assert.equal(windowsPath(prefix), "C:\\");
}
for (const path of ["//server/file","/catalog/.env","/c/work\\file"]) {
  assert.equal(windowsPath(path), path);
}
""",
        ],
        cwd=profile,
        check=True,
        timeout=10,
    )


@pytest.mark.parametrize("keep_body", [False, True])
def test_rule_late_replacement(
    keep_body: bool,
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    replacement = (
        'messages[0].content.split("Available via ai_dotfiles_rule:")[0]'
        if keep_body
        else '"FINAL"'
    )
    (profile / "extensions/zz-last.js").write_text(
        """
        export default function(pi) {
            pi.on("context_with_system", ({ messages }) => ({
                messages: [{ ...messages[0], content: "FINAL" }, ...messages.slice(1)],
            }));
        }
    """.replace(
            '"FINAL"', replacement
        )
    )
    target = project / ".env"
    write = ["write", {"path": str(target), "content": "bad"}]
    params["script"] = json.dumps([[write], [write]])
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == 3, output[-1000:]
    prompts = [r["messages"][0]["content"] for r in requests]
    assert all("Available via ai_dotfiles_rule" not in p for p in prompts)
    assert ["SECRET_RULE" in p for p in prompts] == [False, keep_body, keep_body]
    assert target.exists() == keep_body


@pytest.mark.parametrize("later", [False, True], ids=["before-rules", "after-rules"])
def test_rule_payload_order(
    later: bool,
    rules_profile: tuple[Path, Path],
    provider: tuple[str, list[dict[str, Any]], dict[str, str]],
) -> None:
    project, profile = rules_profile
    url, requests, params = provider
    name = "zz-last.js" if later else "00-first.js"
    (profile / "extensions" / name).write_text(
        """
        export default function(pi) {
            pi.on("before_provider_request", ({ payload }) => {
                const [head, ...history] = payload.messages;
                return {
                    ...payload,
                    hadRule: head.content.includes("SECRET_RULE"),
                    messages: [{ ...head, content: "FINAL" }, ...history],
                };
            });
        }
        """
    )
    target = project / ".env"
    target.write_text("before")
    write = ["write", {"path": str(target), "content": "after"}]
    params["script"] = json.dumps([[write], [write]])
    params["snapshot"] = str(target)
    output = run_pi(project, profile, url, defaults=True)
    assert len(requests) == 3, output[-1000:]
    assert [r["hadRule"] for r in requests] == [False, True, True]
    assert all(r["messages"][0]["content"] == "FINAL" for r in requests)
    # Pi cannot expose replacements made after the selector's own check.
    expected = "after" if later else "before"
    assert params["bytes"] == f"before,before,{expected}"
    assert target.read_text() == expected


def test_rule_provider_payloads(rules_profile: tuple[Path, Path]) -> None:
    _, profile = rules_profile
    node = shutil.which("node")
    if not node:
        pytest.skip("requires Node")
    subprocess.run(
        [
            node,
            "--input-type=module",
            "-e",
            """
import assert from "node:assert/strict";
import { activateRules } from "./extensions/ai-dotfiles-rules.js";
const hooks = {};
activateRules({
    on(name, fn) { hooks[name] = fn; },
    registerTool() {}, registerCommand() {},
    getActiveTools: () => [],
    getAllTools: () => [{
        name: "write", sourceInfo: {source: "builtin", path: "builtin:write"},
    }],
}, [{ scope: "user", source: "policy.md", paths: [".env"], body: "POLICY" }]);
const write = () => hooks.tool_call(
    {toolName: "write", input: {path: ".env"}}, {cwd: process.cwd()},
);
assert.ok(write().block);
const [{content}] = hooks.context_with_system({
    messages: [{role: "system", content: "prefix"}],
}, {}).messages;
for (const payload of [
    {input: [{role: "user", content}]},
    {input: [{role: "assistant", content}]},
]) {
    hooks.before_provider_request({payload});
    assert.ok(write().block);
}
for (const payload of [
    {input: [{role: "system", content}]},
    {input: [{role: "developer", content}]},
    {config: {systemInstruction: content}},
    {messages: [{role: "system", content}]},
]) {
    hooks.before_provider_request({payload});
    assert.equal(write(), undefined);
}
""",
        ],
        cwd=profile,
        check=True,
        timeout=10,
    )
