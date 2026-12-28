#!/usr/bin/env python3
"""Tests for composio_call.py and the voice check's use of it. Run: python3 test_composio_call.py"""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from composio_call import read, tools_of

CALL = [{"tool_slug": "GMAIL_CREATE_EMAIL_DRAFT", "arguments": {"body": "https://claude.ai/artifact/x"}}]


def run(hook, tool_input):
    e = {"hook_event_name": "PreToolUse", "tool_name": "mcp__x__COMPOSIO_MULTI_EXECUTE_TOOL", "tool_input": tool_input}
    with tempfile.TemporaryDirectory() as home:   # the voice check keeps its state under HOME
        return subprocess.run([sys.executable, os.path.join(HERE, hook)], input=json.dumps(e),
                              capture_output=True, text=True, timeout=30, env=dict(os.environ, HOME=home))


class Reader(unittest.TestCase):
    FORMS = (CALL, json.dumps(CALL), [dict(CALL[0], arguments=json.dumps(CALL[0]["arguments"]))], [json.dumps(CALL[0])])

    def test_every_form_reads_the_same(self):
        for form in self.FORMS:
            self.assertEqual(read({"tools": form}), CALL, form)
            self.assertEqual(run("composio_call.py", {"tools": form}).returncode, 0)
        self.assertEqual(read({}), [])

    def test_an_unreadable_call_is_refused(self):
        for bad in ("[{broken", 5, ["X"], [{"tool_slug": "X", "arguments": "{broken"}]):
            self.assertEqual(run("composio_call.py", {"tools": bad}).returncode, 2, bad)
            self.assertEqual(tools_of({"tools": bad}), [], bad)

    def test_the_voice_check_holds_a_draft_in_every_form(self):
        # The body shows a bare artifact link, which always blocks, whichever way the call is written.
        for form in self.FORMS:
            self.assertEqual(run("voice_check.py", {"tools": form}).returncode, 2, form)

    def test_the_gate_is_wired(self):
        with open(os.path.join(HERE, "hooks.json"), encoding="utf-8") as f:
            groups = json.load(f)["hooks"]["PreToolUse"]
        self.assertTrue(any("COMPOSIO_MULTI_EXECUTE_TOOL" in g.get("matcher", "") and "composio_call.py" in h["command"]
                            for g in groups for h in g["hooks"]))


if __name__ == "__main__":
    unittest.main()
