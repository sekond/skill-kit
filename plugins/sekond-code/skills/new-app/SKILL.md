---
name: new-app
description: Start a new application from one sentence — create the sekond/<name> repo with ship-kit, give it a Remote Control session, then hand over to the repo's /build for its first milestone in this same session. Use from the homeserver "server" session when the user says "new app", "neues Projekt", "start a repo for …" or names an app that has no repo yet.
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
Everything below runs from this session, whatever repo it was started in. The owner says
`go` on the spec at the `/build` gate, and later `go` at `/ship`. Nothing here needs root or `sudo`.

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
    verify_main: <the test command>
    required_checks: [<the CI job name>]
  ```
  `required_checks` must name the CI job (the one in `.github/workflows` that runs the tests);
  the serial build loop refuses to start without it. If there is no workflow yet, the scaffold
  issue creates it, and you fill in the job name here once it is decided.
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

## 3. Hand over to /build, from here

The orchestrator skill now exists in the new repo but is not loaded in this session. Load
it as text and follow it to the letter, with the new repo as the working directory:

```bash
cat ~/repos/<name>/.claude/skills/build/SKILL.md
```

Run its steps with `cd ~/repos/<name> &&` in front of every command. The grilling is done,
so its step 1 reduces to writing `docs/prd/v1.md` from this conversation (`/to-spec` if
installed). Plan only the first milestone, a walking skeleton whose first issue is the
**scaffold** (skeleton, storage, test harness, CI workflow, dependency file, the dev-server
command from `CLAUDE.md`) that every other issue of that milestone is `Blocked by:`. Later
milestones are later `/build` runs. Print the gate exactly as that skill specifies and wait for
the owner's `go`. Only `/build` starts the run, and one milestone is one run.

## 4. Report

Three lines: the repo URL, the milestones page `https://github.com/sekond/<name>/milestones`, and
how to follow the run (`/sekond-code:build-status <name>`). Then stop; the `/build` session
reports the end of the run, and the owner continues in the `<name>` session later (`/ship`,
`/build <next milestone>`).
