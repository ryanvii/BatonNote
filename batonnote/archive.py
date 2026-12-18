"""Import user-selected JSONL exports into immutable, local, role-labelled snapshots."""

import heapq
import json
import re

from .vault import CAUTION, IGNORE, SECRET, digest, line, local, regular, timestamp, write_new

MAX_FILE = 32 * 1024 * 1024
SOURCES = ("codex", "claude", "antigravity")
ROLES = ("user", "assistant")


def body_text(content):
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for item in content:
        if not isinstance(item, dict) or item.get("type") not in (
            "text",
            "input_text",
            "output_text",
            "Text",
        ):
            continue
        if isinstance(item.get("text"), str):
            parts.append(item["text"])
    return "\n".join(parts)


def event(source, row):
    """Only allow known dialogue events. Exclude tools, reasoning and session metadata."""
    kind = row.get("type")
    if not isinstance(kind, str):
        return None
    time = row.get("timestamp")
    if source == "codex":
        if kind != "event_msg":
            return None
        data = row.get("payload") or {}
        if not isinstance(data, dict) or not isinstance(data.get("type"), str):
            return None
        if data.get("type") == "item_completed":
            item = data.get("item") or {}
            if not isinstance(item, dict) or not isinstance(item.get("type"), str):
                return None
            role = {"UserMessage": "user", "AgentMessage": "assistant"}.get(item.get("type"))
            return time, role, body_text(item.get("content")), "item"
        role = {"user_message": "user", "agent_message": "assistant"}.get(data.get("type"))
        return time, role, body_text(data.get("message")), "event"
    if source == "claude":
        msg = row.get("message")
        if kind not in ROLES or row.get("isMeta") or not isinstance(msg, dict):
            return None
        if msg.get("role", kind) != kind:
            raise ValueError("Inconsistent Claude speaker labels")
        return time, kind, body_text(msg.get("content")), "message"
    if source != "antigravity":
        raise ValueError("Unknown source")
    role = {"USER_INPUT": "user", "PLANNER_RESPONSE": "assistant"}.get(kind)
    text = body_text(row.get("content"))
    if role == "user":
        match = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", text, re.DOTALL)
        text = (
            match[1]
            if match
            else re.sub(
                r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", text, flags=re.DOTALL
            )
        )
    return row.get("created_at"), role, text, "step"


def prepare(source, data):
    records, redactions = [], 0
    seen = set()
    for i, raw in enumerate(data.splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
            if not isinstance(row, dict):
                raise TypeError("Expected a JSON object")
            msg = event(source, row)
            if not msg or msg[1] not in ROLES or not msg[2].strip():
                continue
            dt, role, text, variant = msg
            dt = timestamp(dt).isoformat()
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Invalid dialogue record at line {i}") from exc
        text, n = SECRET.subn("[REDACTED]", text)
        key = (dt, role, text)
        if key in seen and source == "codex":
            continue
        seen.add(key)
        redactions += n
        records.append(
            {"source": source, "time": dt, "role": role, "text": text, "line": i, "format": variant}
        )
    if not records:
        raise ValueError("No supported dialogue messages found")
    return records, redactions


def import_file(vault, source, path, apply=False, expected=None):
    if source not in SOURCES:
        raise ValueError("Unknown source")
    path = local(path)
    if path.suffix.lower() != ".jsonl":
        raise ValueError("Choose one JSONL export")
    records, redactions = prepare(source, regular(path, MAX_FILE))
    content = b"".join(
        (json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n").encode() for r in records
    )
    if len(content) > MAX_FILE:
        raise ValueError("Archive too large. Split the export")
    key = digest(content)
    if expected is not None and key[:16] != expected:
        raise ValueError("Input changed after preview. Review the new snapshot first")
    info = {
        "status": "preview",
        "project": vault.name,
        "source": source,
        "turns": len(records),
        "filtered": redactions,
        "snapshot": key[:16],
        "notice": "Best-effort filtering only. Review the source for private data before storing locally.",
    }
    if not apply:
        return info
    with vault.lock():
        if regular(vault.root / ".gitignore").decode() != IGNORE:
            raise ValueError("Review and restore vault ignore rules before archiving")
        dest = vault.directory("archive", create=True) / f"{key}.jsonl"
        if dest.exists():
            if regular(dest, MAX_FILE) != content:
                raise ValueError("Archive digest mismatch")
            info["status"] = "unchanged"
        else:
            write_new(dest, content)
            info["status"] = "imported"
    return info


def records(vault, prefix=""):
    directory = vault.directory("archive")
    paths = sorted(directory.glob(f"{prefix}*.jsonl"))
    if prefix and len(paths) != 1:
        raise ValueError("Reference missing or ambiguous")
    for file in paths:
        data = regular(file, MAX_FILE)
        if digest(data) != file.stem:
            raise ValueError("Archive changed or incomplete. Inspect the snapshot")
        for n, raw in enumerate(data.splitlines(), 1):
            r = json.loads(raw)
            if (
                not isinstance(r, dict)
                or r.get("role") not in ROLES
                or r.get("source") not in SOURCES
            ):
                raise ValueError("Unsupported archive record")
            timestamp(r.get("time"))
            if not isinstance(r.get("text"), str) or type(r.get("line")) is not int:
                raise ValueError("Invalid archive entry")
            yield {**r, "ref": f"{file.stem[:16]}:{n}"}


def find(vault, query, role=None, limit=5):
    if not 1 <= limit <= 20 or role not in (*ROLES, None):
        raise ValueError("Expected user/assistant and a limit between 1 and 20")
    pattern = re.compile(re.escape(line(query, 120)), re.IGNORECASE)

    def matches():
        for r in records(vault):
            if role and r["role"] != role:
                continue
            text = r.pop("text")
            hit = pattern.search(text)
            if hit:
                a, b = max(0, hit.start() - 110), min(len(text), hit.end() + 110)
                yield {**r, "excerpt": text[a:b], "clipped": a > 0 or b < len(text)}

    hits = heapq.nlargest(limit, matches(), key=lambda r: timestamp(r["time"]))
    return {"notice": CAUTION, "order": "UTC descending. Equal times are unordered.", "hits": hits}


def show(vault, ref):
    if not re.fullmatch(r"[a-f0-9]{16}:[1-9][0-9]{0,7}", ref):
        raise ValueError("Use a reference from find")
    prefix = ref.split(":")[0]
    for r in records(vault, prefix):
        if r["ref"] == ref:
            return {"notice": CAUTION, **r}
    raise ValueError("Missing message")
