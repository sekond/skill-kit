---
name: dev
description: Use for /dev, fixes, features and new apps under ~/repos. Screen risk first. Send sensitive, uncertain, new-project or large requests to /build. Only clearly low-risk small work may use /issue.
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
  Screen the request for the risks in step 1 and pass all findings into the first /build.
  For the new-app render check use `python3 -B "${CLAUDE_SKILL_DIR}/route.py" --check-render`.
  Run the starter check from the new repo with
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

- A repository without `.ship-kit.yml` needs the preparation in step 2b.
- On a host with `~/.sekond-build/unified`, when the repository is already
  prepared and this is milestone work, use the installed controller's
  qualification check. Report template drift. Require a verified current
  skill-kit, the full risk screen in step 1 and a successful
  `~/.local/bin/sekond-flow check` from the trusted integration root. This
  independently checks the controller files, remote main, prior verified
  build, workflows and deployment history. Stop on failure or pending work.
  Follow `${CLAUDE_SKILL_DIR}/controller.md` before using any repository
  execution tools. Do not execute or update drifted templates. The remaining
  template checks apply to standalone /issue, adoption and legacy hosts.
- Otherwise require ship-kit exit 0. If the suggested `kit-update` opens a sync PR,
  stop for independent review, clean checks and integration. Restart from step 0
  after it lands. Stop on errors, a missing check or drift. Do not waive a missing
  safeguard or use an older kit, even if the owner says `small`.
- Report skill-kit drift with its fix. If this plugin is stale or cannot be verified,
  stop and refresh it before routing. Record both kit results on the build gate.

## 1. Screen risk before sizing

Read **Independent challenge** in `${CLAUDE_SKILL_DIR}/../build-client/SKILL.md`.
Use that shared policy for design, review and escalation. Keep the existing
risk screen and independent final approval on every route.

Read the request and linked issue. Map the affected modules, routes, tables,
sources and tests with a read-only Explore agent. Check each of these risks even
for a single line or one issue. Record the evidence and any uncertainty.

- `money` covers payments, billing, balances and financial calculations.
- `auth` and `security` include login, permissions, credentials and access boundaries.
- `stored-data` includes persistent records, migrations and deletion.
- `new-source` includes a new feed, import or upstream data provider.
- Use `unknown` for any doubt, incomplete map or unclear effect.

Any of these requires **/build**. Carry every risk into the PRD and issues.
For sensitive plans /build must attempt the council review. If the kit records
`unavailable`, disclose the outage and continue without council review.
Pending requests, partial results and REVISE stay with /build for resolution.
Never treat a pending review as an outage. Keep the owner's plan approval.
New projects also require /build. Only after ruling out all risks use `low`
and estimate the number of issues. Three or more require /build. A footer
typo might qualify for /issue. The owner can always escalate to /build.

For an already prepared unified milestone that passed the controller check,
carry the risk assessment and required CI and issue-link checks into
`${CLAUDE_SKILL_DIR}/controller.md` now. Stop here and skip route.py and
the adoption and serial steps below. Never run drifted project scripts.

For a new adoption, prepare the kit in 2b first. From the checked repository
run the following with the original request, actual affected paths and assessment.
Use one risk value and omit `--issues` unless low. Quote all values safely.

```bash
python3 -B "${CLAUDE_SKILL_DIR}/route.py" --change '<request>' --area '<paths and effects>' --risk '<risk>' --issues <count>
```

Stop on any error or missing decision. Use /issue only for an explicit `/issue`
result on a clean, current integration branch. Before filing, confirm the
project CI jobs in `build.required_checks` apply on every ready PR, alongside
the separate `ship-kit-issue-link` metadata job. Missing project checks require
preparation in 2b even for a cosmetic fix. State the decision and reason.
Reassess on any scope change.

On a host with `~/.sekond-build/unified` (including a broken link), finish any
needed repository preparation in 2b, then read `${CLAUDE_SKILL_DIR}/controller.md`
for all milestone work, including a small change requested as a build.
Stop before any other build client or serial launch. If setup is incomplete,
stop. Only an explicit standalone low-risk /issue uses 2a on this host.

## 2a. Low risk and small

File one issue with `gh issue create -R sekond/<repo>`. Include the request,
affected files, risk assessment, acceptance criteria and usual labels. Read
`.claude/skills/issue/SKILL.md` from that repository and follow it including
its own screen, plan gate, test evidence, fresh independent review and merge
rules. If it escalates, follow 2b. Never substitute a direct merge.

## 2b. The repo's /build

### Ready for the build?

```bash
cd ~/repos/<repo>
test -f .ship-kit.yml && echo kit
python3 -c "import yaml; c=yaml.safe_load(open('.ship-kit.yml')); b=c.get('build') or {}; print('areas', len(c.get('area_labels') or []), 'verify', bool(b.get('verify_main')), 'try_it', bool(b.get('try_it')), 'required_checks', b.get('required_checks'))"
test -f scripts/build_serial.py && echo serial-loop
```

To proceed directly to **Run /build**, require a current kit with the gates
checked in step 1, `scripts/build_serial.py`, three to five `area_labels`,
`build.verify_main`, `build.try_it` and at least one required project CI
job. Otherwise prepare the repository first, before filing any product
issue or opening a PRD.

### Prepare the repository

The preparation renders the kit (`sync.py`): the loop's configuration and the `/build` skill's values
take effect only through a render. So it needs a clean kit checkout first, checked here:

```bash
git -C ~/repos/ship-kit fetch -q origin main && git -C ~/repos/ship-kit status --porcelain -b
ls ~/repos/ship-kit/changes | grep -vx README.md
```

The status must print exactly one line, `## main...origin/main` (on main, nothing behind or ahead, no
uncommitted or untracked file), and the second command must print nothing (no unreleased changes).
Otherwise stop and report what is missing. Do not fall back to /issue.

- **No `.ship-kit.yml` at all:** read the code for the stack, how it installs, runs and is
  tested, and whether pushes to the integration branch deploy. Write `.ship-kit.yml` as the `new-app` skill
  describes, and a short `CLAUDE.md` if there is none.
- **Areas:** three to five nouns that partition this codebase (`api`, `web`, `data`, `repo`).
  Keep existing area labels.
- **`build:` block:** `verify_main` (the test command that must stay green on the integration branch), `try_it`
  (the exact commands to run the app and where to look, quoted in YAML) and `required_checks`
  (actual project CI job names from `.github/workflows`). Add a real test job
  if none exists. The kit enforces `ship-kit-issue-link` separately. Keep this
  name reserved for metadata.
- Confirm preparation preserves the production safeguards from step 0. Stop on any drift.

```bash
set -e
cd ~/repos/<repo>
python3 ~/repos/ship-kit/sync.py .
python3 ~/repos/ship-kit/sync.py . --check
python3 -B "${CLAUDE_SKILL_DIR}/route.py" --check-render
python3 scripts/sync_labels.py
git switch -c chore/build-ready
```

For initial generated kit files only, put the following in a PR body file
outside the checkout. Include the actual sync result. For any behavior change,
provide `Red:` and `Green:` lines with the failing then passing commands and
observed results instead of the exception.

```markdown
## Verification
Not applicable: Initial generated kit files only
```

Then, in a separate Bash call:

```bash
cd ~/repos/<repo> && git add -A && git commit -m "[chore] prepare for the build (ship-kit $(cat ~/repos/ship-kit/VERSION))"
git push -u origin chore/build-ready
gh pr create --title "[chore] Prepare for the build" --body-file '<body file>' --base "$(python3 -c "import yaml; print((yaml.safe_load(open('.ship-kit.yml')) or {}).get('integration_branch') or 'main')")" --label chore,no-changelog,no-issue
```

Keep this PR separate. Require fresh independent review, successful project
checks and `ship-kit-issue-link` on its exact head, and explicit owner approval.
Stop if any evidence is missing, ambiguous or stale. Follow the repository's
merge rules and pin the approved head. Verify the PR actually merged into B.
While pending, stop here. Never start /build or write a PRD on `chore/build-ready`.

After integration, confirm the checkout is clean, then run
`git switch <B> && git pull --ff-only` and verify the merge is present.
Restart at step 0, including the kit checks and risk screen. Do not continue
directly into /build after preparation.

### Run /build

Check `~/.sekond-build/unified` again after preparation. If present, follow
`${CLAUDE_SKILL_DIR}/controller.md` and stop here even on failure.

For an explicitly enabled routed project with a numeric milestone, use
`/sekond-code:build-client` for preview, plan, verification, start, status and
recovery. Keep the owner's explicit go and use only the trusted controller.
Stop before the legacy launch steps below. Never convert an old approval.

Load the repo's skill as text and follow it to the letter, with the repo as working directory:

```bash
cat ~/repos/<repo>/.claude/skills/build/SKILL.md
```

Grill only what the code cannot answer (`/grill-me` for what the owner must decide). Then PRD,
milestone, issues and the gate, exactly as that skill says. Wait for the owner's `go`.

Planning, rendering and /issue need no running service. Immediately before
each unattended start or restart, on the clean, verified integration checkout,
require a successful isolation check in addition to the owner's approval.

```bash
python3 -B "${CLAUDE_SKILL_DIR}/route.py" --check-launch
```

This calls `python3 scripts/build_isolation.py check`. Stop on a missing,
incompatible, timed-out or failed check. Report the reason. Only /build
may start the root-managed `claude-build-serial@<repo>.service` as the logged-in
owner in this checkout. Use the existing login. Never run the loop directly,
use a user unit or sudo, create another account or request a second login.

## 3. Report

For /issue report the PR. For /build report the plan (milestone, number of issues), the milestones page
`https://github.com/sekond/<repo>/milestones`, and how to follow the run (`/sekond-code:build-status <repo>`).
The `/build` session reports the end of the run itself. Then stop.
