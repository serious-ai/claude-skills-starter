#!/usr/bin/env python3
"""Tests for session_state.py and the skill gates that read it. Run: python3 test_session_state.py"""
import atexit, json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "session_state.py")
ROOT = tempfile.mkdtemp(prefix="session-state-test-")
atexit.register(shutil.rmtree, ROOT, True)
STATE = os.path.join(ROOT, "state")
os.environ["SESSION_STATE_DIR"] = STATE
# The gates keep their held-once markers under ~/.claude/hooks/state, so point HOME at the temp folder.
ENV = dict(os.environ, HOME=ROOT)
sys.path.insert(0, HERE)
import session_state  # noqa: E402


def run(script, event):
    return subprocess.run([sys.executable, os.path.join(HERE, script)], input=json.dumps(event), env=ENV,
                          capture_output=True, text=True, timeout=30)


def skill(session, name, tool="Skill"):
    return run("session_state.py", {"hook_event_name": "PostToolUse", "tool_name": tool,
                                    "session_id": session, "tool_input": {"skill": name}})


def prompt(session, text, event="UserPromptSubmit"):
    return run("session_state.py", {"hook_event_name": event, "session_id": session, "prompt": text})


class SessionState(unittest.TestCase):
    def test_skill_tool_loads_are_recorded_by_short_name(self):
        r = skill("k1", "my-skills:house-voice")
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        skill("k1", "my-skills:house-voice")
        skill("k1", "build-check")
        skill("k1", "other-skill", tool="Bash")
        self.assertEqual(session_state.load("k1")["skills"], ["house-voice", "build-check"])
        self.assertTrue(session_state.skill_seen("k1", "house-voice"))
        self.assertTrue(session_state.skill_seen("k1", "my-skills:build-check"))
        self.assertFalse(session_state.skill_seen("k1", "other-skill"))

    def test_slash_command_in_the_prompt_counts_as_a_load(self):
        prompt("k2", "<command-name>/my-skills:house-voice</command-name>"
                     "<relay><command-name>/my-skills:build-check</command-name></relay>"
                     "<pasted_content><command-name>/other</command-name></pasted_content>")
        self.assertEqual(session_state.load("k2")["skills"], ["house-voice"])

    def test_other_events_and_bad_ids_write_nothing(self):
        prompt("k3", "<command-name>/house-voice</command-name>", event="PreToolUse")
        self.assertEqual(session_state.load("k3"), {})
        prompt("../../etc/x", "<command-name>/house-voice</command-name>")
        self.assertFalse(os.path.exists(os.path.join(ROOT, "etc")))
        self.assertEqual(session_state.load(None), {})

    def test_bad_input_never_blocks(self):
        r = subprocess.run([sys.executable, HOOK], input="not json", env=ENV, capture_output=True,
                           text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_state_folder_is_private(self):
        skill("k4", "house-voice")
        self.assertEqual(os.stat(STATE).st_mode & 0o777, 0o700)


class GatesWithoutTranscript(unittest.TestCase):
    """A Claude Projects thread: no transcript file on disk, so the gates read session_state.py."""
    MISSING = os.path.join(ROOT, "missing.jsonl")

    def draft(self, session):
        return run("voice_check.py", {
            "hook_event_name": "PreToolUse", "tool_name": "mcp__x__COMPOSIO_MULTI_EXECUTE_TOOL",
            "session_id": session, "transcript_path": self.MISSING,
            "tool_input": {"tools": [{"tool_slug": "GMAIL_CREATE_EMAIL_DRAFT",
                                      "arguments": {"body": "<div>Hi there, a quick thought.</div>"}}]}})

    def new_code(self, session):
        return run("nudges.py", {
            "hook_event_name": "PreToolUse", "tool_name": "Write", "session_id": session,
            "transcript_path": self.MISSING,
            # nudges.py skips files under /tmp/, where Linux keeps temp folders, so name a path that never exists.
            "tool_input": {"file_path": "/nonexistent-session-state-test/new_tool.py", "content": "x = 1\n" * 100}})

    def test_voice_gate_passes_once_the_skill_loaded(self):
        skill("v1", "my-skills:house-voice")
        self.assertEqual(self.draft("v1").returncode, 0)

    def test_voice_gate_holds_without_the_skill(self):
        r = self.draft("v2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("house-voice", r.stderr)

    def test_new_code_gate_passes_once_the_skill_loaded(self):
        skill("n1", "my-skills:build-check")
        self.assertEqual(self.new_code("n1").returncode, 0)

    def test_new_code_gate_holds_without_the_skill(self):
        r = self.new_code("n2")
        self.assertEqual(r.returncode, 2)
        self.assertIn("build-check", r.stderr)


if __name__ == "__main__":
    unittest.main()
