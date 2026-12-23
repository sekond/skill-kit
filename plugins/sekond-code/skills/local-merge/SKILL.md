---
name: local-merge
description: Use only for GitHub Actions billing refusals on a same-repo PR into non-production integration. Run checks locally, request owner approval for the tested revision and verify the exact squash merge. Leave production to /ship.
---

# Local merge during a billing refusal

A fallback replaces refused CI execution only. Keep the project's review requirements,
branch rules and release approval. If any of these prevent merging, stop. Never use an
admin bypass, weaken a rule, queue a merge or replay a deployment.

## 1. Establish eligibility

Resolve the GitHub repository and PR number explicitly. Without an argument use
`gh pr view --json number` for the current branch. Read the trusted base's `CLAUDE.md`,
`.claude/rules/` and `~/.claude/rules/no-actions-merge.md`. Follow stricter project rules.
Use the project's integration branch as the expected target. Require squash merges.

Inspect the PR checks, workflow definitions on both sides, hosting settings and external
hooks. Stop for any of the following.

- A real failure, authentication problem, missing or incomplete evidence, steps run on a
  failed job, or anything except a confirmed billing refusal on every red check.
- A fork, draft, promotion, release, version change, production trigger, plugin distribution
  or unknown effect of landing the PR. Confirm the integration push is non-production.
- Either revision includes ship-kit's standalone reviewer, serial loop or mandatory
  CI jobs. Use the project's normal checks and review. A billing refusal cannot
  waive these requirements.
- A missing independent review or required authorization. Require a GitHub approval
  on this exact head from a human owner, member or collaborator other than the
  PR author, with no outstanding change requests. Obtain it before continuing.

## 2. Capture and test one candidate

From the repository root, choose a new private scratch path outside the repository.
Use the bundled helper throughout. It requires Python 3 and PyYAML for ship-kit projects.

```bash
python3 "${CLAUDE_SKILL_DIR}/guard.py" prepare <scratch> <owner/repo> <N> <target>
```

The helper checks PR and origin refs, commit statuses, Actions jobs and billing annotations. The head
must already contain the current base so its tree is the expected squash tree.
It writes `candidate.json` and creates a detached worktree at the exact head. Do not edit
the record. If the base needs integrating, return to the normal review process first.

Read every workflow's triggers, paths, branches and job conditions. Show the owner
which PR jobs apply and why. List push, workflow_run, scheduled, manual and release
work separately. Never execute those workflows as part of this fallback.

Run **every applicable PR job** in `<scratch>/src` using its specified runtimes, shells,
dependencies, matrices and step order. Run generated-file checks and check issue links
against current metadata. Keep environments and scratch files outside the worktree.
Use a trusted isolated environment without production credentials. Report skipped
upload, cache and comment operations. Stop for any check you cannot reproduce, failed
command, secret dependency you cannot safely provide or dirty tree.

## 3. Report and obtain approval

Write `<scratch>/results.json` with one entry per job by check-run name, including every
refused job. Set `non_production` only after confirming the integrations above.
For example, after actually running a single job:

```json
{"non_production": true, "jobs": {"test": {"result": "pass", "summary": "pytest -q, 13 passed"}}}
```

Run `python3 "${CLAUDE_SKILL_DIR}/guard.py" report <scratch>`. Check that the printed
repository, PR, target, base SHA, tested head SHA, review IDs and tree match the original record
and every job has direct evidence. Post that evidence and billing refusal in one PR
comment (`gh pr comment <N> -R <owner/repo> --body-file <file>`). Show the same report
to the owner and request its exact `merge <code>` line in chat.

**Wait for that exact reply from the owner.** The code identifies the report. It does
not authenticate a person. Never supply the code yourself, infer consent from a PR
comment or reuse an earlier approval. Consent covers only this integration merge.

## 4. Merge and verify

Recheck review, branch policy, workflow applicability and non-production settings.
Use only the owner's exact reply with the same scratch path from the repository root.

```bash
python3 "${CLAUDE_SKILL_DIR}/guard.py" merge <scratch> --approval 'merge <code>'
```

The helper rechecks evidence, checkout, refusals, remote refs and live PR, then requests
an immediate squash with the tested head as GitHub's SHA precondition. The base can
still move after the last read. Verify the returned commit's sole parent and tree
against the approved base and tested tree. Never substitute a later branch tip.

On **any drift before merge**, stop, discard the approval, prepare a fresh scratch
directory, rerun checks, refresh review and seek fresh consent. On a refusal, timeout,
unknown result or verification failure, stop and inspect the PR. Report any merged
but unverified or mismatched commit to the owner immediately. Do not retry blindly,
deploy, tag or close release work.

## 5. Close out

Report the verified merge SHA, tree, checks and deferred workflows. Remove only the
clean scratch worktree with `git worktree remove <scratch>/src`. Preserve the evidence.

Production stays with `/ship` under separate owner approval. Require its exact release
commit, tag and artifact, matching deploy run, successful smoke checks and live version
or digest before reporting production success. Stop if that evidence is unavailable.
