import json
import os
import subprocess
import sys
from pathlib import Path

from devwatch_collector import config, hook, spool

from helpers import REPO, TempHomeCase, check_schema, fixture


class HookTest(TempHomeCase):
    def payload(self, name, cwd):
        p = fixture(name)
        p["cwd"] = str(cwd)
        if isinstance(p.get("tool_input"), dict) and "file_path" in p["tool_input"]:
            p["tool_input"]["file_path"] = str(Path(cwd) / "src" / "a.ts")
        return p

    def test_events_are_queued_and_valid(self):
        repo = self.make_repo(remote="git@github.com:me/demo.git")
        out = hook.handle(self.payload("session_start", repo))
        self.assertEqual([e["type"] for e in out], ["session.started", "git.snapshot"])
        for event in out:
            check_schema(self, event)
        self.assertEqual(out[0]["project"], {"key": "github.com/me/demo", "name": "demo", "worktree_path": None})
        self.assertEqual(out[0]["session"]["provider_session_id"], "11111111-2222-3333-4444-555555555555")
        self.assertEqual(out[1]["data"]["branch"], "main")
        self.assertNotIn("session", out[1])
        self.assertEqual(len(spool.pending()), 2)

    def test_edit_path_relative_to_real_repo(self):
        repo = self.make_repo()
        [event] = hook.handle(self.payload("pre_tool_use_edit", repo))
        self.assertEqual(event["data"]["summary"], "src/a.ts")

    def test_git_snapshot_throttled_after_edits(self):
        repo = self.make_repo()
        first = hook.handle(self.payload("post_tool_use_edit", repo))
        second = hook.handle(self.payload("post_tool_use_edit", repo))
        self.assertIn("git.snapshot", [e["type"] for e in first])
        self.assertNotIn("git.snapshot", [e["type"] for e in second])
        # Stop always refreshes
        third = hook.handle(self.payload("stop", repo))
        self.assertIn("git.snapshot", [e["type"] for e in third])

    def test_ignored_event_queues_nothing(self):
        repo = self.make_repo()
        self.assertEqual(hook.handle(self.payload("cwd_changed", repo)), [])
        self.assertEqual(spool.pending(), [])

    def test_non_git_cwd(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        out = hook.handle(self.payload("stop", plain))
        self.assertEqual([e["type"] for e in out], ["turn.completed"])
        self.assertTrue(out[0]["project"]["key"].startswith("path:m_"))

    def test_machine_id_stable(self):
        a = config.load()["machine_id"]
        b = config.load()["machine_id"]
        self.assertEqual(a, b)
        self.assertTrue(a.startswith("m_"))

    def test_queue_cap(self):
        repo = self.make_repo()
        for _ in range(5):
            hook.handle(self.payload("notification_idle", repo))
        self.assertEqual(spool.enforce_cap(3), 2)
        self.assertEqual(len(spool.pending()), 3)


class CliHookTest(TempHomeCase):
    def run_cli(self, stdin: str):
        env = dict(os.environ, DEVWATCH_HOME=str(self.devwatch_home))
        return subprocess.run(
            [sys.executable, str(REPO / "collector" / "devwatch.py"), "hook"],
            input=stdin, capture_output=True, text=True, env=env, timeout=30,
        )

    def test_prints_nothing_and_exits_zero(self):
        repo = self.make_repo()
        p = fixture("user_prompt_submit")
        p["cwd"] = str(repo)
        result = self.run_cli(json.dumps(p))
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertEqual(len(spool.pending()), 1)

    def test_garbage_input_is_logged_not_raised(self):
        result = self.run_cli("this is not json")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        self.assertIn("hook failed", (self.devwatch_home / "collector.log").read_text())
