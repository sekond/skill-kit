---
name: dev
description: "Run any development request on a repo under ~/repos from any homeserver session — a feature, an improvement, a fix or a new app. Sizes it first: a small change (fewer than three issues, no new project) goes to ONE /issue session in the repo; a new project or a multi-issue job goes to the repo's /build, up to the owner's go. Use when the user says \"/dev\", \"change X in <app>\", \"add Y to <app>\", \"fix Z in <app>\"."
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
it was started in: prefix every command with `cd ~/repos/<repo> &&`.

## 0. Which repository

```bash
ls ~/repos | grep -ix -- '<repo>' || gh repo view sekond/<repo> --json name -q .name 2>/dev/null
```

Use the folder's real case from then on (`Wattlas`, not `wattlas`).

- Neither exists: the request is a new app. Say so in one line and follow the `new-app`
  skill of this plugin with the same arguments by reading `cat "${CLAUDE_SKILL_DIR}/../new-app/SKILL.md"`.
  When following those instructions, run the starter check from the new repo with
  `python3 "${CLAUDE_SKILL_DIR}/../new-app/starter.py"`. Stop here.
- Only on GitHub: `cd ~/repos && gh repo clone sekond/<repo>`.
- No first word that names a repo: `ls ~/repos` and pick the one the request is about; if
  two fit, ask which in one question.

Then bring it up to date, without touching work in progress. First look, changing nothing:

```bash
cd ~/repos/<repo> && git status --short --branch
test -f .ship-kit.yml && python3 -c "import yaml; print('integration branch:', (yaml.safe_load(open('.ship-kit.yml')) or {}).get('integration_branch') or 'main')" || echo "integration branch: main (no readable .ship-kit.yml)"
```

Call the branch it names `B`, and use that name in every later command (a shell variable does not survive
into the next call). Stop and say what is there when there are uncommitted changes, or when the checkout is
on a branch other than `B` or `main` (someone's work in progress). A `.ship-kit.yml` that exists but cannot
be read: ask the owner which branch to use. Never stash or discard someone's work. Otherwise, in a second call:

```bash
cd ~/repos/<repo> && git switch <B> && git pull --rebase
```

Check hosting settings, workflows, webhooks and `build.allow_main_deploy` before
preparation or issue work. Stop if an integration push can reach production without
separate owner approval or its effect is unknown. Establish non-production integration
or an explicit production gate first. This applies to both routes.

Then the kits, both read-only (sekond/ship-kit#283):

```bash
~/repos/ship-kit/bin/kit-status ~/repos/<repo>; echo "ship-kit exit $?"
python3 ~/repos/skill-kit/kit.py status; echo "skill-kit exit $?"
```

- No `.ship-kit.yml` in the repository: kit-status says so (exit 2); that is not a reason to stop, step 2b
  prepares the repository, after checking the kit checkout itself.
- No `bin/kit-status` (an older ship-kit checkout): say "ship-kit not checked" and go on; such a checkout
  is behind its origin, so a repository that needs preparation stops at step 2b's check.
- ship-kit exit 0: go on. A `next:` line that starts with the kit-update command itself
  (``next: `…/bin/kit-update <repo>` (pulls the kit, syncs, commits and pushes)``): run exactly that,
  once, and run kit-status again; exit 0 then: go on. Anything else (a `next:` that starts with other
  words, such as "release the kit first", "the kit checkout is on …" or "bin/kit-update would skip …",
  exit 2, a failed kit-update):
  show its lines and ask the owner whether to go on with the kit the repository has. No: stop here.
- skill-kit: show any line that is not current, with its `fix:`, and go on; nothing there blocks. A
  missing build skill means `/build` writes the PRD by hand or the reviewer writes `not checked`. When the
  `sekond-code` plugin is behind, say that this `/dev` may itself be the older one.
- Name both outcomes in the report and, for a build, on its gate (`Kits` line). The repository's `/build`
  runs kit-status again in its step 1: take the answer from here (the owner's choice, or kit-update
  already run once) instead of asking or updating a second time.

## 1. Size gate

A build costs a milestone's worth of sessions. Decide before anything else:

- **Small:** fewer than three issues' worth of work, no new project. One `/issue` session.
- **Big:** a new project, or a job of three or more issues. The repo's `/build`.

Map the code the request touches first (an `Explore` agent, read-only: modules, routes, tables,
tests; file paths and a few lines, no dumps), then decide. State the verdict in one line with
the reason, for example `Small: one handler and its test, one issue.` The owner can overrule in
one word: `small` or `build`. Follow the word.

## 2a. Small: one /issue session

Start no build. File one issue in the repo (`gh issue create -R sekond/<repo>`: what and why,
the files from the map, acceptance criteria, labels as the repo uses them). Then load the
repo's `/issue` skill as text and follow it to the letter for that issue, with the repo as
working directory:

```bash
cat ~/repos/<repo>/.claude/skills/issue/SKILL.md
```

Its plan gate and merge rules apply. Report the PR and stop.

If the repo has no `.claude/skills/issue/SKILL.md`, it has not adopted ship-kit: say so and offer to
prepare it as step 2b does (its kit check first). Its `chore/build-ready` PR must land before the issue,
which branches from the integration branch: show it to the owner with any existing `verify_main`
failure, the confirmed production safeguards from step 0 and the tested head SHA. On their word and
green checks merge it (`gh pr merge <n> --squash --match-head-commit <SHA>`), then `git switch <B> && git pull --rebase` (step 0's branch), `cat`
the now-present `.claude/skills/issue/SKILL.md` and continue with the issue. No check reports at all
(`gh pr checks <n>` still says "no checks reported" five minutes after the PR opened: Actions disabled or
refused): tell the owner and stop. The owner declines, the kit check stops it, or the
PR is not merged: stop, since there is no `/issue` skill to follow.

## 2b. Big: the repo's /build

### Ready for the build?

```bash
cd ~/repos/<repo>
test -f .ship-kit.yml && echo kit
python3 -c "import yaml; c=yaml.safe_load(open('.ship-kit.yml')); b=c.get('build') or {}; print('areas', len(c.get('area_labels') or []), 'verify', bool(b.get('verify_main')), 'try_it', bool(b.get('try_it')), 'required_checks', b.get('required_checks'))"
test -f scripts/build_serial.py && echo serial-loop
```

Ready means: `.ship-kit.yml` with three to five `area_labels`, a `build:` block with
`verify_main`, `try_it` and `required_checks` (the CI job names that must pass), `scripts/build_serial.py`
present, and the kit settled in step 0 (kit-status at exit 0, or the owner chose to go on with the kit the
repository has). If anything is missing, prepare the repository first (once per repository); the
preparation settles the kit too.

The preparation renders the kit (`sync.py`): the loop's configuration and the `/build` skill's values
take effect only through a render. So it needs a clean kit checkout first, checked here:

```bash
git -C ~/repos/ship-kit fetch -q origin main && git -C ~/repos/ship-kit status --porcelain -b
ls ~/repos/ship-kit/changes | grep -vx README.md
```

The status must print exactly one line, `## main...origin/main` (on main, nothing behind or ahead, no
uncommitted or untracked file), and the second command must print nothing (no unreleased changes).
Otherwise, or when the owner chose in step 0 to keep the repository's kit, do not prepare: say what is
missing and stop. A repository that already has ship-kit can still take `/issue` sessions; one without
`.ship-kit.yml` gets nothing until the kit is settled.

- **No `.ship-kit.yml` at all:** read the code for the stack, how it installs, runs and is
  tested, and whether pushes to the integration branch deploy. Write `.ship-kit.yml` as the `new-app` skill
  describes, and a short `CLAUDE.md` if there is none.
- **Areas:** three to five nouns that partition this codebase (`api`, `web`, `data`, `repo`).
  Keep existing area labels.
- **`build:` block:** `verify_main` (the test command that must stay green on the integration branch), `try_it`
  (the exact commands to run the app and where to look, quoted in YAML) and `required_checks`
  (the names of the CI jobs; read them from `.github/workflows`; the loop refuses to start
  with none).
- Confirm preparation preserves the production safeguards from step 0. Stop on any drift.

```bash
cd ~/repos/<repo> && python3 ~/repos/ship-kit/sync.py . && python3 scripts/sync_labels.py
git switch -c chore/build-ready
```

Then, in a separate Bash call:

```bash
cd ~/repos/<repo> && git add -A && git commit -m "[chore] prepare for the build (ship-kit $(cat ~/repos/ship-kit/VERSION))"
git push -u origin chore/build-ready
gh pr create --fill --base "$(python3 -c "import yaml; print((yaml.safe_load(open('.ship-kit.yml')) or {}).get('integration_branch') or 'main')")" --label chore,no-changelog,no-issue
```

Run `verify_main` once on the integration branch. If it is red before any change, that is the first issue:
say so in the gate. The preparation PR is merged at the gate together with the PRD; name it there.

### Run /build

Load the repo's skill as text and follow it to the letter, with the repo as working directory:

```bash
cat ~/repos/<repo>/.claude/skills/build/SKILL.md
```

Grill only what the code cannot answer (`/grill-me` for what the owner must decide). Then PRD,
milestone, issues and the gate, exactly as that skill says, plus one line for the preparation
PR if there is one. Wait for the owner's `go`. Nothing else starts the build.

## 3. Report

Small: the PR. Big: the plan (milestone, number of issues), the milestones page
`https://github.com/sekond/<repo>/milestones`, and how to follow the run (`/sekond-code:build-status <repo>`).
The `/build` session reports the end of the run itself. Then stop.
