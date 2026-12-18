"""Local reviewed handoffs, recoverable snapshots and concise project lessons."""

import json
import re

from .vault import (
    CAUTION,
    MAX_NOTE,
    digest,
    line,
    needs_review,
    now,
    regular,
    replace,
    timestamp,
    write_new,
)

LESSONS = "projects/lessons.md"


def as_id(value):
    if not re.fullmatch(r"[a-f0-9]{16}", value):
        raise ValueError("Use an exact 16-character revision ID")
    return value


def draft(vault, base, done, check, next_step, ref=None):
    with vault.lock():
        preview = vault.save(base, done, check, next_step, ref=ref)
        record = {
            "project_id": vault.id,
            "base": base,
            "created": now().isoformat(),
            "proposal": preview["proposed"],
        }
        body = json.dumps(record, ensure_ascii=False, sort_keys=True).encode()
        key = digest(body)[:16]
        folder = vault.directory(".batonnote/drafts", create=True)
        write_new(folder / f"{key}.json", body)
        return {"status": "draft", "id": key, **record}


def proposal(vault, key):
    folder = vault.directory(".batonnote/drafts")
    body = regular(folder / f"{as_id(key)}.json")
    if digest(body)[:16] != key:
        raise ValueError("Draft content changed")
    record = json.loads(body)
    if not isinstance(record, dict) or record.get("project_id") != vault.id:
        raise ValueError("Wrong project for this draft")
    fields = record.get("proposal")
    if (
        not isinstance(fields, dict)
        or not isinstance(record.get("base"), str)
        or not {"done", "check", "next"} <= fields.keys() <= {"done", "check", "next", "evidence"}
    ):
        raise ValueError("Invalid draft structure")
    as_id(record["base"])
    for field in ("done", "check", "next"):
        line(fields[field], 600)
    if "evidence" in fields:
        evidence = fields["evidence"]
        if (
            not isinstance(evidence, dict)
            or evidence.get("role") not in ("user", "assistant")
            or not isinstance(evidence.get("ref"), str)
        ):
            raise ValueError("Invalid draft evidence")
    record["warning"] = needs_review(timestamp(record.get("created")))
    return record


def review(vault, key=None, apply=False):
    old = vault.resume()
    if key is None:
        if apply:
            raise ValueError("Select one draft ID before applying")
        folder = vault.directory(".batonnote/drafts")
        drafts = []
        for path in folder.glob("*.json"):
            r = proposal(vault, path.stem)
            drafts.append(
                {
                    "id": path.stem,
                    "created": r["created"],
                    "matches_base": r["base"] == old["base"],
                    "warning": r["warning"],
                }
            )
        return {
            "project": vault.name,
            "drafts": sorted(drafts, key=lambda r: r["created"], reverse=True),
        }
    record = proposal(vault, key)
    fields = record["proposal"]
    if not apply:
        return {
            "status": "review" if old["base"] == record["base"] else "conflict",
            "created": record["created"],
            "warning": record["warning"],
            "id": key,
            "base": record["base"],
            "current": old,
            "proposed": fields,
        }
    if record["warning"]:
        raise ValueError(
            "Draft timestamp requires review. Prepare a fresh proposal after checking the facts"
        )
    return vault.save(
        record["base"],
        fields["done"],
        fields["check"],
        fields["next"],
        apply=True,
        ref=fields.get("evidence", {}).get("ref"),
    )


def history(vault, key=None):
    folder = vault.directory(".batonnote/history")
    if key:
        data = regular(folder / f"{as_id(key)}.md")
        if digest(vault.id.encode() + data)[:16] != key:
            raise ValueError("Snapshot mismatch")
        return {"notice": CAUTION, "revision": key, "markdown": data.decode()}
    return {"project": vault.name, "snapshots": sorted(p.stem for p in folder.glob("*.md"))}


def lessons(vault):
    raw = regular(vault.root / LESSONS)
    base = digest(vault.id.encode() + b"lessons" + raw)[:16]
    rows = raw.decode().splitlines()
    if not rows or rows[0] != "# Durable lessons":
        raise ValueError("Review the lessons heading before editing")
    entries = {}
    for row in rows[1:]:
        if not row.strip():
            continue
        match = re.fullmatch(r"- \[([a-z0-9_-]{1,48})\] (.+)", row)
        if not match or match[1] in entries:
            raise ValueError("Ambiguous lesson key or invalid Markdown. Check projects/lessons.md")
        entries[match[1]] = line(match[2], 360)
    return {"notice": CAUTION, "project": vault.name, "base": base, "entries": entries}


def remember(vault, key, text, base, apply=False):
    if not re.fullmatch(r"[a-z0-9_-]{1,48}", key):
        raise ValueError("Use a stable lowercase lesson key with digits, _ or -")
    entry = line(text, 360)
    before = lessons(vault)
    if before["base"] != base:
        raise ValueError("Lessons changed. Compare with the current list before editing")
    result = {
        "project": vault.name,
        "key": key,
        "before": before["entries"].get(key),
        "proposed": entry,
    }
    if not apply:
        return {**result, "status": "preview"}
    with vault.lock():
        if lessons(vault)["base"] != base:
            raise ValueError("Lessons changed during write")
        entries = {**before["entries"], key: entry}
        body = (
            "# Durable lessons\n\n" + "".join(f"- [{k}] {v}\n" for k, v in entries.items())
        ).encode()
        if len(body) > MAX_NOTE:
            raise ValueError("Lessons too long. Review and condense before adding more")
        path = vault.root / LESSONS
        snapshot = vault.directory(".batonnote/history", create=True) / f"lessons-{base}.bak"
        previous = regular(path)
        if not snapshot.exists():
            write_new(snapshot, previous)
        elif regular(snapshot) != previous:
            raise ValueError("Lesson snapshot mismatch")
        replace(path, body)
        return {**result, "status": "saved", "base": lessons(vault)["base"]}


def audit(vault):
    """Check small files first, then stream the explicitly selected local archive."""
    from .archive import records

    issues = vault.issues()
    if (vault.root / LESSONS).exists():
        lessons(vault)
    review(vault)
    for key in history(vault)["snapshots"]:
        history(vault, key)
    return {
        "project": vault.name,
        "status": "attention" if issues else "ok",
        "issues": issues,
        "archived_messages": sum(1 for _ in records(vault)),
        "scope": "Local structure and integrity only. No semantic or remote checks.",
    }
