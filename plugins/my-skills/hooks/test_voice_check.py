#!/usr/bin/env python3
"""Tests that voice_check.py sees artifact database writes. Run: python3 test_voice_check.py

The wiring and shape tests run anywhere. The lint tests need Vale and skip without it.
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import artifact_db, voice_check

HOOK = os.path.join(HERE, "voice_check.py")
VALE = shutil.which(os.environ.get("VALE_BIN", "vale"))
P = "mcp__claude-artifacts__"
BAD = {"why": "Sales doubled, let that sink in."}   # a sample phrase from HouseVoice/AITells.yml


class Wiring(unittest.TestCase):
    def test_hooks_json_runs_the_voice_check_on_every_write_tool(self):
        with open(os.path.join(HERE, "hooks.json")) as f:
            groups = json.load(f)["hooks"]["PostToolUse"]
        matchers = [g["matcher"] for g in groups if any("voice_check.py" in h["command"] for h in g["hooks"])]
        for tool in ("ArtifactData", P + "db_write", P + "db_write_files", P + "db_str_replace", "mcp__Another_Name__db_write"):
            self.assertTrue(any(re.fullmatch(m, tool) for m in matchers), f"voice_check.py never runs on {tool}")

    def test_new_calls_take_the_old_shape(self):
        out = artifact_db.normalize(P + "db_write", {"slug": "s", "ops": [{"op": "merge", "path": "plan/current", "data": BAD}]})
        self.assertEqual(out["writes"], [{"op": "update", "collection": "plan", "doc_id": "current", "data": BAD}])
        out = artifact_db.normalize(P + "db_write_files", {"slug": "s", "files": [{"op": "set", "path": "a/b", "file_path": "/x"}]})
        self.assertEqual(out["writes"], [{"op": "set", "collection": "a", "doc_id": "b", "file_path": "/x"}])
        old = {"action": "set", "collection": "a", "doc_id": "b", "data": BAD}
        self.assertEqual(artifact_db.normalize("ArtifactData", old), old)
        for name in (P + "db_get", P + "publish_files", "Write"):
            self.assertIsNone(artifact_db.normalize(name, {"slug": "s"}))
        self.assertIsNotNone(artifact_db.normalize("mcp__Another_Name__db_write", {"slug": "s", "ops": []}))

    def test_forward_note_is_read_and_session_messages_are_not(self):
        self.assertEqual(list(voice_check.email_bodies("mcp__mail__forward", {"forwardText": "See below"})), ["See below"])
        self.assertEqual(list(voice_check.email_bodies("mcp__ccd_session_mgmt__send_message", {"message": "Hi"})), [])

    def test_composio_reply_and_forward_text_is_read(self):
        for slug, key in (("GMAIL_REPLY_TO_THREAD", "message_body"), ("GMAIL_FORWARD_MESSAGE", "additional_text")):
            call = {"tools": [{"tool_slug": slug, "arguments": {key: "Hi"}}]}
            self.assertEqual(list(voice_check.email_bodies("mcp__x__COMPOSIO_MULTI_EXECUTE_TOOL", call)), ["Hi"])


@unittest.skipUnless(VALE, "Vale not installed")
class Lint(unittest.TestCase):
    def run_hook(self, tool, tool_input):
        event = {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": tool_input}
        return subprocess.run([sys.executable, HOOK], input=json.dumps(event), capture_output=True, text=True, timeout=60).stdout

    def test_writes_are_linted_and_reads_are_not(self):
        blocked = '"decision": "block"'
        out = self.run_hook(P + "db_write", {"slug": "s", "ops": [{"op": "set", "path": "plan/current", "data": BAD}]})
        self.assertIn(blocked, out)
        self.assertIn("plan/current", out)
        self.assertIn(blocked, self.run_hook(P + "db_str_replace", {"slug": "s", "path": "plan/current", "field": "why",
                                                                    "old_str": "x", "new_str": BAD["why"]}))
        self.assertIn(blocked, self.run_hook("ArtifactData", {"action": "set", "collection": "plan", "doc_id": "current", "data": BAD}))
        self.assertEqual(self.run_hook(P + "db_get", {"slug": "s", "path": "plan/current"}).strip(), "")

    def test_a_write_from_a_file_is_linted(self):
        d = tempfile.mkdtemp(prefix=".voice-check-test-", dir=os.path.expanduser("~"))
        try:
            path = os.path.join(d, "plan.json")
            with open(path, "w") as f:
                json.dump(BAD, f)
            out = self.run_hook(P + "db_write_files", {"slug": "s", "files": [{"op": "set", "path": "plan/current", "file_path": path}]})
            self.assertIn('"decision": "block"', out)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main(verbosity=2)
