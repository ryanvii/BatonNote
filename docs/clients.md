# Project integrations

Start with [setup](../README.md#start-a-real-project). Hooks are optional. Keep the installed `batonnote` executable on the client's PATH, including when launching a GUI. You can use [the prompt-only flow](../examples/session.md) without writing any client settings.

## Preview first

Run from the bound project root. Choose the relevant command. Omitting `--hooks` installs only the Skill when applied.

```sh
batonnote connect codex --hooks
batonnote connect claude --hooks
batonnote connect antigravity --hooks
```

Inspect the paths and generated JSON. To accept a plan repeat that command with `--apply`. The installer writes project files only. Review them before committing anything. Reload the client, review trust prompts and enable hooks if required by the host.

| Client | Skill directory | Optional SessionStart configuration |
| --- | --- | --- |
| Codex | `.agents/skills/batonnote/` including UI metadata | `.codex/hooks.json` |
| Claude Code | `.claude/skills/batonnote/` | `.claude/settings.local.json` |
| Antigravity | `.agents/skills/batonnote/` shared with Codex | `.agents/hooks.json` |

If existing files differ, the plan reports a conflict and the installer refuses the write. To keep existing settings, install only the Skill and manually merge the previewed hook entry into the host's configuration. Preserve other entries. Never install configurations from a project you do not trust.

## What runs

The optional startup command reads a SessionStart JSON event on stdin. It uses the event's working directory, checks the local handoff and returns one fixed reminder for a current note or a review warning for an old note. For an unlinked project or empty vault it prints nothing. Multi-root Antigravity events are skipped. The command ignores transcript paths. It never forwards actual note text into the privileged hook response.

Use the Skill when you want to continue or prepare a draft. An agent still needs permission to execute the CLI and read the vault under its sandbox. If a client cannot reach a path, use the terminal to inspect the note yourself. Do not disable the sandbox to run this demo.

The integration tests replay synthetic events against the installed CLI and inspect generated configuration. Live GUI discovery, trust prompts and the assistant's choice to invoke a Skill can vary by version. No real account is needed for the tests.

## Remove or update

Use the path table above or repeat the preview. For a hook file you merged, remove only the BatonNote handler. For a new dedicated file, compare it with the preview and remove it only if it has no other settings. Remove only the Skill files installed by BatonNote. Keep the shared Skill if you still use Codex or Antigravity. Restart the client. The vault stays intact.

To upgrade, inspect the new preview against the existing files. Manually reconcile changed integrations. The CLI does not replace custom edits. Uninstalling the Python package does not remove project configuration or local data.

## Host references

- Codex [Skills](https://developers.openai.com/codex/skills/) and [Hooks](https://developers.openai.com/codex/hooks/)
- Claude Code [Skills](https://code.claude.com/docs/en/skills) and [Hooks](https://code.claude.com/docs/en/hooks)
- Antigravity [Customization discovery](https://antigravity.google/docs/customization-discovery/) and [native hooks](https://antigravity.google/docs/hooks/)
