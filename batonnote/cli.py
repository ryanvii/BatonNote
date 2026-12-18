"""Local, reviewable handoffs. No implicit changes to client configuration."""

import argparse
import json
import sys
from pathlib import Path

from . import archive, notes, workspace, __version__
from .vault import Vault, init
from .demo import demo, render


def parse(argv):
    parser = argparse.ArgumentParser(
        prog="batonnote",
        allow_abbrev=False,
        description="Take over a project in another coding agent. Run 'batonnote demo' to try it offline.",
    )
    parser.add_argument("--version", action="version", version=f"BatonNote {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name, help_text):
        return sub.add_parser(name, help=help_text, description=help_text, allow_abbrev=False)

    sample = command("demo", "Run a fictional three-agent handoff in a temporary directory")
    sample.add_argument("--json", action="store_true")
    sample.add_argument("--zh", action="store_true")
    setup = command("setup", "Link a workspace to its own private vault")
    setup.add_argument("workspace", nargs="?", default=".", type=Path)
    setup.add_argument("--name")
    connect = command("connect", "Preview a project skill and optional startup reminder")
    connect.add_argument("client", choices=workspace.CLIENTS)
    connect.add_argument("--workspace", type=Path, default=Path("."))
    connect.add_argument("--hooks", action="store_true")
    hook = command("hook", "Read a client SessionStart event from stdin")
    hook.add_argument("client", choices=workspace.CLIENTS)
    commands = {}
    for cmd, help_text in (
        ("init", "Create a standalone vault at a new path"),
        ("resume", "Read the current handoff and base revision"),
        ("save", "Preview, draft or publish a local handoff"),
        ("review", "List local drafts or inspect one by ID"),
        ("history", "List or open earlier handoff snapshots by ID"),
        ("lessons", "Read durable project lessons and their separate base"),
        ("remember", "Preview or update a lesson by stable key"),
        ("import", "Preview a selected JSONL export for local storage"),
        ("find", "Search historical messages in time order"),
        ("show", "Read the complete filtered message by reference"),
        ("doctor", "Check local structure and snapshot integrity"),
    ):
        commands[cmd] = command(cmd, help_text)
        optional = cmd in ("resume", "save", "doctor", "lessons", "remember")
        commands[cmd].add_argument(
            "vault",
            nargs="?" if optional else None,
            default="@",
            help="Vault directory or @ for this workspace",
        )
    commands["resume"].add_argument(
        "--include-review",
        action="store_true",
        help="Show old or future-dated notes for inspection",
    )
    commands["init"].add_argument("--name", required=True)
    for field in ("base", "done", "check", "next"):
        commands["save"].add_argument("--" + field, required=True)
    commands["save"].add_argument("--ref", help="Link a filtered local message with its role")
    write = commands["save"].add_mutually_exclusive_group()
    write.add_argument(
        "--draft", action="store_true", help="Save a proposal without changing current progress"
    )
    for name in ("review", "history"):
        commands[name].add_argument("id", nargs="?")
    for arg in ("base", "key", "text"):
        commands["remember"].add_argument("--" + arg, required=True)
    for item in (
        setup,
        connect,
        write,
        commands["review"],
        commands["import"],
        commands["remember"],
    ):
        item.add_argument(
            "--apply", action="store_true", help="Write the requested changes locally"
        )
    commands["import"].add_argument("source", choices=archive.SOURCES)
    commands["import"].add_argument("file", type=Path)
    commands["import"].add_argument("--expected", help="Require this snapshot ID from preview")
    commands["find"].add_argument("query")
    commands["find"].add_argument("--role", choices=archive.ROLES)
    commands["find"].add_argument("--limit", type=int, default=5)
    commands["show"].add_argument("ref")
    return parser.parse_args(argv)


def run(args):
    cmd = args.command
    if cmd == "setup":
        return workspace.setup(args.workspace, args.name, args.apply)
    if cmd == "connect":
        return workspace.connect(args.workspace, args.client, args.hooks, args.apply)
    if cmd == "init":
        if args.vault == "@":
            raise ValueError("Use setup to link a project")
        return init(args.vault, args.name).resume()
    vault = workspace.resolve(Path.cwd())[1] if args.vault == "@" else Vault(args.vault)
    if cmd == "resume":
        return vault.resume(args.include_review)
    if cmd == "save":
        fields = (args.base, args.done, args.check, args.next)
        if args.draft:
            return notes.draft(vault, *fields, ref=args.ref)
        return vault.save(*fields, apply=args.apply, ref=args.ref)
    if cmd == "review":
        return notes.review(vault, args.id, args.apply)
    if cmd == "history":
        return notes.history(vault, args.id)
    if cmd == "lessons":
        return notes.lessons(vault)
    if cmd == "remember":
        return notes.remember(vault, args.key, args.text, args.base, args.apply)
    if cmd == "import":
        return archive.import_file(vault, args.source, args.file, args.apply, args.expected)
    if cmd == "find":
        return archive.find(vault, args.query, args.role, args.limit)
    if cmd == "show":
        return archive.show(vault, args.ref)
    return notes.audit(vault)


def main(argv=None):
    args = parse(argv)
    try:
        if args.command == "hook":
            result = workspace.hook(args.client, json.loads(sys.stdin.buffer.read(65536)))
            if result:
                print(json.dumps(result))
            return 0
        if args.command == "demo":
            result = demo(args.zh)
            if not args.json:
                print(render(result, args.zh))
                return 0
        else:
            result = run(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("status") in ("attention", "conflict") else 0
    except (OSError, ValueError, OverflowError, RecursionError, RuntimeError) as exc:
        if args.command == "hook":
            return 0
        print(f"batonnote: {exc}", file=sys.stderr)
        return 2
