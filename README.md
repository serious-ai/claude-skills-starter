# Claude skills starter

One GitHub repo for every Claude skill you write. Claude Code, claude.ai and Cowork all install from it and update themselves whenever a change lands on `main`, so there are no more `.skill` uploads and no more copies drifting apart.

Built by [Serious AI](https://seriousai.partners) from the setup we run ourselves: 63 skills in six plugins, one repo. On the day we consolidated, twelve of our skills had edits that had never reached claude.ai, and nothing showed it until we compared every copy. This template is the setup, minus our skills.

## The easy way: let Claude set it up

Open Claude Code in a terminal and paste:

```
Set up my Claude skills repo from github.com/serious-ai/claude-skills-starter. Read its SETUP.md first and follow it step by step.
```

Claude checks your tools, makes your own private copy, brings in the skills you already have, and saves them to GitHub. For the two steps it isn't allowed to do itself (installing plugins into Claude Code, and the clicks in the desktop app), it gives you the exact command or click, one at a time. Plan on roughly an hour, most of it gathering the skills you already have.

The rest of this page is the manual route and the reference.

## What you get

- **A plugin marketplace skeleton:** `.claude-plugin/marketplace.json` and one plugin, `plugins/my-skills/`, with two working example skills:
  - `house-voice`: a writing voice, with its mechanical rules enforced by a check rather than remembered
  - `build-check`: search for an existing tool before building a new one
- **Versions that bump themselves.** Installed plugins only update when the version moves. The pre-commit hook raises the patch version of every plugin that changed and validates the manifests.
- **Every commit reaches every surface.** claude.ai and Cowork re-sync a marketplace only when a pull request merges into `main`, never on a plain push. The post-commit hook pushes each commit to its own `sync/` branch, opens a pull request and merges it, in the background.
- **Rules that hold every run.** The `house-voice` skill ships a [Vale](https://vale.sh) style (a free, open-source prose linter). A hook in the plugin blocks outbound email drafts that break the rules, and flags them in files and Notion pages.
- **Skills that fire when they should.** A skill's description only fires when the model happens to match it. `hooks/nudges.json` maps prompt patterns to the skill that should run, and holds the first new 80+ line code file of each session until `build-check` has run. Both gates look for the skill load in the session transcript, and a Claude Projects thread has no transcript file on disk, so `hooks/session_state.py` records each Skill load by session and the gates read that instead.
- **Python that survives Homebrew upgrades.** Homebrew moves `python3` to a new version with none of your packages, and can leave broken package folders that make `pip` fail. `hooks/python_deps_check.py` runs at every session start, installs anything in `hooks/python_deps.json` that won't import, and repairs those folders. It stays silent when nothing is missing.
- **A warning when the desktop app falls behind.** `hooks/desktop_sync_check.py` compares the desktop app's synced copy of your plugins with `main` at every session start, and speaks up once a plugin has trailed it for more than a day (macOS, with the repo cloned at `~/Developer/<repo name>`).
- **End-of-turn auto-sync.** `scripts/autosync.sh` commits and pushes any uncommitted change after every Claude turn, for this repo and for your scheduled routines if you put them in git too.

## Quick start

1. **Use this template** (the green button on GitHub) to make your own copy. Keep it private if your skills hold anything you wouldn't publish.
2. Clone it, then turn on the git hooks: `git config core.hooksPath .githooks`. The post-commit hook uses the GitHub CLI, so install it and sign in once: `brew install gh`, then `gh auth login`.
3. Rename `my-skills` in `.claude-plugin/marketplace.json` and `plugins/my-skills/.claude-plugin/plugin.json` to your own name, and put your skills in `plugins/my-skills/skills/<skill-name>/SKILL.md`. Add more plugins as folders under `plugins/` to group skills you'll want to switch off together.
4. Install Vale for the voice check: `brew install vale` (or see vale.sh for other platforms). Edit the rules in `plugins/my-skills/skills/house-voice/vale/styles/HouseVoice/`.
5. Validate and commit: `claude plugin validate .` and `claude plugin validate plugins/my-skills`, then commit on `main`. The hooks bump the version and land the commit through a merged pull request. If `git status -sb` ever shows "ahead" or "behind", read `.git/last-push.log`.
6. **Claude Code:** `claude plugin marketplace add <you>/<repo>`, then `claude plugin install my-skills@my-skills`. Turn on auto-update with `/plugin`, Marketplaces, your marketplace, Enable auto-update (interactive terminal).
7. **claude.ai, desktop chat and Cowork:** in the desktop app, open a **Chat** conversation (not the Code tab), then Customize, Plugins, Add marketplace, `<you>/<repo>`. Connect GitHub if the repo is private. Then open **Discover** and install your plugins.
8. **Clean up:** delete your old uploaded copies under Customize, Skills, "Created by you", and any local copies in `~/.claude/skills`. Install first, delete second.
9. **Optional auto-sync:** add `scripts/autosync.sh` as a Claude Code Stop hook (instructions at the top of the script).

## Adding a skill someone sent you

Once your skills live here, **a skill only enters through the repo.** Clicking "install" on a downloaded skill in the Claude desktop app creates an upload on your account that runs alongside the plugin copy, so every skill shows twice until you delete one.

1. **Read every file first.** A skill is instructions plus sometimes scripts. A downloaded one can carry commands or prompt instructions you didn't ask for. If it runs code, sends data anywhere or tells the model to ignore its rules, find out why before it goes in. (Asking Claude Code to "add this skill and review it first" works well.)
2. **Keep its license** and add a `SOURCE.md` with where it came from, the version or commit, and the date.
3. **Drop the folder into** `plugins/<plugin>/skills/<skill-name>/`, in the plugin whose people use it. A big third-party library gets its own plugin so it can be switched off.
4. **Validate and commit.** The version bumps itself, the merge happens on its own, and every surface picks it up on its next sync.

A skill built in a claude.ai chat lands as an upload too. Copy it into the repo the same way, then delete the upload once the plugin version shows up.

## For a team or company

[`teams/`](teams/) has the same setup for Claude Team and Enterprise: one company repo, a plugin per team, separate repos for skills only one team may see, required reviewers per team folder, and how admins roll it out.

## The traps, and the fix for each

1. **Installs don't update unless the version moves.** The pre-commit hook bumps it for you.
2. **A `github` marketplace source clones over SSH.** With no SSH key for GitHub, installing a plugin from another repo fails with a host-key error. Use `{"source": "url", "url": "https://github.com/owner/repo.git"}`.
3. **The Code tab's Customize screen is your local Claude Code, not your account.** Adding the marketplace there errors if the CLI already has it. Add it from a Chat conversation.
4. **Adding a marketplace installs nothing.** Its plugins wait under Discover. The "Yours" tab only lists installed plugins, so it looks empty.
5. **Skills get a plugin prefix** (`my-skills:house-voice`). Anything that names a skill by its bare name needs a look.
6. **Hooks only run in Claude Code.** claude.ai and Cowork load the same skills without the enforcement.
7. **A folder in `~/.claude/skills` that contains `.claude-plugin/plugin.json` becomes a local plugin.** Remove local copies once the marketplace install works, or skills show twice.
8. **Claude Code's safety check stops Claude from rewiring its own skill folders and settings.** Run the install commands yourself.
9. **Old uploads keep running alongside the plugins** until you delete them.
10. **Every installed skill's description loads on every turn.** Keep a large third-party library in its own plugin so you can switch it off.
11. **claude.ai and Cowork only re-sync when a pull request merges into `main`.** A direct push never reaches them. We found it after eight direct pushes left the desktop app two days behind. The post-commit hook lands every commit through a merged pull request, so never push straight to `main`.

## When the desktop copy lags

The desktop app's Code tab sessions and scheduled routines don't load plugins from Claude Code's cache. They load the copy claude.ai's account marketplace hands the app, mirrored into `~/Library/Application Support/Claude/local-agent-mode-sessions/<account>/<org>/rpm/plugin_<id>/`, with `manifest.json` beside it. `desktop_sync_check.py` compares that copy with `origin/main` in your clone. It looks for the clone at `~/Developer/<repo name>`, so change `CLONES` at the top of the script if yours lives elsewhere.

**Normal lag is under an hour.** In our logs claude.ai took a merged pull request within seconds. The app syncs every 20 minutes, but only the hourly full pass checks installed plugins for updates. The other passes log that they kept your plugins without checking them.

**To diagnose a real lag,** read the app's log:

```
grep RemotePluginManager ~/Library/Logs/Claude/main.log | tail -40
```

- A full pass (`tick sync upgrading to full pass`) that logs `Refreshed 1 stale user-installed plugin(s) (remote_newer)` and `Sync complete: 1 downloaded` caught up. It still logs `Delta: 0 to download`, which counts new plugins, not updates.
- `Sync failed: net::ERR_NETWORK_CHANGED` means the Mac slept or changed networks. The next full pass catches up on its own.
- A full pass ending `Sync complete: 0 downloaded` while `main` has been ahead for over an hour means claude.ai never took the merge. The rpm `manifest.json` confirms it: the plugin's `updatedAt` is older than the merge. Check that the merge moved the plugin's `version` (CI enforces this on pull requests), that `claude plugin validate plugins/<name>` passes, and that the plugin has no top-level `bin/` folder and stays under 5,000 files and 200 MB, since claude.ai rejects a plugin that breaks one of these and keeps serving its last good version. Then open the Claude app, Customize, Plugins, your marketplace, and press Check for updates. The Claude GitHub App needs its webhook permission approved for merges to reach claude.ai at all.

## Layout

```
.claude-plugin/marketplace.json      the marketplace: lists your plugins
.githooks/pre-commit                 bumps changed plugins' versions, validates
.githooks/post-commit                lands each commit on main through a merged pull request
scripts/autosync.sh                  optional Stop hook: commit and push after every Claude turn
plugins/my-skills/
  .claude-plugin/plugin.json         name, version, description
  hooks/hooks.json                   wires the hooks below into Claude Code
  hooks/voice_check.py               runs the Vale rules on email drafts, files and Notion writes
  hooks/composio_call.py             reads a Composio call in any form, refuses one it can't read
  hooks/nudges.py + nudges.json      prompt patterns that name the skill to run
  hooks/python_deps_check.py         reinstalls the Python packages your hooks and scripts need
  hooks/desktop_sync_check.py        warns when the desktop app's copy of a plugin trails main
  hooks/session_state.py             records Skill loads so the gates work with no transcript file
  skills/house-voice/                example skill, with vale/ rules
  skills/build-check/                example skill
```

## License

MIT. Use it, change it, ship it. If it saves you an afternoon, [tell us](https://seriousai.partners).
