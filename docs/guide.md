# CLI guide

## Install

Python 3.10+, macOS or Linux. The demo runs from the source directory with `python3 -m batonnote demo`. For permanent use follow the [source installation](../README.md#start-a-real-project). If you have the wheel, an offline install in an activated virtual environment is also supported.

```sh
python -m pip install --no-index --no-deps ./batonnote-0.1.0b1-py3-none-any.whl
batonnote --version
```

## Project selection

`batonnote setup` previews a workspace binding. `batonnote setup --apply` creates it. `@` looks up the binding for the current directory or an ancestor, stopping at a Git root. Each key includes the physical path, device and inode. A rename, replacement, different checkout, machine or mount can yield a new key. Run setup without applying to inspect the expected location. Keep the original vault path so you can access it directly.

The default parent is `~/.batonnote`. To test in isolation, set `BATONNOTE_HOME` to an absolute path outside the repository, with an existing parent. Set it consistently in each terminal. If a GUI doesn't inherit this variable it may not see your vault. Avoid sharing a vault with untrusted users or concurrent external editors.

A standalone vault uses an explicit new path and no workspace binding.

```sh
batonnote init "$HOME/kestrel-trial" --name Kestrel
batonnote resume "$HOME/kestrel-trial"
```

Use a physical path with no symlinks. The parent must exist. Existing destinations, nested vaults and destinations inside Git repositories are refused. You can pass the vault path wherever the examples use `@`. Only linked workspaces support automatic discovery and project integration.

## Progress

- `resume` reads the marker and current handoff. The three fields total at most 600 characters. The status is `empty`, `note` or `review`. Over seven days old or over five minutes in the future triggers review. Use `resume --include-review` only to inspect.
- `save --base BASE --done TEXT --check TEXT --next TEXT` previews an edit. Use one printable line per field. `--draft` stages a local proposal. `--apply` directly saves an explicitly reviewed edit. The two flags are exclusive. A source can be attached with `--ref REF`.
- `review @` lists draft IDs. `review @ ID` compares the proposed and current versions. `review @ ID --apply` checks the saved base and writes the note. Drafts remain on disk as local proposals. Once their base changes they are no longer applicable. Drafts over seven days old or over five minutes in the future can be inspected but cannot be applied. Recheck the facts and prepare a new draft.
- `history @` lists previous revisions. `history @ REV` reads the Markdown snapshot. For recovery, inspect the old note and make a new proposal against the current base. Do not silently roll back the workspace.

## Lessons

Keep recurring project conventions outside the current task. Capture the base returned by `lessons`. Replace BASE with that value.

```sh
batonnote lessons
batonnote remember --base BASE --key test-suite --text "Run the parser fixtures before changing extraction."
```

Review the proposal before repeating with `--apply`. Reuse the same key to replace a lesson. Keys allow 1–48 lowercase ASCII letters, digits, underscores or hyphens. Text is a single line of up to 360 characters. The lessons file is capped at 32 KiB. Updating lessons never changes the handoff revision. Freeform edits outside the expected format block automated updates.

## Archived evidence

Each import requires one explicitly selected local JSONL file. The preview gives counts and a snapshot ID. Inspect the file yourself first. Use the returned ID for SNAPSHOT to prevent a changed set of records from being imported after review.

```sh
batonnote import @ claude FILE.jsonl
batonnote import @ claude FILE.jsonl --expected SNAPSHOT --apply
batonnote find @ "private source" --role user --limit 3
batonnote show @ REF
```

| Adapter | Recognized events |
| --- | --- |
| codex | event_msg user_message, agent_message and item_completed UserMessage / AgentMessage |
| claude | user and assistant message text or supported text blocks |
| antigravity | USER_INPUT and PLANNER_RESPONSE with created_at |

Only supported dialogue events are extracted. Some exports may omit parts of a conversation or repeat similar messages. Timestamps need an explicit offset. The source and filtered snapshot must each fit within 32 MiB. Identical snapshots are idempotent. Repeated imports of overlapping exports may contain duplicates.

`find` does a literal, case-insensitive scan, returns the first matching excerpt per message and orders hits by UTC time. Equal timestamps have no meaningful order. Inspect the filtered message with `show` before relying on an excerpt. The line number points to the input JSONL line. A reference identifies a snapshot and record, not a permanent ID from the provider. It only resolves where that snapshot exists.

## Health and recovery

`doctor` checks local links, versions, timestamps, lock presence and archive hashes. It cannot determine factual accuracy or detect remote changes. Status 0 signals success, 1 indicates a warning or a preview conflict and 2 indicates invalid input or an operation that could not be completed. Startup hooks stay quiet on missing context.

Writers use an exclusive local lock. If a crash leaves `.batonnote/write.lock`, first verify no writer is active, inspect the current file and back up the vault before manually removing only the orphaned lock. BatonNote never force-clears locks.

For optional private Git use, initialize the vault separately after creation. Stage only `MEMORY.md`, `progress/current.md`, `projects/lessons.md`, `.gitignore` and `.batonnote/vault.json` after review. The CLI never pulls, commits, merges or pushes. Archive references may be unresolved on another device. A Git conflict must be resolved by a human before continuing.
