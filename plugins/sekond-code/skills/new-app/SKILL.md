---
name: new-app
description: Start a new application from one sentence — create the sekond/<name> repo with ship-kit, give it a Remote Control session, then run the autonomous build (/build) for its first milestone in this same session. Use from the homeserver "server" session when the user says "new app", "neues Projekt", "start a repo for …" or names an app that has no repo yet.
argument-hint: "<name> <what the app is, in one or two sentences>"
disable-model-invocation: true
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - Grep
  - Glob
  - Skill
---

# New app: $ARGUMENTS

The first word of `$ARGUMENTS` is the repo name (lowercase, hyphens); the rest is the idea.
Everything below runs from this session, whatever repo it was started in. The user says one
word in this whole flow, `go`, inside the `/build` gate at the end.

## 0. Preconditions

```bash
ls ~/repos/ship-kit/sync.py ~/claude-config/bin/rc-up.sh   # the kit and the session keeper
gh repo view sekond/<name> >/dev/null 2>&1 && echo EXISTS   # must NOT print EXISTS
```

If the repo exists, this is not a new app: follow the `dev` skill of this plugin instead
(`/dev <name> <request>`), which prepares an existing repo and runs its build.

## 1. Grill the idea first

Run `/grill-me` on the idea. Keep going until the frontier is empty. Two outputs you must
have at the end, because the repo files depend on them:

- the **stack** (language, framework, storage, how it runs locally, how it is tested, whether
  and where it deploys), and
- the **areas**: three to five nouns that partition the codebase (`api`, `web`, `data`,
  `repo` is the common shape). One area label per issue is what gives the build its
  parallelism; propose them yourself, confirm in one question.

## 2. Create the repository with the kit

```bash
cd ~/repos && gh repo create sekond/<name> --private --clone -d "<one line>"
cd ~/repos/<name>
```

Write, in this order:

- `.ship-kit.yml` — `project`, `repo: sekond/<name>`, `notes_file: CHANGELOG.md`,
  `verify_command: <the test command>`, `draft_prs: true`, `area_labels` (name, color,
  description; one per area), `extra_allow` (the test runner, the dev server, the package
  installer), and
  ```yaml
  build:
    workers: <number of areas, capped at 3>
    verify_main: <the test command>
    start: autostart
  ```
  `start: autostart` is what makes the build start by itself: the build user's timer clones
  every `sekond` repository that sets it (sekond/server#7) within 5 minutes of its push to
  `main`, and starts the milestones once the confirmed build contract is merged. Never run
  `build.py start` from this session: the owner's user is privileged and `start` refuses it.
  Only when the stack deploys on push to `main` without `/ship`: say so and ask whether to
  gate the deploy on `VERSION` (recommended) or set `build.allow_main_deploy: true`.
- `CLAUDE.md` — five to ten lines: stack, how to install, run and test, one or two rules the
  grilling produced (e.g. "tests never touch the real database"). The kit appends its own
  block below; do not write an `## Agent skills` section yourself.
- `CHANGELOG.md` with `# Changelog` and `## [Unreleased]`; `VERSION` containing `0.0.0`.
- `.gitignore` for the stack, `README.md` with the one-line description.

Then:

```bash
python3 ~/repos/ship-kit/sync.py .
git add -A && git commit -m "[chore] adopt ship-kit $(cat ~/repos/ship-kit/VERSION)" && git push -u origin main
python3 scripts/sync_labels.py
~/claude-config/bin/rc-up.sh        # the new repo gets its Remote Control session now, not in 5 min
```

Report the repo URL and that the session `<name>` exists in the app. Do not stop here.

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

## 3. Plan the roadmap and build it, from here

The orchestrator skill now exists in the new repo but is not loaded in this session. Load
it as text and follow it to the letter, with the new repo as the working directory:

```bash
cat ~/repos/<name>/.claude/skills/build/SKILL.md
```

Run its steps with `cd ~/repos/<name> &&` in front of every command. The grilling is done,
so its step 1 reduces to writing `docs/prd/v1.md` from this conversation (`/to-spec` if
installed). Cut the roadmap into milestones as it says — for a new application usually
three to five, starting with a walking skeleton whose first issue is the **scaffold**
(skeleton, storage, test harness, dependency file, the dev-server command from
`CLAUDE.md`) that every other issue of that milestone is `Blocked by:`. Print the gate
exactly as that skill specifies, wait for `go`, then follow its hand-off for
`build.start: autostart`: confirm the contract, merge the PRD PR, and stop there. The build
user's timer starts the milestones. The gate's `Needs` line has no setup step for the owner:
the clone appears by itself.

## 4. Report

Three lines: the repo URL, the milestones page `https://github.com/sekond/<name>/milestones`
(the roadmap and its progress), and the build user's live log,
`journalctl _UID=$(id -u claude-build) _SYSTEMD_USER_UNIT=claude-build@<name>.service -f`
(the first `Build: <milestone>` issue appears within about 10 minutes of the merge: up to 5 for the clone, up to 5 for the start). Then stop; the dispatcher owns
the rest, and the user can continue in the `<name>` session later (`/ship`, `/build <next idea>`).
