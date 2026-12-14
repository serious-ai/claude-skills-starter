#!/usr/bin/env python3
"""Which skills a session has loaded, for gates that would otherwise read its transcript.

Wired in hooks.json: UserPromptSubmit (no matcher) and PostToolUse (matcher Skill). Imported by
voice_check.py and nudges.py.

Why: voice_check.py's email gate and nudges.py's new-code gate look for a Skill load in the session
transcript. A Claude Projects thread runs in a cloud container with no transcript file on disk, so
those gates never saw a load and held every draft even after the skill ran. Every hook does get the
session_id, so this hook keeps a small JSON file per session in a private temp folder (mode 700,
written atomically) listing each skill's short name, plugin prefix dropped:
  PostToolUse on the Skill tool   records tool_input.skill
  UserPromptSubmit                records a slash command in the prompt (<command-name>/name</command-name>),
                                  skipping text other sessions, routines or pastes wrote
skill_seen() is what the gates read, and only when the transcript file doesn't exist, so a session
on your own computer is unchanged. The files are small and are left for the system to clear with
its temp folder.

Never blocks: every path exits 0. Test override: SESSION_STATE_DIR (folder for the files).
"""
import json, os, re, sys, tempfile

STATE = (os.environ.get("SESSION_STATE_DIR")
         or os.path.join(tempfile.gettempdir(), f"claude-session-state-{getattr(os, 'getuid', lambda: 0)()}"))
# Text that isn't the user's own prompt: what other sessions, routines or pastes wrote.
NOT_PROMPT = re.compile(r"<(system-reminder|pasted_content|relay|coordinator-relay|scheduled-task|"
                        r"project_claude_message)\b[^>]*>.*?</\1\s*>", re.S)
COMMAND = re.compile(r"<command-name>/?([\w:.-]+)</command-name>")


def _path(session_id):
    sid = re.sub(r"[^\w-]", "", str(session_id or ""))
    return os.path.join(STATE, f"session-{sid}.json") if sid else None


def load(session_id):
    try:
        with open(_path(session_id), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, TypeError, ValueError):
        return {}


def save(session_id, **changes):
    p = _path(session_id)
    if not p:
        return
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    d = load(session_id)
    d.update(changes)
    fd, tmp = tempfile.mkstemp(dir=STATE, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, p)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def short_skill(name):
    """`my-skills:house-voice` -> `house-voice`."""
    return str(name or "").strip().lstrip("/").split(":")[-1]


def record_skill(session_id, name):
    name = short_skill(name)
    if not name or not session_id:
        return
    known = load(session_id).get("skills") or []
    if name not in known:
        save(session_id, skills=known + [name])


def skill_seen(session_id, name):
    """True when this session's state records a load of the skill (any plugin prefix)."""
    return short_skill(name) in (load(session_id).get("skills") or [])


def main():
    event = json.load(sys.stdin)
    sid = event.get("session_id")
    if not sid:
        return
    if event.get("hook_event_name") == "PostToolUse" and event.get("tool_name") == "Skill":
        record_skill(sid, (event.get("tool_input") or {}).get("skill"))
    elif event.get("hook_event_name") == "UserPromptSubmit":
        for name in COMMAND.findall(NOT_PROMPT.sub("", event.get("prompt") or "")):
            record_skill(sid, name)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
