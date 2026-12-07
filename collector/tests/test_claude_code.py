import json
import unittest

from devwatch_collector.providers import claude_code

from helpers import all_fixtures, fixture

ROOT = "/home/dev/projects/demo"


def convert(name):
    return claude_code.convert(fixture(name), repo_root=ROOT)


class ConvertTest(unittest.TestCase):
    def test_no_leaks_in_any_fixture(self):
        for name, payload in all_fixtures().items():
            with self.subTest(fixture=name):
                out = json.dumps(claude_code.convert(payload, repo_root=ROOT))
                self.assertNotIn("LEAK", out)

    def test_session_start(self):
        self.assertEqual(convert("session_start"), [{
            "type": "session.started",
            "data": {"source": "startup", "model": "claude-opus-5-5", "title": None},
        }])

    def test_prompt_sends_length_not_text(self):
        [item] = convert("user_prompt_submit")
        self.assertEqual(item["type"], "prompt.submitted")
        self.assertEqual(item["data"]["length"], len(fixture("user_prompt_submit")["prompt"]))
        self.assertEqual(item["data"]["title"], "Fix login redirect bug")
        self.assertNotIn("prompt", item["data"])

    def test_bash_tool_started(self):
        [item] = convert("pre_tool_use_bash")
        self.assertEqual(item["type"], "tool.started")
        self.assertEqual(item["data"]["summary"], "GITHUB_TOKEN=*** npm run test -- --watch=false")
        self.assertEqual(item["data"]["description"], "Run the test suite")

    def test_edit_path_relative(self):
        [item] = convert("pre_tool_use_edit")
        self.assertEqual(item["data"]["summary"], "src/auth/login.ts")

    def test_tool_finished_and_failed(self):
        [done] = convert("post_tool_use_bash")
        self.assertEqual(done["type"], "tool.finished")
        self.assertEqual(done["data"]["duration_ms"], 2512)
        [failed] = convert("post_tool_use_failure")
        self.assertEqual(failed["type"], "tool.failed")
        self.assertTrue(failed["data"]["interrupted"])

    def test_attention(self):
        [req] = convert("permission_request")
        self.assertEqual(req["type"], "attention.approval_needed")
        self.assertIn("Authorization: ***", req["data"]["summary"])
        [note] = convert("notification_permission")
        self.assertEqual(note["type"], "attention.approval_needed")
        [idle] = convert("notification_idle")
        self.assertEqual(idle["type"], "attention.input_needed")
        self.assertEqual(idle["data"]["kind"], "idle_prompt")

    def test_ignored_events(self):
        self.assertEqual(convert("notification_auth"), [])
        self.assertEqual(convert("cwd_changed"), [])

    def test_turn_and_session_end(self):
        self.assertEqual(convert("stop")[0]["type"], "turn.completed")
        self.assertEqual(convert("stop")[0]["data"], {})
        self.assertEqual(convert("stop_failure")[0]["data"], {"error": "rate_limit"})
        self.assertEqual(convert("session_end")[0]["data"], {"reason": "prompt_input_exit"})

    def test_subagent(self):
        payload = fixture("subagent_pre_tool_use")
        self.assertEqual(claude_code.session_of(payload)["agent_id"], "a67da2a9e41d4a7ff")

    def test_agent_tool_labelled_by_description(self):
        [item] = convert("pre_tool_use_agent")
        self.assertEqual(item["data"]["summary"], "List server app modules")
        self.assertEqual(item["data"]["agent_type"], "Explore")
        self.assertNotIn("prompt", json.dumps(item))

    def test_agent_finished_links_subagent(self):
        [item] = convert("post_tool_use_agent")
        self.assertEqual(item["data"]["agent_id"], "a9e6245786c48fae4")
        self.assertTrue(item["data"]["background"])

    def test_subagent_lifecycle(self):
        self.assertEqual(convert("subagent_start"), [{
            "type": "subagent.started", "data": {"agent_id": "a9e6245786c48fae4", "agent_type": "Explore"}}])
        self.assertEqual(convert("subagent_stop")[0]["type"], "subagent.finished")
        [inside] = convert("subagent_pre_tool_use_bash")
        self.assertEqual(claude_code.session_of(fixture("subagent_pre_tool_use_bash"))["agent_id"], "a9e6245786c48fae4")
        self.assertEqual(inside["type"], "tool.started")

    def test_unsafe_agent_id_dropped(self):
        payload = dict(fixture("subagent_pre_tool_use_bash"), agent_id="../../etc/passwd " + "A" * 300)
        self.assertIsNone(claude_code.session_of(payload)["agent_id"])

    def test_agent_id_trailing_newline_dropped(self):
        payload = dict(fixture("subagent_pre_tool_use_bash"), agent_id="abc\n")
        self.assertIsNone(claude_code.session_of(payload)["agent_id"])

    def test_enum_and_id_fields_checked(self):
        start = dict(fixture("session_start"), source="startup; rm -rf /", model="x" * 500)
        [item] = claude_code.convert(start)
        self.assertNotIn("source", {k for k, v in item["data"].items() if v is not None})
        self.assertIsNone(item["data"]["model"])
        self.assertIsNone(claude_code.session_of({"session_id": "../../etc"}))
        failed = dict(fixture("stop_failure"), error="rate_limit\nInjected")
        self.assertIsNone(claude_code.convert(failed)[0]["data"]["error"])

    def test_missing_session_or_garbage(self):
        self.assertEqual(claude_code.convert({"hook_event_name": "Stop"}), [])
        self.assertEqual(claude_code.convert({"session_id": "x"}), [])
        self.assertEqual(claude_code.convert({"session_id": "x", "hook_event_name": "PreToolUse"}), [])


if __name__ == "__main__":
    unittest.main()
