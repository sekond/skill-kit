---
name: dev
description: "Run any development request through the autonomous build from any homeserver session — a feature, an improvement, a fix or an extension of an existing app under ~/repos, or a new app. Finds the repo, prepares it for the build the first time, maps the code the request touches, then runs the repo's /build (which sizes it: small, feature or big) up to the owner's go. Use when the user says \"/dev\", \"change X in <app>\", \"add Y to <app>\", \"fix Z in <app>\"."
argument-hint: "<repo> <the request, in a sentence or two>"
disable-model-invocation: true
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - Grep
  - Glob
  - Skill
  - Agent
---

# Dev: $ARGUMENTS

The first word of `$ARGUMENTS` is the repository (a folder under `~/repos`, which is also
`sekond/<repo>`); the rest is the request. Everything runs from this session, whatever repo
it was started in: prefix every command with `cd ~/repos/<repo> &&`. The owner says one
word in this whole flow, `go`, at the `/build` gate.

## 0. Which repository

```bash
ls ~/repos | grep -ix -- '<repo>' || gh repo view sekond/<repo> --json name -q .name 2>/dev/null
```

Use the folder's real case from then on (`Wattlas`, not `wattlas`): the build's service is
named after it.

- Neither exists: the request is a new app. Say so in one line and follow the `new-app`
  skill of this plugin with the same arguments (`cat` its SKILL.md and follow it). Stop here.
- Only on GitHub: `cd ~/repos && gh repo clone sekond/<repo>`.
- No first word that names a repo (the user wrote only a request): list
  `ls ~/repos` and pick the one the request is about; if two fit, ask which in one question.

Then bring it up to date, without touching work in progress:

```bash
cd ~/repos/<repo> && git status --short && git switch main && git pull --rebase
```

Uncommitted changes or another branch checked out: stop and say what is there. Never stash
or discard someone's work.

## 1. Ready for the build?

```bash
cd ~/repos/<repo>
test -f .ship-kit.yml && echo kit
python3 -c "import yaml,sys; c=yaml.safe_load(open('.ship-kit.yml')); b=c.get('build') or {}; print('areas', len(c.get('area_labels') or []), 'build', bool(b), 'verify', bool(b.get('verify_main')), 'try_it', bool(b.get('try_it')))"
test -f scripts/build.py && echo dispatcher
python3 ~/repos/ship-kit/sync.py --check . ; echo "sync exit $?"
```

Ready means: `.ship-kit.yml` with three to five `area_labels`, a `build:` block with
`verify_main` and `try_it`, `scripts/build.py` present, and no drift. If anything is missing,
prepare the repository first — this happens once per repository:

- **No `.ship-kit.yml` at all:** read the code to find the stack, how it installs, runs and is
  tested, and whether pushes to `main` deploy. Write `.ship-kit.yml` as the `new-app` skill
  describes (project, repo, notes file, `verify_command`, `draft_prs: true`, `extra_allow`), and
  a short `CLAUDE.md` if there is none.
- **Areas:** three to five nouns that partition this codebase, from its directory layout
  (`api`, `web`, `data`, `repo` is the common shape). Keep existing area labels if the repo has
  them.
- **`build:` block:** `workers` (number of areas, capped at 3), `verify_main` (the test
  command that must stay green on `main`), `try_it` (the exact commands to run the app and
  where to look, quoted in YAML), and `council: {spec: true, risky_merge: true, risky_paths: [...],
  url: http://100.114.85.108:3020}` with risky paths from this codebase (migrations, auth,
  anything that deletes data).
- If pushes to `main` deploy without `/ship`, say so in the gate: the build refuses to run
  until it is gated on `VERSION` or `build.allow_main_deploy: true` is set by the owner.

```bash
cd ~/repos/<repo> && python3 ~/repos/ship-kit/sync.py . && python3 scripts/sync_labels.py
git switch -c chore/build-ready && git add -A && git commit -m "[chore] prepare for the autonomous build (ship-kit $(cat ~/repos/ship-kit/VERSION))"
git push -u origin chore/build-ready
gh pr create --fill --label chore,no-changelog,no-issue
```

Run `verify_main` once on `main` now. If it is red before any change, that is the first
thing the build has to fix: say so in the gate and make it the first issue.

The preparation PR is merged at the gate together with the PRD (`go` covers both); name it
there.

## Push to the phone, once per machine

Parks, pauses and finished milestones should reach the owner's phone, not wait until they look.
If `~/.config/claude-build/notify_url` does not exist, set it up now, in the same turn as the
rest (it is one line, not a question about the build):

```bash
test -s ~/.config/claude-build/notify_url && echo "push configured" || {
  T="claude-build-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')"
  mkdir -p ~/.config/claude-build && echo "https://ntfy.sh/$T" > ~/.config/claude-build/notify_url
  echo "new topic: $T"; }
```

When a new topic was made, tell the owner in the gate: install the **ntfy** app, subscribe to
that topic (it is the password: anyone who knows it reads the pushes), then
`python3 scripts/build.py notify-test` in the repository sends a test push.

## 2. Map the code the request touches

Before any question to the owner, an `Explore` agent maps, read-only: the modules, routes,
templates, tables and tests the request touches; how the feature works today; which tests
cover it. Ask for file paths and a few lines per finding, not file dumps. Keep the map: the
PRD's **Current behaviour** and the issues' `Files:` lines come from it.

## 3. Run the repo's /build

The orchestrator skill is in the repository, not loaded in this session. Load it as text and
follow it to the letter, with the repository as working directory:

```bash
cat ~/repos/<repo>/.claude/skills/build/SKILL.md
```

Its step ½ sizes the request (small, feature or big) — you have the code map already. Grill
only what the code cannot answer (`/grill-me` for anything the owner must decide). Then PRD,
milestones, issues, the council at the gate when it applies, and the gate itself, exactly as
that skill says, plus one line for the preparation PR if step 1 made one. Wait for `go`.

On `go`: merge the preparation PR first (if any), then the PRD PR, then
`cd ~/repos/<repo> && python3 scripts/build.py start '<m1>' …`. If a build is already running
in that repository, `start` queues the new milestones after it; say so.

## 4. Report

Three lines: what was planned (size and milestones), the milestones page
`https://github.com/sekond/<repo>/milestones`, and how to follow it
(`cd ~/repos/<repo> && python3 scripts/build.py watch`, or `/sekond-code:build-monitor status`). Then stop;
the dispatcher owns the rest.
