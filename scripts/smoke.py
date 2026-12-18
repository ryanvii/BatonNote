"""Install a wheel into a disposable environment and test the CLI away from checkout."""

import json
import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path


def check(wheel, root):
    env_path = root / "env"
    fake_home = root / "home"
    fake_home.mkdir()
    project = root / "fictional workspace"
    project.mkdir()
    env = dict(
        os.environ,
        HOME=str(fake_home),
        BATONNOTE_HOME=str(fake_home / ".batonnote"),
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    env.pop("PYTHONPATH", None)
    venv.create(env_path, with_pip=True)
    exe = env_path / "bin"
    env["PATH"] = str(exe) + os.pathsep + env["PATH"]
    subprocess.run(
        [
            str(exe / "python"),
            "-m",
            "pip",
            "--isolated",
            "install",
            "--no-index",
            "--no-cache-dir",
            "--no-deps",
            str(wheel),
        ],
        cwd=root,
        env=env,
        check=True,
    )

    def call(*args, code=0, payload=None):
        p = subprocess.run(
            [str(exe / "batonnote"), *args],
            input=payload,
            text=True,
            env=env,
            cwd=project,
            capture_output=True,
            check=False,
            timeout=12,
        )
        if p.returncode != code:
            raise RuntimeError(f"{args[0]} exit {p.returncode}: {p.stderr}")
        return json.loads(p.stdout) if p.stdout else None

    assert call("demo", "--json")["older_writer"] == "conflict"
    assert call("setup")["status"] == "preview"
    assert not (fake_home / ".batonnote").exists()
    call("setup", "--apply")
    assert not list(project.iterdir())
    base = call("resume")["base"]
    source = root / "fake.jsonl"
    source.write_text(
        json.dumps(
            {
                "type": "user",
                "timestamp": "2026-12-14T01:00:00Z",
                "message": {"content": "only a sample"},
            }
        ),
        encoding="utf-8",
    )
    report = call("import", "@", "claude", str(source))
    call("import", "@", "claude", str(source), "--expected", report["snapshot"], "--apply")
    ref = call("find", "@", "sample")["hits"][0]["ref"]
    assert call("show", "@", ref)["role"] == "user"
    draft = call(
        "save",
        "--base",
        base,
        "--done",
        "ready",
        "--check",
        "pending",
        "--next",
        "inspect",
        "--ref",
        ref,
        "--draft",
    )
    assert call("resume")["status"] == "empty"
    assert call("review", "@", draft["id"])["status"] == "review"
    call("review", "@", draft["id"], "--apply")
    assert call("review", "@", draft["id"], code=1)["status"] == "conflict"
    assert call("resume")["evidence"]["ref"] == ref
    for client in ("codex", "claude", "antigravity"):
        plan = call("connect", client, "--hooks", "--apply")
        assert plan["status"] == "connected"
        ag = client == "antigravity"
        event = {"hookEventName" if ag else "hook_event_name": "SessionStart", "cwd": str(project)}
        response = call("hook", client, payload=json.dumps(event))
        assert ("injectSteps" if ag else "hookSpecificOutput") in response
        assert "inspect" not in json.dumps(response)
    assert call("doctor")["status"] == "ok"
    print(
        "PASS: isolated installed CLI, three project integrations, handoff, citations and conflict"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        check(Path(sys.argv[1]).resolve(strict=True), Path(td).resolve())
