"""Exercise the real readers, review workflow and stale-write guard on synthetic data."""

import json
import tempfile
from pathlib import Path

from . import archive, notes
from .vault import init


def demo(zh=False):
    messages = (
        ["我建议公开付费版源码。", "可以上架商店，源码继续保密。", "上架前先检查安装包，等我确认。"]
        if zh
        else [
            "I suggest publishing the source.",
            "The store listing is fine. Keep the source private.",
            "Inspect the package first. Wait for my approval before listing.",
        ]
    )
    examples = {
        "codex": {
            "timestamp": "2026-12-12T10:00:00Z",
            "type": "event_msg",
            "payload": {"type": "agent_message", "message": messages[0]},
        },
        "claude": {
            "timestamp": "2026-12-13T10:00:00Z",
            "type": "user",
            "message": {"content": messages[1]},
        },
        "antigravity": {
            "created_at": "2026-12-14T10:00:00Z",
            "type": "USER_INPUT",
            "content": messages[2],
        },
    }
    fields = (
        ("安装测试已通过。", "安装包是否含私有源码？", "列出包内文件，等用户确认。")
        if zh
        else (
            "Install test passed.",
            "Does the package include private source?",
            "List the files and wait for approval.",
        )
    )
    with tempfile.TemporaryDirectory(prefix="batonnote-demo-") as folder:
        root = Path(folder).resolve()
        vault = init(root / "memory", "Kestrel")
        base = vault.resume()["base"]
        for source, event in examples.items():
            path = root / f"{source}.jsonl"
            path.write_text(json.dumps(event), encoding="utf-8")
            archive.import_file(vault, source, path, True)
        evidence = archive.find(vault, "安装包" if zh else "package", "user")["hits"][0]
        pending = notes.draft(vault, base, *fields, ref=evidence["ref"])
        notes.review(vault, pending["id"], True)
        conflict = notes.review(vault, pending["id"])["status"]
        return {
            "demo": "fiction",
            "resume": vault.resume(),
            "older_writer": conflict,
            "history": list(
                archive.show(vault, r["ref"])
                for r in sorted(archive.records(vault), key=lambda r: r["time"])
            ),
        }


def render(result, zh=False):
    note = result["resume"]
    lines = [
        "BatonNote  /  Kestrel  ·  " + ("虚构示例" if zh else "fictional demo"),
        "",
        "01  " + ("上次的三条消息" if zh else "Three messages across sessions"),
    ]
    for i, item in enumerate(result["history"]):
        label = ["Codex", "Claude Code", "Antigravity"][i]
        role = ("用户" if item["role"] == "user" else "助手") if zh else item["role"]
        lines.append(f"    {label:<12}  {role:<10}  {item['text']}")
    lines += ["", "02  " + ("审阅草稿后，新会话接手" if zh else "Next session, after draft review")]
    for key, label in zip(("done", "check", "next"), ("已完成", "待核对", "下一步")):
        lines.append(f"    {label if zh else key.title():<12}  {note[key]}")
    lines += [
        "",
        "03  " + ("旧会话使用旧版本再次提交" if zh else "Another session still has the old base"),
        f"    {result['older_writer'].upper()}   "
        + (
            "先核对新进度，旧记录不能直接覆盖。"
            if zh
            else "Reconcile the two versions before writing."
        ),
        "",
        "演示结束。临时记忆库已清理。" if zh else "Demo complete. Temporary vault removed.",
    ]
    return "\n".join(lines)
