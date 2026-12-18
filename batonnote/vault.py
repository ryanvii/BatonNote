"""Explicit vault boundaries and compare-before-write Markdown handoffs."""

import hashlib
import json
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

CURRENT = "progress/current.md"
MARKER = ".batonnote/vault.json"
IGNORE = (
    "/archive/\n/.batonnote/drafts/\n/.batonnote/history/\n/.batonnote/write.lock\n*.tmp\n.env*\n"
)
CAUTION = (
    "Historical context only. Check the workspace and current request. No authorization implied."
)
MAX_CHARS = 600
MAX_NOTE = 32_768
SECRET = re.compile(
    r"(?i)\b(?:sk-[a-z0-9_-]{16,}|gh[pousr]_[a-z0-9_]{16,}|github_pat_[a-z0-9_]{12,})"
    r"|(?i:\bBearer\s+\S+)"
    r"""|(?i:["']?(?:password|passwd|api[_-]?key|access[_-]?token|secret|cookie|authorization)["']?\s*[:=]\s*[^\n]+)"""
    r"|-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*?(?:-----END [^\n]*PRIVATE KEY-----|\Z)"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def timestamp(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Timestamp must include time zone")
    return dt.astimezone(timezone.utc)


def now():
    return datetime.now(timezone.utc)


def needs_review(date):
    age = now() - date
    if age < timedelta(minutes=-5):
        return "future timestamp"
    if age > timedelta(days=7):
        return "over 7 days old"
    return None


def line(text, limit):
    if not isinstance(text, str) or not text.strip() or len(text) > limit or not text.isprintable():
        raise ValueError(f"Expected one nonempty printable line up to {limit} characters")
    if SECRET.search(text):
        raise ValueError("Possible secret detected. Remove it before saving")
    return text.strip()


def local(path):
    path = Path(path).absolute()
    if path.resolve(strict=False) != path:
        raise ValueError("Use a direct path without symlinks or '..'")
    return path


def regular(path, limit=MAX_NOTE):
    local(path)
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Not a private regular file: {path.name}")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"File too large: {path.name}")
    return data


def write_new(path, data):
    local(path)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
        f.write(data)


def replace(path, data):
    local(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def init(root, name):
    root = local(root)
    name = line(name, 80)
    if root.exists():
        raise ValueError("Destination already exists. Use a new, separate directory")
    if any((p / ".git").exists() or (p / ".batonnote/vault.json").exists() for p in root.parents):
        raise ValueError("Keep this vault outside application repositories and other vaults")
    root.mkdir(mode=0o700)
    for folder in [".batonnote", "progress", "projects"]:
        (root / folder).mkdir(mode=0o700)
    write_new(root / ".gitignore", IGNORE.encode())
    write_new(
        root / "MEMORY.md",
        (f"# {name}\n\n## Index\n- [[progress/current]]\n- [[projects/lessons]]\n").encode(),
    )
    write_new(root / "projects/lessons.md", b"# Durable lessons\n")
    write_new(root / CURRENT, b"# No handoff yet\n")
    marker = {"format": "batonnote/1", "name": name, "id": uuid.uuid4().hex}
    write_new(root / MARKER, json.dumps(marker, ensure_ascii=False).encode())
    return Vault(root)


class Vault:
    def __init__(self, root):
        self.root = local(root)
        meta = json.loads(regular(self.root / MARKER))
        if not isinstance(meta, dict) or meta.get("format") != "batonnote/1":
            raise ValueError("Expected a BatonNote v1 vault")
        self.name = line(meta.get("name"), 80)
        self.id = line(meta.get("id"), 32)

    def directory(self, rel, create=False):
        p = local(self.root / rel)
        if create:
            p.mkdir(mode=0o700, exist_ok=True)
        if p.exists() and not p.is_dir():
            raise ValueError(f"Expected directory: {rel}")
        return p

    @contextmanager
    def lock(self):
        path = self.root / ".batonnote/write.lock"
        try:
            write_new(path, b"")
        except FileExistsError as exc:
            raise ValueError("Vault busy. Run doctor before retrying") from exc
        try:
            yield
        finally:
            path.unlink()

    def state(self):
        content = regular(self.root / CURRENT)
        if len(content.decode()) > 1000:
            raise ValueError("Oversized handoff. Review progress/current.md manually")
        return digest(self.id.encode() + content)[:16], content

    def resume(self, include_review=False):
        rev, data = self.state()
        text = data.decode()
        if text == "# No handoff yet\n":
            return {"project": self.name, "base": rev, "status": "empty", "notice": CAUTION}
        rows = text.splitlines()
        prefixes = ["# Handoff ", "- Done: ", "- Check: ", "- Next: "]
        evidence = {}
        if len(rows) == 5 and re.fullmatch(
            r"- Source: (user|assistant) [a-f0-9]{16}:[1-9][0-9]{0,7}", rows[-1]
        ):
            _, _, role, ref = rows.pop().split()
            evidence = {"evidence": {"role": role, "ref": ref}}
        if len(rows) != 4 or any(not r.startswith(p) for r, p in zip(rows, prefixes)):
            raise ValueError("Ambiguous handoff. Review progress/current.md manually")
        date = timestamp(rows[0][len(prefixes[0]) :])
        fields = [line(r[len(p) :], MAX_CHARS) for r, p in zip(rows[1:], prefixes[1:])]
        if sum(map(len, fields)) > MAX_CHARS:
            raise ValueError("Oversized handoff")
        warning = needs_review(date)
        result = {
            "project": self.name,
            "base": rev,
            "status": "review" if warning else "note",
            "warning": warning,
            "notice": CAUTION,
            "source": CURRENT,
            "updated": date.isoformat(),
        }
        if not warning or include_review:
            result.update(zip(("done", "check", "next"), fields))
            result.update(evidence)
        else:
            result["hint"] = "Review progress/current.md locally or use resume --include-review"
        return result

    def save(self, base, done, check, next_step, apply=False, ref=None):
        fields = [line(s, MAX_CHARS) for s in (done, check, next_step)]
        if sum(map(len, fields)) > MAX_CHARS:
            raise ValueError("Handoff exceeds 600 characters. Keep details in projects/")
        old = self.resume()
        if old["base"] != base:
            raise ValueError("Stale or wrong project base. Resume again and reconcile changes")
        payload = dict(zip(("done", "check", "next"), fields))
        extra = ""
        if ref:
            from .archive import show

            item = show(self, ref)
            payload["evidence"] = {"role": item["role"], "ref": ref}
            extra = f"- Source: {item['role']} {ref}\n"
        if not apply:
            return {"status": "preview", "before": old, "proposed": payload}
        with self.lock():
            current, data = self.state()
            if current != base:
                raise ValueError("Concurrent change. Resume again")
            history = self.directory(".batonnote/history", create=True)
            backup = history / f"{current}.md"
            if not backup.exists():
                write_new(backup, data)
            elif regular(backup) != data:
                raise ValueError("Snapshot mismatch")
            stamp = now().isoformat()
            content = f"# Handoff {stamp}\n- Done: {fields[0]}\n- Check: {fields[1]}\n- Next: {fields[2]}\n"
            replace(self.root / CURRENT, (content + extra).encode())
            return self.resume()

    def issues(self):
        problems = []
        view = self.resume(include_review=True)
        if "evidence" in view:
            from .archive import show

            try:
                item = show(self, view["evidence"]["ref"])
                if item["role"] != view["evidence"]["role"]:
                    problems.append("Evidence speaker changed")
            except (ValueError, OSError):
                problems.append("Evidence unavailable locally. Review before relying on it")
        if view.get("warning"):
            problems.append(view["warning"])
        if (self.root / ".batonnote/write.lock").exists():
            problems.append("Write lock present. Check for an active writer")
        index = regular(self.root / "MEMORY.md").decode()
        links = set(re.findall(r"\[\[([^\]\n]+)\]\]", index))
        for needed in ("progress/current", "projects/lessons"):
            if needed not in links:
                problems.append(f"Index missing {needed}")
        for link in sorted(links):
            if not re.fullmatch(r"(?:projects|progress)/[\w-]+", link):
                problems.append(f"Unsupported link: {link}")
                continue
            target = local(self.root / (link + ".md"))
            if not target.is_file():
                problems.append(f"Missing note: {link}")
        ignores = regular(self.root / ".gitignore").decode()
        if ignores != IGNORE:
            problems.append("Default .gitignore changed. Review archive protection")
        if len(list((self.root / "progress").glob("*.md"))) != 1:
            problems.append("Multiple progress files. Only current.md is used")
        return problems
