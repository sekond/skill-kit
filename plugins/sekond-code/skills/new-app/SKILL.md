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

Before creating anything on a unified host, check the owner guide and confirm
that the agreed stack is supported. For its Python calculation CLI or TypeScript web starter use a
3–37 character lowercase name beginning with a letter, followed by letters,
digits or single interior hyphens. Stop before creation if qualification is
unavailable for the requested application.

```bash
cd ~/repos && gh repo create sekond/<name> --private --clone -d "<one line>"
cd ~/repos/<name>
```

Start with **non-production main** and publication only. Check hosting integrations,
webhooks and repository automation before the first push. Disable automatic production
deployment or stop. Never opt into a live integration push to get through setup.
Use the following Python starter as an example. Adapt the project, areas, dependency
installation, test code and commands to the actual stack. Keep the two verification
commands and the CI job in sync.

On a host with `~/.sekond-build/unified`, read `~/.sekond-build/controller.md`
before writing files. Use the web route only when the installed guide explicitly
supports it. In the empty private clone run ~/.local/bin/sekond-flow init-web
for a TypeScript web app. Verify the integrity-locked install, tests and static
build in a disposable copy. Check local file handling and browser requests when
applicable. Require test and ship-kit-issue-link to pass on the exact first PRD
head and complete the same publication and risk checks below. After
the verified merge use ~/.local/bin/sekond-flow admit-web --prd N and the
unified milestone guide. Report imported work separately from provider changes.
An unsupported stack or a local prototype is never a completed build.
Stop when the controller refuses admission.

When the agreed project fits its Python calculation CLI
starter, use `~/.local/bin/sekond-flow init` in the empty private clone. Follow
the owner guide for starter verification, a safe initial push and PRD review.
Confirm test and ship-kit-issue-link both passed on the exact approved first
PRD head. After its verified merge use `~/.local/bin/sekond-flow admit --prd N`
with that PR number. This cannot approve or launch implementation. Follow
`${CLAUDE_SKILL_DIR}/../dev/controller.md` for the first milestone and stop.
Stop on failed checks or missing support. Never recast an incompatible
request as a calculation app. Other stacks require their own qualification.

Write `.ship-kit.yml`. Add three to five `area_labels` with name, color and description,
the stack's `extra_allow` entries and a concrete `build.try_it` for the first milestone.

```yaml
project: sample
repo: sekond/sample
notes_file: CHANGELOG.md
integration_branch: main
publication_only: true
draft_prs: true
verify_command: python3 -m unittest discover -s tests -v
build:
  allow_main_deploy: false
  verify_main: python3 -m unittest discover -s tests -v
  required_checks: [test]
```

Include the dependency file, test harness and a real test now. For example, put this
starter check in `tests/test_bootstrap.py` and keep it when application tests arrive.

```python
from pathlib import Path
import unittest


class Bootstrap(unittest.TestCase):
    def test_release_version(self):
        self.assertRegex(Path("VERSION").read_text().strip(), r"^[0-9]+\.[0-9]+\.[0-9]+$")
```

Create `.github/workflows/test.yml` before rendering. Add setup steps before the final
command as needed. Keep `test` unconditional on every PR, including the first PRD.

```yaml
name: CI
"on":
  pull_request:
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          persist-credentials: false
      - run: python3 -m unittest discover -s tests -v
```

Write `CLAUDE.md` with the stack, install, run, test and one or two standing rules.
The kit appends its own Agent skills block. Add `CHANGELOG.md` with `# Changelog` and
`## [Unreleased]`, `VERSION` containing `0.0.0`, a stack `.gitignore` and `README.md`.

Run the actual verification command and confirm it executes at least one test. Fix any
failure before proceeding. Run the following from the new root and stop on **any** error.
The starter check requires PyYAML. If the kit lacks the placeholder guard, wait for a
released kit that supports it. Never push the old render or patch a generated workflow.

```bash
set -e
python3 ~/repos/ship-kit/sync.py .
python3 ~/repos/ship-kit/sync.py . --check
python3 -B "${CLAUDE_SKILL_DIR}/../dev/route.py" --check-render
python3 "${CLAUDE_SKILL_DIR}/starter.py"
git add -A
git commit -m "[chore] adopt ship-kit $(cat ~/repos/ship-kit/VERSION)"
git branch -m main
git push -u origin main
python3 scripts/sync_labels.py
~/claude-config/bin/rc-up.sh
```

Confirm the initial Release run skipped publication and no `v0.0.0` tag or release exists.
Stop on any discrepancy. Report the repo URL and that the session `<name>` exists in the app. Do not stop here.

## 3. Hand over to /build, from here

If `~/.sekond-build/unified` exists (including a broken link), carry the
agreed idea, risks and starter checks into `${CLAUDE_SKILL_DIR}/../dev/controller.md`.
Use the first milestone procedure there. Stop here even on failure.

The orchestrator skill now exists in the new repo but is not loaded in this session. Load
it as text and follow it to the letter, with the new repo as the working directory:

```bash
cat ~/repos/<name>/.claude/skills/build/SKILL.md
```

Carry all risks including money, auth, security, stored data, new sources
and uncertainty into the PRD and issues. Require the current council gate
for sensitive work. If /build records `unavailable` after a failed attempt,
disclose it and continue without council review. Keep pending reviews, partial
results and REVISE with /build for resolution. The owner still approves the plan.
The render check only verifies prerequisites. A new project always goes through /build.

Run its steps with `cd ~/repos/<name> &&` in front of every command. The grilling is done,
so its step 1 reduces to writing `docs/prd/v1.md` from this conversation (`/to-spec` if
installed). Plan only the first milestone, a walking skeleton whose first issue is the
**scaffold** (skeleton, storage, app tests and the dev-server command from `CLAUDE.md`)
that every other issue depends on via `Blocked by:`. The scaffold extends the existing CI.
Later milestones are later `/build` runs.

Mark the first PRD ready for review before checking its metadata. Before printing
the gate, require both the project job `test` and the separate metadata job
`ship-kit-issue-link` to pass on its exact head. Use `gh pr checks <PR> --watch`
and confirm both named jobs succeeded on that SHA.
Stop on absent, skipped, pending or failed evidence. Print the gate as specified and
wait for the owner's `go`. Only `/build` starts the run, and one milestone is one run.
Immediately before unattended launch or restart on the verified integration checkout,
require `python3 -B "${CLAUDE_SKILL_DIR}/../dev/route.py" --check-launch`.
This runs `python3 scripts/build_isolation.py check`. Stop on any failure,
including an absent check or service. Require the root-managed
`claude-build-serial@<repo>.service` running as the logged-in owner in this
checkout with the existing login. Never use a user unit, direct execution,
sudo, a separate account or a second login.

## 4. First release and production

After the milestone, use `/ship` with the full untagged history and a real version
above `0.0.0`. Require the owner's explicit approval of the tested candidate and notes.
Publication alone makes no claim about production.

For production, use a separately reviewed configuration change. Keep main non-production
until an approved release. Remove `publication_only`, set `firebase_project` for the
release deploy or `deploy_workflow` for an explicitly gated external deploy, configure
`smoke_command` and set `live_version_url: https://example.org/version.txt` to an endpoint
serving the live artifact's version (plain text or JSON). If main must deploy on push,
first establish a separate non-production integration branch and require owner-approved
promotion to main. Reject an unguarded production path. Verify the approved tag, commit,
deployment and live identity before calling the release shipped.

## 5. Report

Three lines: the repo URL, the milestones page `https://github.com/sekond/<name>/milestones`, and
how to follow the run (`/sekond-code:build-status <name>`). Then stop; the `/build` session
reports the end of the run, and the owner continues in the `<name>` session later (`/ship`,
`/build <next milestone>`).
