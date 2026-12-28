#!/usr/bin/env python3
"""The one reader for a Composio multi-execute call, and the gate for a call it can't read.

Hooks import tools_of() in place of reading tool_input["tools"] themselves. Wired in hooks.json,
PreToolUse, matcher mcp__.*__COMPOSIO_MULTI_EXECUTE_TOOL, it also refuses a call whose tool list
can't be read.

Why: a call can carry its tool list, or a tool's arguments, as JSON text ("[{...}]" in place of
[{...}]), and Composio runs it. A hook that walks the text as if it were a list hits an error and
lets the call through unchecked.
Any internal error exits 0, like the other hooks.
"""
import json, sys


def _parse(v):
    """v, with JSON text decoded. Text can be encoded twice, so look twice."""
    for _ in range(2):
        if isinstance(v, str):
            v = json.loads(v, strict=False) if v.strip() else None
    return v


def read(tool_input):
    """The call's tools as a list of dicts, each with "arguments" (and "input", if given) as a dict.
    Raises ValueError when the call can't be read that way."""
    tools = _parse((tool_input or {}).get("tools"))
    if tools is None:
        return []
    if not isinstance(tools, list):
        raise ValueError("tools is not a list")
    out = []
    for t in tools:
        t = _parse(t)
        if not isinstance(t, dict):
            raise ValueError("a tool is not an object")
        t = dict(t, arguments=_parse(t.get("arguments")) or {})
        if "input" in t:
            t["input"] = _parse(t["input"]) or {}
        if not isinstance(t["arguments"], dict) or not isinstance(t.get("input", {}), dict):
            raise ValueError("a tool's arguments are not an object")
        out.append(t)
    return out


def tools_of(tool_input):
    """read(), or [] for a call that can't be read. The gate below refuses that call, and an old one
    in a transcript is skipped, so it never switches off the hook reading it."""
    try:
        return read(tool_input)
    except (ValueError, AttributeError, RecursionError):
        return []


def main():
    data = json.load(sys.stdin)
    if data.get("hook_event_name") != "PreToolUse" or \
            not data.get("tool_name", "").endswith("COMPOSIO_MULTI_EXECUTE_TOOL"):
        return 0
    try:
        read(data.get("tool_input"))
    except (ValueError, AttributeError, RecursionError) as e:
        print(f"Composio call gate: the email checks can't read this call ({e}). Resend it "
              'with tools as a plain JSON list of {"tool_slug": ..., "arguments": {...}} objects.', file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
