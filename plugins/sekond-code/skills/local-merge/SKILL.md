---
name: local-merge
description: Use when a PR's GitHub Actions checks were refused (failed in seconds with no steps, billing or spending-limit annotation) and the PR still needs its checks, a merge and a deploy. Runs the repo's CI jobs locally, reports them, merges on the owner's word, then deploys and verifies what the main-branch workflows would have published.
---

# Local merge (GitHub Actions refused)

The workflows in `.github/workflows/` stay the contract: run what they would have run, on this
machine, in the same order. Do not invent extra checks or skip one because it looks unrelated:
a data-only change can break a test suite in another folder.

Argument: a PR number. Without one, use the PR of the current branch (`gh pr view --json number`).

## 0. Confirm the refusal

Follow `~/.claude/rules/no-actions-merge.md` § "Recognise the refusal". If any red check has steps
or a non-billing message, stop: that is a real failure, fix it the normal way.

Read the repo's own `.claude/rules/` and `CLAUDE.md` for a CI or billing rule. Where one exists,
its steps win over the generic ones below.

## 1. Map the workflows

For every file in `.github/workflows/`, read `on:` and sort each workflow into one bucket:

| Trigger | Bucket | What happens here |
|---|---|---|
| `pull_request` (honour `paths:`, `branches:`, draft gates) | **PR checks** | run locally in step 2 |
| `push` to `main` (honour `paths:`), or `workflow_run` after such a workflow | **after merge** | run locally in step 5 |
| tag push, `release`, a change to `VERSION` | **release** | only when the owner asks for a release |
| `schedule`, `workflow_dispatch` only | **stopped** | list them in the report; run only when asked |

Show the owner the table for this PR (workflow, job, bucket, runs for this PR: yes / no and why)
before running anything long.

## 2. Run the PR checks locally

Work in a clean checkout of the PR head: a fresh worktree in the scratchpad
(`git worktree add --detach <scratch>/pr-N origin/<head-branch>`), never the session's dirty tree.

For each PR-check job, run its `run:` steps in order, in the shell its `defaults.run.shell` or
step `shell:` names (Git Bash for `bash`):

- `actions/checkout`: already done. `actions/setup-python` / `setup-node`: use the local
  interpreter; say if its version differs from the workflow's.
- Install steps (`pip install -r`, `npm ci`) run as written, into a venv for Python.
- `${{ secrets.X }}` or `${{ env.X }}` a step needs: read it from the repo's `.env` via an
  environment variable, never echo it, never write it into a file or command line that is logged.
  If the secret is not available locally, mark that job **not run locally** and say why.
- A step that only uploads, comments or caches (`upload-artifact`, `actions/cache`, bot comments):
  skip it and say so.
- A generated-file gate (`git diff --exit-code`, "no untracked files"): run it; a dirty tree after
  the builders is a failure.
- An issue-link check: confirm the PR body carries the required `Closes #N` (read the workflow for
  the exact pattern).

Long suites go in the background. Record for each job: pass / fail / not run, the command, and the
summary line (e.g. "4113 passed").

## 3. Report and post the evidence

Post one PR comment (`gh pr comment N --body-file <file>`): the billing refusal named once, then one
line per job with its result and summary line, and the head SHA the run used.

Then tell the owner in one message: the PR, each check by job name with what it does and its local
result, any job not run and why, and "ready to merge" with a Merge button. If any job failed or was
not run, say so instead and propose the fix; do not ask for the merge.

## 4. Merge on the owner's word

Only after the owner says merge (in chat, for this PR):

1. `git fetch origin` and re-check `git log -1 origin/main`. If `main` moved since the local run and
   the new commits touch what the checks cover, rebase or merge `main` into the branch and re-run
   step 2.
2. Merge with the repo's usual method (`gh pr merge N --squash` unless the repo says otherwise).
   No branch protection is involved on this account's plan, so the red checks do not block it.
3. Do not delete a branch that a worktree still has checked out.

## 5. Deploy what `main` would have published

For each **after merge** workflow whose `paths:` the merged commit touches:

1. Export the merged commit cleanly, never from a working tree:
   `git archive <merge-sha> <paths the deploy reads> | tar -x -C <scratch>/deploy-<sha>`.
   This gives LF bytes exactly as committed.
2. Run the workflow's deploy steps from there with the locally logged-in CLI (for Firebase:
   `npx -y firebase-tools@<version> deploy --only <target> --project <id> --non-interactive` if
   `firebase` is not on PATH). Use the workflow's targets and project, nothing broader.
3. Run the workflow's post-deploy verification (smoke test, live check script) if it has one;
   otherwise fetch the changed URLs or files live and compare them with the commit.
4. Remove the scratch export and worktrees.

If the merged commit touches no deploy path, say "no deploy needed" and show why (the `paths:`
filter, or `git rev-parse <sha>:<dir>` equal to the last deployed tree).

If a deploy needs a secret or login not on this machine, stop and hand the owner the exact command.

## 6. Close out

Tell the owner: merged commit, what was deployed (or why nothing was), the live check's result, and
which **stopped** workflows (schedules, releases) are now overdue, so they can decide whether to
run one by hand.
