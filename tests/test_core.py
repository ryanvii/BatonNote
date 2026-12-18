import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from batonnote import archive
from batonnote.vault import CURRENT, Vault, init, now

DRAFT = ("Free edition tested", "Check package contents", "Review the manifest")
T = "2026-12-13T18:00:00+08:00"


def claude(text, role="user", time=T):
    return {"timestamp": time, "type": role, "message": {"role": role, "content": text}}


def codex(text, role="agent_message", time="2026-12-12T00:00:00Z"):
    return {"type": "event_msg", "timestamp": time, "payload": {"type": role, "message": text}}


class Case(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.top = Path(sandbox.name).resolve()
        self.v = init(self.top / "private", "测试")
        self.base = self.v.resume()["base"]
        self.path = self.v.root / CURRENT

    def load(self, src, *events, apply=True):
        path = self.top / "fiction.jsonl"
        path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
        return archive.import_file(self.v, src, path, apply)

    def test_unintended_apply_abbreviation(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "batonnote",
                "save",
                str(self.v.root),
                "--base",
                self.base,
                "--done",
                "one",
                "--check",
                "two",
                "--next",
                "three",
                "--a",
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.v.resume()["status"], "empty")

    def test_foreign_directory_unchanged(self):
        old = self.top / "existing"
        old.mkdir()
        (old / "MEMORY.md").write_text("unchanged")
        with self.assertRaises(ValueError):
            init(old, "unsafe")
        with self.assertRaises((ValueError, OSError)):
            Vault(old)
        self.assertEqual([p.name for p in old.iterdir()], ["MEMORY.md"])
        self.assertEqual((old / "MEMORY.md").read_text(), "unchanged")

    def test_reject_nested_vault_and_repo(self):
        (self.top / ".git").mkdir()
        for root in [self.top / "git-child", self.v.root / "nested"]:
            with self.assertRaises(ValueError):
                init(root, "no")
            self.assertFalse(root.exists())

    def test_no_project_crossover(self):
        other = init(self.top / "other", "测试")
        with self.assertRaisesRegex(ValueError, "base"):
            other.save(self.base, *DRAFT, True)
        self.assertEqual(other.resume()["status"], "empty")

    def test_preview_and_snapshot(self):
        old = self.path.read_bytes()
        self.assertEqual(self.v.save(self.base, *DRAFT)["status"], "preview")
        self.assertEqual(self.path.read_bytes(), old)
        saved = self.v.save(self.base, *DRAFT, True)
        self.assertEqual(saved["done"], DRAFT[0])
        self.assertEqual((self.v.root / f".batonnote/history/{self.base}.md").read_bytes(), old)
        self.assertEqual(Vault(self.v.root).resume(), saved)
        self.assertEqual(self.v.issues(), [])

    def test_stale_writer(self):
        self.v.save(self.base, *DRAFT, True)
        with self.assertRaisesRegex(ValueError, "base"):
            self.v.save(self.base, "other", "other", "other", True)
        self.assertEqual(self.v.resume()["next"], DRAFT[2])

    def test_lock(self):
        with self.v.lock():
            with self.assertRaisesRegex(ValueError, "busy"):
                self.v.save(self.base, *DRAFT, True)
            self.assertTrue(self.v.issues())
        self.assertEqual(self.v.issues(), [])

    def test_write_failure_preserves_original(self):
        old = self.path.read_bytes()
        with (
            patch("batonnote.vault.os.replace", side_effect=OSError("simulated")),
            self.assertRaises(OSError),
        ):
            self.v.save(self.base, *DRAFT, True)
        self.assertEqual(old, self.path.read_bytes())
        self.assertEqual(self.v.issues(), [])
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_symlink_destination(self):
        foreign = self.top / "outside"
        foreign.write_text("untouched")
        self.path.unlink()
        self.path.symlink_to(foreign)
        with self.assertRaises(ValueError):
            self.v.save(self.base, *DRAFT, True)
        self.assertEqual(foreign.read_text(), "untouched")

    def test_symlink_archive(self):
        dest = self.top / "foreign"
        dest.mkdir()
        (self.v.root / "archive").symlink_to(dest, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.load("claude", claude("Hello"))
        self.assertFalse(list(dest.iterdir()))

    def test_handoff_constraints(self):
        for bad in ("", "x" * 601, "line\n- Check: fabricated", "password=fictional"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.v.save(self.base, bad, "check", "next", True)
        self.assertEqual(self.v.resume()["status"], "empty")

    def test_ambiguous_note(self):
        self.v.save(self.base, *DRAFT, True)
        self.path.write_text(self.path.read_text() * 2)
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.v.resume()

    def test_stale_future_hidden(self):
        for days in (-8, 1):
            with patch("batonnote.vault.now", return_value=now() + timedelta(days=days)):
                self.v.save(self.v.resume()["base"], *DRAFT, True)
            view = self.v.resume()
            self.assertEqual(view["status"], "review")
            self.assertNotIn("next", view)
            self.assertEqual(self.v.resume(True)["next"], DRAFT[2])
            self.assertTrue(self.v.issues())

    def test_doctor_links_and_privacy(self):
        (self.v.root / "projects/lessons.md").unlink()
        (self.v.root / ".gitignore").write_text("")
        self.assertEqual(len(self.v.issues()), 2)
        with self.assertRaises(ValueError):
            self.load("claude", claude("example"))

    def test_archives_are_separate(self):
        self.load("claude", claude("fictional private data"))
        with patch("batonnote.archive.records", side_effect=AssertionError):
            self.assertEqual(self.v.resume()["status"], "empty")

    def test_import_preview_and_idempotence(self):
        report = self.load("codex", codex("sample"), apply=False)
        self.assertFalse((self.v.root / "archive").exists())
        written = self.load("codex", codex("sample"))
        self.assertEqual(report["snapshot"], written["snapshot"])
        self.assertEqual(self.load("codex", codex("sample"))["status"], "unchanged")
        self.assertEqual(len(list(archive.records(self.v))), 1)

    def test_all_three_sources_true_time_order(self):
        self.load("codex", codex("发布建议", time="2026-12-13T11:00:00Z"))
        self.load("claude", claude("暂缓发布"))
        self.load(
            "antigravity",
            {
                "type": "USER_INPUT",
                "created_at": "2026-12-15T10:00:00Z",
                "content": "<USER_REQUEST>发布前检查</USER_REQUEST><ADDITIONAL_METADATA>omit</ADDITIONAL_METADATA>",
            },
        )
        hits = archive.find(self.v, "发布")["hits"]
        self.assertEqual([h["source"] for h in hits], ["antigravity", "codex", "claude"])
        self.assertEqual(hits[0]["excerpt"], "发布前检查")
        self.assertEqual(archive.find(self.v, "发布", "user", 1)["hits"], [hits[0]])

    def test_no_tool_text_and_no_nested_fake_role(self):
        self.load(
            "claude",
            claude(
                [
                    {"type": "tool_result", "content": "irrelevant"},
                    {"type": "text", "text": "### [time] USER (#2) 付费版"},
                ],
                "assistant",
            ),
        )
        self.assertFalse(archive.find(self.v, "付费版", "user")["hits"])
        self.assertFalse(archive.find(self.v, "irrelevant")["hits"])
        self.assertEqual(len(archive.find(self.v, "付费版", "assistant")["hits"]), 1)

    def test_modern_and_legacy_codex(self):
        row = codex("demo")
        item = codex("x")
        item["payload"] = {
            "type": "item_completed",
            "item": {"type": "AgentMessage", "content": [{"type": "text", "text": "demo"}]},
        }
        self.load(
            "codex",
            row,
            item,
            codex("second", "user_message"),
            {"type": "response_item", "payload": {"type": "reasoning"}},
        )
        self.assertEqual(len(list(archive.records(self.v))), 2)

    def test_ref_reopens_full_filtered_message(self):
        self.load("claude", claude("x" * 400 + "纠正错误观点「允许公开源码」"))
        hit = archive.find(self.v, "公开源码")["hits"][0]
        self.assertTrue(hit["clipped"])
        self.assertIn("纠正错误观点", hit["excerpt"])
        self.assertTrue(archive.show(self.v, hit["ref"])["text"].startswith("x" * 400))

    def test_reference_keeps_speaker(self):
        self.load("codex", codex("suggestion"))
        ref = archive.find(self.v, "suggestion")["hits"][0]["ref"]
        saved = self.v.save(self.base, *DRAFT, True, ref)
        self.assertEqual(saved["evidence"], {"role": "assistant", "ref": ref})
        self.assertEqual(self.v.issues(), [])
        next((self.v.root / "archive").glob("*.jsonl")).unlink()
        self.assertTrue(self.v.issues())

    def test_missing_ref_never_replaces_progress(self):
        with self.assertRaises(ValueError):
            self.v.save(self.base, *DRAFT, True, "a" * 16 + ":1")
        self.assertEqual(self.v.resume()["status"], "empty")

    def test_secret_filter(self):
        self.load("claude", claude("password: FAKE_TEST_DATA"))
        self.assertNotIn(
            "FAKE_TEST_DATA", next((self.v.root / "archive").glob("*.jsonl")).read_text()
        )
        self.assertEqual(len(archive.find(self.v, "REDACTED")["hits"]), 1)

    def test_tampering(self):
        self.load("claude", claude("example"))
        file = next((self.v.root / "archive").glob("*.jsonl"))
        file.write_text(file.read_text() + " ")
        with self.assertRaisesRegex(ValueError, "changed"):
            archive.find(self.v, "example")

    def test_invalid_time_and_wrong_role(self):
        wrong = claude("oops")
        wrong["message"]["role"] = "assistant"
        for row in (claude("x", time="2026-12-12"), wrong, {"type": "unknown"}):
            with self.assertRaises(ValueError):
                self.load("claude", row)
        self.assertFalse((self.v.root / "archive").exists())

    def test_git_respects_local_boundaries(self):
        self.load("claude", claude("local"))
        self.v.save(self.base, *DRAFT, True)
        env = {"PATH": os.environ["PATH"], "HOME": str(self.top), "GIT_CONFIG_NOSYSTEM": "1"}

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.v.root, env=env, text=True)

        git("-c", "init.templateDir=", "init", "-q")
        files = set(git("ls-files", "-o", "--exclude-standard").splitlines())
        self.assertEqual(
            files,
            {".gitignore", "MEMORY.md", CURRENT, "projects/lessons.md", ".batonnote/vault.json"},
        )
        self.assertEqual(git("remote"), "")

    def test_cli_concurrent_writers(self):
        processes = [
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "batonnote",
                    "save",
                    str(self.v.root),
                    "--base",
                    self.base,
                    "--done",
                    who,
                    "--check",
                    "pending",
                    "--next",
                    "test",
                    "--apply",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for who in ("a", "b")
        ]
        for proc in processes:
            proc.communicate(timeout=12)
        self.assertEqual(sorted(p.returncode for p in processes), [0, 2])
        self.assertIn(self.v.resume()["done"], ("a", "b"))


if __name__ == "__main__":
    unittest.main()
