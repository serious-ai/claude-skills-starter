#!/usr/bin/env python3
"""Run the house voice's mechanical rules (Vale, HouseVoice style) on text Claude writes.

Wired by this plugin's hooks/hooks.json:
  PreToolUse  email draft/send tools (Composio Gmail, Gmail connector) -> exit 2 blocks until clean,
              and blocks a body that shows a bare claude.ai artifact URL (anchor text only)
  PostToolUse Write/Edit/MultiEdit on .md/.html/.txt, Notion page writes, artifact database writes
              -> reports hits back to Claude (ArtifactData: prose string values only, so copy a page
              renders from its data store gets checked too)
              (an Edit or MultiEdit on .html lints the whole landed file, so Vale's parser skips <style>/<script>)

The rules live with the voice skill (skills/house-voice/vale/ in this plugin). Judgment rules stay in the
skill's SKILL.md. Skips: email subjects, headings and code (Vale scopes), any text or file containing
"voice-check: off", and Vale's own <!-- vale off --> ... <!-- vale on --> blocks.
Never fails the caller: any internal error exits 0 silently.
"""
import json, os, re, subprocess, sys, tempfile

import artifact_db
from composio_call import tools_of

VOICE_SKILL = "house-voice"   # the skill whose vale/ folder holds the rules, and that must load before an email
VALE = os.environ.get("VALE_BIN", "vale")   # Vale on PATH, or set VALE_BIN
CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", VOICE_SKILL, "vale", ".vale.ini")
OFF = "voice-check: off"

EMAIL_SLUGS = {"GMAIL_CREATE_EMAIL_DRAFT", "GMAIL_UPDATE_DRAFT", "GMAIL_SEND_EMAIL",
               "GMAIL_REPLY_TO_THREAD", "GMAIL_SEND_DRAFT", "GMAIL_FORWARD_MESSAGE"}
BODY_KEYS = ("body", "html_body", "htmlBody", "text", "message", "content", "plain_text", "forwardText",
             "message_body", "additional_text")  # Composio GMAIL_REPLY_TO_THREAD and GMAIL_FORWARD_MESSAGE
PROSE_EXT = (".md", ".html", ".txt")
SKIP_PATHS = ("/node_modules/", "/.git/", "/private/tmp/", "/tmp/", "/vale/styles/")


STATE = os.path.expanduser("~/.claude/hooks/state")


def transcripts(data):
    """The session transcript, plus the subagent's own when the call comes from one.

    A subagent's Skill loads land in <session transcript minus .jsonl>/subagents/agent-<agent_id>.jsonl, while
    transcript_path still names the parent session's file, so a subagent that loaded the skill was still blocked.
    Claude Code sends agent_id only when the hook fires inside a subagent.
    """
    main = data.get("transcript_path") or ""
    out = [main]
    aid = os.path.basename(str(data.get("agent_id") or ""))
    if aid and main.endswith(".jsonl"):
        out.append(os.path.join(main[:-len(".jsonl")], "subagents", f"agent-{aid}.jsonl"))
    return out


def skill_loaded(transcript, skill, session_id=None):
    """True when any of the given transcripts (a path or a list of paths) records a load of the skill.

    A Claude Projects thread has no transcript file on disk, so when none of them exists the session's
    state file (session_state.py, filled by PostToolUse on the Skill tool) answers instead.
    """
    paths = transcript if isinstance(transcript, list) else [transcript]
    if session_id and not any(t and os.path.exists(t) for t in paths):
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import session_state
            return session_state.skill_seen(session_id, skill)
        except Exception:
            return False
    for t in paths:
        try:
            with open(t, encoding="utf-8", errors="ignore") as f:
                if any(skill in l and ('"Skill"' in l or "Base directory for this skill" in l) for l in f):
                    return True
        except (OSError, TypeError):
            continue
    return False


def voice_loaded(transcript, session_id=None):
    return skill_loaded(transcript, VOICE_SKILL, session_id)


# A claude.ai artifact link sits in anchor text, never as a bare URL the recipient sees. Share the artifact
# first so the recipient can open it. An <a href> to an artifact with ordinary anchor text passes.
ARTIFACT_LINK = re.compile(r"claude\.ai/(?:code/)?artifact/", re.I)
ANCHOR = re.compile(r"<a\b[^>]*>(.*?)</a\s*>", re.I | re.S)
TAG = re.compile(r"<[^>]*>")


def bare_artifact_link(body):
    """True when a claude.ai artifact URL shows as visible text: raw in the body, or as an anchor's own text."""
    if any(ARTIFACT_LINK.search(TAG.sub("", m.group(1))) for m in ANCHOR.finditer(body)):
        return True
    return bool(ARTIFACT_LINK.search(TAG.sub(" ", ANCHOR.sub(" ", body))))


def lint(text, ext):
    """Return (errors, warnings) as lists of 'line N: message' strings."""
    if not text or not text.strip() or OFF in text:
        return [], []
    with tempfile.NamedTemporaryFile("w", suffix=ext, delete=False) as f:
        f.write(text)
        path = f.name
    try:
        out = subprocess.run([VALE, "--config", CFG, "--output", "JSON", path],
                             capture_output=True, text=True, timeout=20).stdout
    finally:
        os.unlink(path)
    alerts = next(iter(json.loads(out or "{}").values()), [])
    errs, warns = [], []
    for a in alerts:
        (errs if a["Severity"] == "error" else warns).append(
            f"line {a['Line']}: \"{a['Match']}\" -> {a['Message']}")
    return errs, warns


def ext_for(text):
    return ".html" if re.search(r"<(p|div|br|ul|li|h\d)\b", text or "", re.I) else ".md"


def email_bodies(name, tool_input):
    """Yield body strings from an email-sending tool call (subjects are skipped on purpose)."""
    if name.endswith("COMPOSIO_MULTI_EXECUTE_TOOL"):
        for t in tools_of(tool_input):
            if t.get("tool_slug") in EMAIL_SLUGS:
                args = t.get("arguments", {})
                for k in BODY_KEYS:
                    if isinstance(args.get(k), str):
                        yield args[k]
    elif "claude-code-remote" in name or "ccd_session_mgmt" in name:
        return  # a message to another Claude session, not an email
    else:  # Gmail connector: create_draft, update_draft, reply, send_message, forward
        for k in BODY_KEYS:
            if isinstance(tool_input.get(k), str):
                yield tool_input[k]


def notion_texts(tool_input):
    for p in tool_input.get("pages", []) or []:
        if isinstance(p.get("content"), str):
            yield p["content"]
    for u in tool_input.get("content_updates", []) or []:
        if isinstance(u.get("new_str"), str):
            yield u["new_str"]
    for k in ("content", "new_str"):
        if isinstance(tool_input.get(k), str):
            yield tool_input[k]


def _prose(v, out):
    """Collect prose strings (a space, not a URL or path) from a JSON value."""
    if isinstance(v, str):
        if " " in v.strip() and not re.match(r"^(https?://|/|~/)", v.strip()):
            out.append(v)
    elif isinstance(v, dict):
        for x in v.values():
            _prose(x, out)
    elif isinstance(v, list):
        for x in v:
            _prose(x, out)


def _json_file(path):
    try:
        if path.endswith(".json") and os.path.getsize(path) < 5_000_000:
            return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return None


def artifactdata_texts(tool_input):
    """Prose from ArtifactData writes only: set, update, str_replace, and a batch's set/update entries."""
    action, out = tool_input.get("action"), []
    if action in ("set", "update", "str_replace"):
        entries = [tool_input]
    elif action == "batch":
        entries = [w for w in tool_input.get("writes", []) or [] if isinstance(w, dict) and w.get("op") in ("set", "update")]
    else:
        return []
    for w in entries:
        for k in ("data", "new_str"):
            if k in w:
                _prose(w[k], out)
        if isinstance(w.get("file_path"), str):
            _prose(_json_file(w["file_path"]), out)
    if any(OFF in t for t in out):
        return []
    return out


def file_texts(name, tool_input):
    path = tool_input.get("file_path", "")
    if not path.endswith(PROSE_EXT) or any(s in path for s in SKIP_PATHS) or path.endswith("MEMORY.md"):
        return path, []
    try:
        full = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        full = ""
    if OFF in full:
        return path, []
    if name == "Write":
        return path, [tool_input.get("content", "")]
    if path.endswith(".html"):  # a fragment loses its <style>/<script> context; the edit has landed, so lint the file
        return path, [full]
    if name == "Edit":
        return path, [tool_input.get("new_string", "")]
    return path, [e.get("new_string", "") for e in tool_input.get("edits", [])]


def report(errs, warns, where):
    lines = [f"Voice check ({where}), house voice rules:"]
    lines += [f"  ERROR {e}" for e in errs] + [f"  warn  {w}" for w in warns]
    return "\n".join(lines)


def main():
    data = json.load(sys.stdin)
    event, name, ti = data.get("hook_event_name"), data.get("tool_name", ""), data.get("tool_input", {})
    errs, warns = [], []

    if event == "PreToolUse":  # outbound email: voice skill loaded, then block until clean
        bodies = list(email_bodies(name, ti))
        if bodies and not voice_loaded(transcripts(data), data.get("session_id")):
            marker = os.path.join(STATE, f"voice-{data.get('session_id', 'x')}")
            if not os.path.exists(marker):
                os.makedirs(STATE, exist_ok=True)
                open(marker, "w").write("held")
                print("Voice gate: " + VOICE_SKILL + " has not loaded this session. Load it with the Skill tool, "
                      "apply its judgment rules to this email, then resend the same call.", file=sys.stderr)
                sys.exit(2)
        if any(bare_artifact_link(b) for b in bodies):
            print("Email gate: the body shows a bare claude.ai artifact URL. Embed it in anchor text "
                  "(<a href=\"...\">the walkthrough</a>), shared so the recipient can open it, or leave the link "
                  "out of a follow-up when an earlier email in the thread already carries it.", file=sys.stderr)
            sys.exit(2)
        for body in bodies:
            e, w = lint(body, ext_for(body))
            errs += e
            warns += w
        if errs:
            print(report(errs, warns, "email draft blocked") +
                  "\nFix these in the body and resend the same call. Subject lines are not checked. "
                  f"If the author explicitly wants the text as written, add the HTML comment <!-- {OFF} --> to the body.",
                  file=sys.stderr)
            sys.exit(2)
        sys.exit(0)

    if event == "PostToolUse":
        if "notion" in name:
            where = "Notion page"
            texts = list(notion_texts(ti))
            ext = ".md"
        elif artifact_db.normalize(name, ti) is not None:
            ti = artifact_db.normalize(name, ti)
            docs = [f"{w.get('collection')}/{w.get('doc_id')}" for w in [ti] + list(ti.get("writes", []) or [])
                    if isinstance(w, dict) and w.get("collection")]
            where = "ArtifactData " + (", ".join(docs)[:200] or "write")
            texts = ["\n\n".join(artifactdata_texts(ti))] if artifactdata_texts(ti) else []
            ext = ".md"
        else:
            where, texts = file_texts(name, ti)
            ext = os.path.splitext(where)[1] or ".md"
        for t in texts:
            e, w = lint(t, ext)
            errs += e
            warns += w
        if errs:
            print(json.dumps({"decision": "block", "reason": report(errs, warns, where) +
                              "\nFix the ERROR lines now (they already landed). Warnings are judgment calls."}))
        elif warns:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                              "additionalContext": report(errs, warns, where)}}))
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
