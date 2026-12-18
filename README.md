# BatonNote

[![Test BatonNote](https://github.com/ryanvii/BatonNote/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ryanvii/BatonNote/actions/workflows/ci.yml) · Python 3.10+ · macOS / Linux · [Beta](CHANGELOG.md) · [MIT](LICENSE)

**Pick up in Codex where you left off in Claude Code.** BatonNote gives Claude Code, Codex and Antigravity a shared Markdown handoff on your machine. Three lines tell the next session what's **done**, what to **check** and what comes **next**.

Review a draft before handing it over. An older session can't overwrite a newer update with a stale revision. Unsure whether you asked for a change or an assistant suggested it? Search the conversations you chose to import by speaker.

[简体中文](README.zh-CN.md) · [Client setup](docs/clients.md) · [CLI guide](docs/guide.md) · [Data boundaries](SECURITY.md)

![A reviewed handoff reaches the next session while a competing draft stays pending](docs/handoff.svg)

## Try it in 30 seconds

With Git and Python 3.10+ installed, run the demo directly from source.

```sh
git clone https://github.com/ryanvii/BatonNote.git
cd BatonNote
python3 -m batonnote demo
```

The demo uses fictional Codex, Claude Code and Antigravity messages in a disposable directory. An assistant proposes publishing the source. The user allows a store listing and keeps the source private. The next session gets a package inspection task. A writer working from an earlier revision gets a conflict.

No account, API key, background service or runtime dependency. The demo never reads your agent profiles. Use `demo --json` to inspect the underlying records.

## Start a real project

This beta targets macOS and Linux. From the BatonNote checkout, install into a dedicated virtual environment. Build dependencies may need network access. You can also [install a local wheel](docs/guide.md#install).

```sh
python3 -m venv "$HOME/.venvs/batonnote"
. "$HOME/.venvs/batonnote/bin/activate"
python -m pip install .
```

In your **application** directory, preview the binding, then create it.

```sh
batonnote setup
batonnote setup --apply
batonnote resume
```

Your notes live outside the application under `~/.batonnote/vaults/`. The workspace directory selects the vault. The first response says `empty` and carries a `base` revision. Keep that revision while working.

### A handoff you can review

Paste the returned base in place of `BASE`. Adapt the example to what you actually checked.

```sh
batonnote save --base BASE --done "Install test passed" \
  --check "Does the package contain private source?" \
  --next "Inspect the manifest before publishing" --draft
```

A draft stays out of the next session until you apply it. Substitute the returned draft ID for `ID`.

```sh
batonnote review @ ID
batonnote review @ ID --apply
batonnote resume
```

If the base changed, compare both versions. A stale writer cannot overwrite a later BatonNote update using its old base. Notes more than seven days old are withheld by default for review.

### Use your usual coding agent

With the CLI on the client's PATH, choose one project integration. Substitute `claude` or `antigravity` for `codex` as needed.

```sh
batonnote connect codex
batonnote connect codex --apply
```

Reload the client and try these prompts.

> Use BatonNote to pick up yesterday's work. Check the handoff against the code before making changes.

> Draft a BatonNote handoff. Separate verified results from open questions and show me the draft before applying it.

You can also use [these prompts](examples/session.md) without installing a Skill. Optional `--hooks` adds a fixed availability reminder. No note contents are embedded in that reminder.

## What gets carried forward?

| Need | Command | Boundary |
| --- | --- | --- |
| Current handoff | `resume` | Three fields, 600 characters total, no transcript loading |
| Durable knowledge | `lessons` and `remember` | Separate revision and stable keys per project |
| Historical words | `import`, `find`, `show` | Only explicitly selected JSONL exports, preserved speaker labels and timestamps |
| Previous versions | `history @` | Read-only local snapshots |
| Consistency checks | `doctor` | Local files, index, references, locks and hashes |

[Full examples and recovery](docs/guide.md) · [Host compatibility and removal](docs/clients.md) · [Contributing](CONTRIBUTING.md)

## When to double-check

A fresh note can still be wrong. A user may quote another person. A stored passage proves only what the selected export contained. Review the surrounding conversation and current workspace before acting. Historical permission does not authorize a new operation.

The CLI stores **plaintext** locally. Filtering catches some common secrets and can miss others. It does not automatically capture sessions, push Git commits or call an LLM. Your chosen agent may send text it reads to its own provider. See [security and privacy](SECURITY.md).

## Background

BatonNote grew out of a Markdown workflow for maintaining several projects across coding tools. The short index and separate project notes draw on the [Agent Memory Repo](https://github.com/AgentMemoryRepo/agentmemoryrepo) convention. BatonNote has its own versioned format and requires a new vault. Existing memory directories are left alone.
