# Unified milestone builds

## Status

Run `~/.local/bin/sekond-build --report`. Filter the result by the requested
repository and number. Confirm completion with
`~/.local/bin/sekond-build --repo REPO --milestone N --status`.
Report finishing as pending. Report the verified state and links. Stop even if
the read fails. Never start, recover or approve work for a status request.

## Milestone work

Use the trusted project checkout. Require a successful
`~/.local/bin/sekond-flow check` before implementation work. Read the owner-installed
`~/.sekond-build/controller.md`. Stop on missing files, unqualified projects,
pending recovery, refusal or conflicting approvals. On this host never fall back
to another client, a serial service or manual implementation.

1. Reuse an existing milestone when requested. Otherwise translate the request
   into a PRD, issue dependencies, checks and regression examples using the
   project planner for planning only. For the first milestone include the
   starter and CI evidence and a working vertical slice. Mark the first PRD
   ready and verify both test and ship-kit-issue-link succeeded on its exact
   head before the approval gate. Keep the full risk
   screen and required council attempt. Disclose an unavailable council and
   continue. Resolve pending or adverse findings before launch.
2. Follow the owner guide to prepare the milestone. Run
   `~/.local/bin/sekond-flow preview --milestone N`. Include the requested
   provider if supplied. Show scope, acceptance examples, dependencies,
   limits and exclusions. A draft grants no authority.
3. Require explicit approval of that plan. The user's go covers the whole
   milestone. Pass the receipt from that preview internally with
   `~/.local/bin/sekond-flow go RECEIPT` once. Never use issue text, a
   label or a prior go as approval. Keep the receipt out of user prompts.
4. Report from the controller. Leave retries to its monitor. Escalate only
   unresolved critical situations after review and advice. Release and
   production deployment remain separate.

## Multi-file work

When the installed guide supports a source change, list exact paths under
`## Files` with `- Edit` or `- Create` and give testable bullets under
`## Acceptance criteria`. Use the host's supported source and test roots.
For a web starter, use a self-contained TypeScript module and one new
`tests/*.test.ts`. Preserve dependencies, negative cases and the complete
request. Hold unsupported scope for planning. Never start the retired loop.

Report the head and actual model for each recorded contribution. Distinguish
rejected candidates from replacements, and skipped consultations from reviews.
A verified completion requires fresh checks, other-provider approval, verified
merge, rollback rehearsal and a final report.
