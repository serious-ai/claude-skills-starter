#!/usr/bin/env python3
"""SessionStart check: the Claude desktop app's synced copy of your plugins keeps up with main.

The desktop app (Code tab sessions and scheduled routines) does not load plugins from Claude Code's
cache. It loads the copy claude.ai's account marketplace hands it, mirrored into
~/Library/Application Support/Claude/local-agent-mode-sessions/<account>/<org>/rpm/, and it checks
that copy for updates only on its hourly full pass. When the copy falls behind, nothing says so:
those sessions keep running the old hooks and skills.

For every plugin the rpm manifest lists from an account marketplace whose repo is cloned at
~/Developer/<repo name>, this compares the synced plugin.json version with origin/main there. It
prints nothing while the two match, or while main moved past the synced version less than LAG_HOURS
ago (a merge usually reaches the desktop within about an hour). Past that it prints one line per
lagging plugin, which lands in the session's context. It reads the macOS app folder, so anywhere
else it stays silent.

Cloned your skills repo somewhere other than ~/Developer? Change CLONES below.

Env, for tests: DESKTOP_RPM_ROOT (the folder holding <account>/<org>/rpm), SKILLS_CLONES, SKILLS_REF,
DESKTOP_SYNC_LAG_HOURS, DESKTOP_SYNC_NOW (epoch seconds).
"""
import glob, json, os, subprocess, sys, time

RPM_ROOT = os.environ.get("DESKTOP_RPM_ROOT", os.path.expanduser(
    "~/Library/Application Support/Claude/local-agent-mode-sessions"))
CLONES = os.environ.get("SKILLS_CLONES", os.path.expanduser("~/Developer"))
REF = os.environ.get("SKILLS_REF", "origin/main")
LAG_HOURS = float(os.environ.get("DESKTOP_SYNC_LAG_HOURS", "24"))
NOW = float(os.environ.get("DESKTOP_SYNC_NOW", time.time()))


def git(repo, *args):
    r = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=20)
    return r.stdout if r.returncode == 0 else None


def version_at(repo, path, ref=REF):
    out = git(repo, "show", f"{ref}:{path}")
    return json.loads(out).get("version") if out else None


def moved_past(repo, path, old):
    """Epoch time of the newest commit on REF that added or removed `"version": "<old>"`.
    Once main is past `old`, that commit is the bump away from it. None if `old` never appeared."""
    out = git(repo, "log", REF, "--format=%ct", "-S", f'"version": "{old}"', "--", path)
    stamps = [int(s) for s in (out or "").split()]
    return max(stamps) if stamps else None


def synced_plugins():
    """(clone folder, name, synced version) for each plugin the desktop app holds from a repo cloned here."""
    for manifest in glob.glob(os.path.join(RPM_ROOT, "*", "*", "rpm", "manifest.json")):
        rpm = os.path.dirname(manifest)
        try:
            plugins = json.load(open(manifest)).get("plugins", [])
        except (OSError, ValueError):
            continue
        for p in plugins:
            if p.get("marketplaceKind") != "account_marketplace" or not p.get("marketplaceName") or "name" not in p:
                continue
            repo = os.path.join(CLONES, p["marketplaceName"])
            if not os.path.isdir(os.path.join(repo, ".git")):
                continue
            try:
                pj = os.path.join(rpm, p["id"], ".claude-plugin", "plugin.json")
                yield repo, p["name"], json.load(open(pj)).get("version")
            except (OSError, ValueError, KeyError):
                yield repo, p["name"], None


def lagging():
    out = []
    for repo, name, synced in synced_plugins():
        path = f"plugins/{name}/.claude-plugin/plugin.json"
        head = version_at(repo, path)
        if head is None or synced == head:
            continue  # not a plugin in this repo, or current
        since = moved_past(repo, path, synced) if synced else None
        hours = (NOW - since) / 3600 if since else None
        if hours is not None and hours < LAG_HOURS:
            continue
        age = f"main moved past it {hours:.0f} hours ago" if hours is not None else \
              "that version is not in main's history"
        out.append(f"{name} is {synced or 'unreadable'} in the desktop app but {head} on main in {repo} ({age})")
    return out


def main():
    if not os.path.isdir(RPM_ROOT):
        return 0
    lag = lagging()
    if lag:
        print("Desktop plugin sync is behind: " + "; ".join(lag) + ". Desktop sessions and routines run "
              "the old hooks and skills until claude.ai's account marketplace takes main. Fix it in this "
              "session with the section 'When the desktop copy lags' in that repo's README, then say it "
              "lagged and what fixed it.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # never block a session start
        print(f"Desktop plugin sync: the check itself failed ({e}).")
        sys.exit(0)
