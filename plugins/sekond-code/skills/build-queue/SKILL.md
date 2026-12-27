---
name: build-queue
description: Work a repository's queue of ready issues without the owner present. Build each with checked-build, then merge the pull request only when its checks are green on the reviewed commit, the reviewer approved that commit and the change touches nothing the owner keeps for themselves; everything else stays an open pull request. Use for a nightly scheduled run, or when the owner says to work the queue or build the ready issues.
argument-hint: "<repo> [how many issues, default 3]"
allowed-tools:
  - Bash
  - Read
  - Write
  - Edit
  - Grep
  - Glob
  - Agent
  - SendMessage
  - Skill
---

# Build queue

Work the `ready` issues of `$ARGUMENTS` one after the other. Nobody is watching: you ask no questions, and
where `checked-build` would ask the owner, you stop that issue and say why on the issue.

GitHub enforces nothing here (a private repository on a free plan has no required checks), so the merge
rule below is the only gate. Apply it as written. When in doubt, the pull request stays open.

## Before the first issue

1. Read the repository's `CLAUDE.md`. Fast-forward the main branch. Stop the whole run if the checkout has
   uncommitted changes you did not make, or if the last CI run on the main branch is red: say so in the
   report and build nothing on a broken base.
2. Read `.github/owner-merge-paths` (one glob per line, `#` starts a comment). Without that file the
   repository has not been opened for automatic merging: build as usual and merge nothing.
3. List the queue: open issues labelled `ready`, without `blocked`, `in-progress` or `needs-plan`, that no
   open pull request already closes. Order by priority label (`P0` first), then oldest first. Take at most
   the number asked for, three by default.

## Each issue

1. Label the issue `in-progress`. Build it with the `checked-build` skill, from the issue text, up to and
   including its pull request and green CI. Tell the reviewer to end its verdict with the full commit id it
   read.
2. Wherever `checked-build` says to ask the owner or to stop, do not guess: comment on the issue with the
   question or the finding, replace `ready` with `blocked`, leave any pull request open as a draft, and go on
   to the next issue.
3. Apply the merge rule. Merge, or leave the pull request open with a comment that names the first line of
   the rule it did not meet.
4. Remove `in-progress`. After a merge, fast-forward the main branch and wait for its CI run. If that run is
   red, stop the whole run and report it first; do not build the next issue on it.

## The merge rule

Merge with `gh pr merge <n> --squash --match-head-commit <sha>` only when every line holds:

- The reviewer's last verdict is `approve` and names `<sha>`, and `<sha>` is the head of the pull request now.
- `gh pr checks <n>` lists at least one check and every one passed on `<sha>`. A pull request with no
  checks, or one still running after 30 minutes, is not green.
- You decided the size as small or normal, never "matters".
- No changed file (`gh pr diff <n> --name-only`) matches `.github/owner-merge-paths`, and none is one of
  these, which always wait for the owner: anything under `.github/` or `.claude/`, `CLAUDE.md`, a file that
  configures CI, deployment or a release, a version file, a dependency manifest or lock file, a database
  migration, anything named like a secret or an environment file.
- The change does not touch sign-in, permissions, secrets, or money and payments, judged by what the code
  does and not by its file name. A check on who may call something counts as sign-in.
- The issue carries none of the labels `security`, `breaking`, `dependencies`.
- The reviewer left no open finding, blocking or not, that you did not either fix or answer.
- The pull request is not a release and deploys nothing by merging. If the repository publishes on every
  merge to the main branch, nothing merges automatically unless `CLAUDE.md` says in words that it may.

Never edit `.github/owner-merge-paths`, a workflow or this rule's inputs to make a pull request pass it.
Never merge with `--admin`, never retry a refused merge another way, never push to the main branch.

## Report

Write the report to `~/.local/state/build-queue/<repo>-<date>.md` and post the same text as a comment on the
repository's open issue titled "Build queue" (create it once, label `chore`). Lead with the counts: merged,
waiting for the owner, blocked, not started. Then one line per issue: its pull request, the outcome, for a
waiting one the line of the rule that held it, for a blocked one the question, and the minutes it took.
Close with what the owner has to do, as a numbered list of at most five items. Send no notification.

## Stop the whole run when

- the main branch is red before or after a merge,
- a merge is refused or a command is denied (report the exact text; do not work around it),
- two issues in a row end blocked for the same reason,
- the run has taken three hours.
