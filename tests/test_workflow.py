import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from batonnote import archive, notes
from batonnote import workspace as ws
from batonnote.demo import demo
from batonnote.vault import Vault, now


class Flow(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.top = Path(sandbox.name).resolve()
        self.project = self.top / "project with spaces"
        self.project.mkdir()
        self.store = self.top / "local"
        self.env = patch.dict(
            os.environ, {"BATONNOTE_HOME": str(self.store), "HOME": str(self.top)}
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.v = Vault(ws.setup(self.project, apply=True)["vault"])
        self.base = self.v.resume()["base"]
        self.fields = (self.base, "tested", "unknown", "inspect code")

    def test_setup_preview_has_no_side_effects(self):
        new = self.top / "other"
        new.mkdir()
        plan = ws.setup(new)
        self.assertFalse(Path(plan["vault"]).exists())
        self.assertFalse(list(new.iterdir()))
        self.assertFalse(list(self.project.iterdir()))
        self.assertEqual(ws.setup(self.project, apply=True)["vault"], str(self.v.root))

    def test_no_link_leak_across_git_boundary(self):
        folder = self.project / "nested"
        folder.mkdir()
        self.assertEqual(ws.resolve(folder)[1].id, self.v.id)
        (folder / ".git").write_text("gitdir: other")
        with self.assertRaisesRegex(ValueError, "No BatonNote"):
            ws.resolve(folder)
        self.assertNotEqual(ws.setup(folder, apply=True)["base"], self.base)

    def test_replaced_folder(self):
        self.project.rename(self.top / "old")
        self.project.mkdir()
        with self.assertRaises(ValueError):
            ws.resolve(self.project)

    def test_hook_empty_or_wrong_event(self):
        payload = {"hook_event_name": "SessionStart", "cwd": str(self.project)}
        self.assertIsNone(ws.hook("codex", payload))
        self.v.save(*self.fields, apply=True)
        self.assertIsNone(ws.hook("codex", {**payload, "hook_event_name": "Stop"}))
        self.assertIsNone(ws.hook("claude", {**payload, "cwd": str(self.top / "not-a-directory")}))
        self.assertIsNone(
            ws.hook(
                "antigravity",
                {
                    "hookEventName": "SessionStart",
                    "cwd": str(self.project),
                    "workspacePaths": ["x", "y"],
                },
            )
        )

    def test_hooks_no_note_or_project_content(self):
        self.v.save(*self.fields, apply=True)
        for client in ws.CLIENTS:
            ag = client == "antigravity"
            inp = {
                "hookEventName" if ag else "hook_event_name": "SessionStart",
                "cwd": str(self.project),
            }
            out = ws.hook(client, inp)
            message = (
                out["injectSteps"][0]["systemMessage"]["systemMessage"]
                if ag
                else out["hookSpecificOutput"]["additionalContext"]
            )
            self.assertIn("batonnote resume", message)
            for term in [self.project.name, self.fields[1], "inspect code", str(self.v.root)]:
                self.assertNotIn(term, json.dumps(out))

    def test_three_clients_install_idempotently(self):
        for client, (skills, hooks) in ws.CLIENTS.items():
            self.assertEqual(ws.connect(self.project, client, True)["status"], "preview")
            self.assertFalse((self.project / hooks).exists())
            ws.connect(self.project, client, True, True)
            self.assertTrue((self.project / skills / "batonnote" / "SKILL.md").is_file())
            config = json.loads((self.project / hooks).read_text())
            group = "batonnote" if client == "antigravity" else "hooks"
            self.assertEqual(
                config[group]["SessionStart"][0]["hooks"][0]["command"], f"batonnote hook {client}"
            )
            result = ws.connect(self.project, client, True, True)
            self.assertEqual(set(result["files"].values()), {"unchanged"})

    def test_no_partial_install_on_conflict(self):
        p = self.project / ".claude/settings.local.json"
        p.parent.mkdir()
        p.write_text('{"existing":true}')
        self.assertEqual(ws.connect(self.project, "claude", True)["status"], "conflict")
        with self.assertRaises(ValueError):
            ws.connect(self.project, "claude", True, True)
        self.assertEqual(p.read_text(), '{"existing":true}')
        self.assertFalse((p.parent / "skills").exists())

    def test_no_symlink_install(self):
        outside = self.top / "outside"
        outside.mkdir()
        (self.project / ".agents").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            ws.connect(self.project, "codex", apply=True)
        self.assertEqual(list(outside.iterdir()), [])

    def test_draft_review_gate(self):
        d = notes.draft(self.v, *self.fields)
        self.assertEqual(self.v.resume()["status"], "empty")
        self.assertTrue(notes.review(self.v)["drafts"][0]["matches_base"])
        self.assertEqual(notes.review(self.v, d["id"])["status"], "review")
        self.assertEqual(notes.review(self.v, d["id"], True)["done"], "tested")
        self.assertEqual(notes.review(self.v, d["id"])["status"], "conflict")
        with self.assertRaisesRegex(ValueError, "base"):
            notes.review(self.v, d["id"], True)
        with self.assertRaises(ValueError):
            notes.review(self.v, apply=True)
        self.assertEqual(notes.audit(self.v)["status"], "ok")

    def test_old_draft_cannot_refresh_itself(self):
        for days in (-9, 2):
            with patch("batonnote.notes.now", return_value=now() + timedelta(days=days)):
                d = notes.draft(self.v, *self.fields)
            self.assertTrue(notes.review(self.v, d["id"])["warning"])
            with self.assertRaisesRegex(ValueError, "timestamp"):
                notes.review(self.v, d["id"], True)
            self.assertEqual(self.v.resume()["base"], self.base)

    def test_cross_project_draft_copy_rejected(self):
        d = notes.draft(self.v, *self.fields)
        other = self.top / "other"
        other.mkdir()
        v = Vault(ws.setup(other, apply=True)["vault"])
        path = self.v.root / ".batonnote/drafts" / (d["id"] + ".json")
        (v.directory(".batonnote/drafts", create=True) / path.name).write_bytes(path.read_bytes())
        with self.assertRaisesRegex(ValueError, "Wrong project"):
            notes.review(v, d["id"], True)
        self.assertEqual(v.resume()["status"], "empty")

    def test_tampered_draft(self):
        d = notes.draft(self.v, *self.fields)
        path = self.v.root / ".batonnote/drafts" / (d["id"] + ".json")
        path.write_text(path.read_text().replace("tested", "not tested"))
        with self.assertRaisesRegex(ValueError, "changed"):
            notes.review(self.v, d["id"], True)
        self.assertEqual(self.v.resume()["status"], "empty")

    def test_snapshot_can_be_read_without_mutating_current(self):
        original = self.v.save(*self.fields, apply=True)
        change = self.v.save(original["base"], "different", "x", "y", True)
        before = notes.history(self.v, original["base"])
        self.assertIn("tested", before["markdown"])
        self.assertEqual(change, self.v.resume())
        with self.assertRaises(ValueError):
            notes.history(self.v, "../../other")

    def test_conventions_have_their_own_base(self):
        key = notes.lessons(self.v)["base"]
        notes.remember(self.v, "cli", "use v1", key)
        self.assertEqual(notes.lessons(self.v)["entries"], {})
        new = notes.remember(self.v, "cli", "use v1", key, True)
        with self.assertRaises(ValueError):
            notes.remember(self.v, "cli", "stale", key, True)
        notes.remember(self.v, "cli", "use v2", new["base"], True)
        self.assertEqual(notes.lessons(self.v)["entries"], {"cli": "use v2"})
        self.assertEqual(self.v.resume()["base"], self.base)

    def test_unstructured_notes_preserved(self):
        file = self.v.root / notes.LESSONS
        file.write_text("custom formatting")
        with self.assertRaises(ValueError):
            notes.remember(self.v, "cli", "use v1", "base", True)
        self.assertEqual(file.read_text(), "custom formatting")

    def test_snapshot_change_after_preview(self):
        p = self.top / "history.jsonl"
        sample = {
            "type": "user",
            "timestamp": "2026-01-01T03:00:00Z",
            "message": {"content": "abc"},
        }
        p.write_text(json.dumps(sample))
        proposal = archive.import_file(self.v, "claude", p)
        p.write_text(json.dumps(sample).replace("abc", "def"))
        with self.assertRaisesRegex(ValueError, "changed"):
            archive.import_file(self.v, "claude", p, True, proposal["snapshot"])
        self.assertFalse((self.v.root / "archive").exists())

    def test_hook_invalid_input_silent(self):
        for text in (
            b"oops",
            b"null",
            b'{"hookEventName":"SessionStart","workspacePaths":1,"cwd":"/abc"}',
        ):
            p = subprocess.run(
                [sys.executable, "-m", "batonnote", "hook", "antigravity"],
                input=text,
                capture_output=True,
                check=False,
                timeout=5,
            )
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))

    def test_demo(self):
        for zh in (False, True):
            result = demo(zh)
            self.assertEqual(result["older_writer"], "conflict")
            self.assertEqual(result["resume"]["evidence"]["role"], "user")
            self.assertEqual(len(result["history"]), 3)
