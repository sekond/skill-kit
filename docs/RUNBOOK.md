# Runbook for Claude Code

> **Historical (before 0.11.0).** This describes the old path, in which universal skills were uploaded to
> claude.ai as zip files and each terminal installed the plugin itself. Since 0.11.0 the account's `skill-kit`
> marketplace delivers both plugins everywhere; see the README.

Paste the matching prompt into a Claude Code session started in your home directory
(`cd ~ && claude`). Use the server prompt first; the PC prompt only after the server is
green. Each prompt is self-contained.

---

## Prompt A: Ubuntu server (run first)

```text
You are setting up my skill management on this machine, the Ubuntu server, which is the
primary machine. The repository sekond/skill-kit holds my skills; its README and
docs/MIGRATION.md explain the model. Work through the phases in order. Ground rules:

- Never delete files. Anything you take out of ~/.claude goes to
  ~/.claude/skills-backup/<timestamp>/ (setup.sh does this).
- Run every script with --dry-run first and show me its output before the real run.
- Stop and report on the first failing step; do not improvise workarounds.
- Commit with clear messages and push to main of sekond/skill-kit. For sekond/ship-kit,
  never push to main: branch, open a PR, wait for my "merge".
- At the end, give me a short table of each phase: done / skipped / needs me.

PHASE 1 — Prerequisites
1. `claude --version` must be >= 2.1.273; if not, run `claude update` and tell me to restart.
2. Check that ANTHROPIC_API_KEY, ANTHROPIC_AUTH_TOKEN and CLAUDE_CODE_OAUTH_TOKEN are unset
   in this shell and in ~/.bashrc, ~/.profile, ~/.zshrc. If any is set, show me the line
   and ask before commenting it out: it stops my claude.ai skills from syncing here.
3. `git ls-remote git@github.com:sekond/skill-kit.git` must work (else try HTTPS with
   `gh auth status`). If neither works, stop and tell me.

PHASE 2 — Kit checkout
4. Clone sekond/skill-kit to ~/skill-kit (or `git pull --ff-only` if it exists).
5. In ~/skill-kit run `python3 -m pytest -q` and `python3 kit.py lint`. Both must pass.

PHASE 3 — Rescue local skills before the cleanup
6. Run `bash ~/skill-kit/setup.sh --dry-run` and show me the output.
7. For every folder it would move out of ~/.claude/skills/ and every file in
   ~/.claude/commands/: read it, then classify it:
   a) still useful and plain Markdown → copy into ~/skill-kit/universal/<name>/
   b) still useful but uses !`cmd` injection, context: fork, hooks, paths,
      disable-model-invocation or argument-hint → copy into
      ~/skill-kit/plugins/sekond-code/skills/<name>/
   c) belongs to one repository → leave it; list it for me (it belongs in that repo via ship-kit)
   d) obsolete, or a duplicate of a skill already in universal/ or catalog.yml → leave it
   Show me the classification as a table and wait for my OK before copying anything.
   Convert command files (x.md) to skills (x/SKILL.md). Fix lint errors with
   `python3 kit.py lint` until clean.
8. If anything was added: bump VERSION (minor) and the version in
   plugins/sekond-code/.claude-plugin/plugin.json, add a CHANGELOG.md line, run
   `python3 kit.py catalog`, `python3 -m pytest -q`, `claude plugin validate .`, commit, push.

PHASE 4 — Real setup
9. Run `bash ~/skill-kit/setup.sh`. It adds the sekond-skills marketplace, installs
   sekond-code@sekond-skills, backs up stale local skills, triggers the account sync and
   runs `kit.py check`.
10. If `kit.py check` shows MISSING or DRIFT for a universal skill: run
    `python3 kit.py package` and tell me exactly which dist/<name>.zip files to upload on
    claude.ai (Customize → Skills → Add, replacing the same name). You cannot upload them.
11. Verify: `ls ~/.claude/skills/` shows only synced/ (plus .trash/ if present);
    `claude plugin list` shows sekond-code@sekond-skills enabled;
    `claude plugin marketplace list` shows sekond-skills.

PHASE 5 — ship-kit issue #21 (commands → skills)
12. Clone sekond/ship-kit to ~/ship-kit, read its README and issue #21
    (`gh issue view 21 -R sekond/ship-kit`). Propose a short plan and wait for my OK.
13. On branch issue-21-skills-format: move templates/.claude/commands/<name>.md to
    templates/.claude/skills/<name>/SKILL.md; make sync.py render there and delete the old
    .claude/commands/<name>.md in target repos; update tests; bump VERSION to 1.4.0; add a
    CHANGELOG line. Run the test suite.
14. Push the branch and open a PR that closes #21. Do not merge, and do not re-sync the
    other repositories; I will do that per repo after the merge.

PHASE 6 — Hand back to me
15. List what only I can do, exactly:
    - in this Claude Code session: `/plugin` → Marketplaces → sekond-skills → Enable auto-update
    - `/skills` → confirm the universal skills show under "claude.ai sync"
    - `/plugin` → Stats: skill usage and context cost (replaces `/skill-doctor`)
    - upload any zips from step 10
    - review and merge the ship-kit PR
```

---

## Prompt B: PC 1 and PC 2 (after the server is green)

```text
Set up my skill management on this machine. The server is already done; this machine
only consumes. Rules: never delete files, dry-run first and show me the output, stop on the
first failure, no commits to any repository.

1. `claude --version` >= 2.1.273 (else `claude update`). Check ANTHROPIC_API_KEY,
   ANTHROPIC_AUTH_TOKEN, CLAUDE_CODE_OAUTH_TOKEN are unset in the shell and shell profiles;
   ask before changing any profile line.
2. Clone sekond/skill-kit to ~/skill-kit (or pull).
3. Run `bash ~/skill-kit/setup.sh --dry-run` and show me what it would move out of
   ~/.claude/skills/ and ~/.claude/commands/. For each item, say whether an equivalent
   already exists in ~/skill-kit/universal/ or plugins/sekond-code/skills/. If something
   useful has no equivalent, stop and tell me: it must be added on the server, not here.
4. After my OK run `bash ~/skill-kit/setup.sh` and show the `kit.py check` result.
5. Tell me to run `/plugin` → Marketplaces → sekond-skills → Enable auto-update and
   `/skills` in this session.
```

---

## What the prompts cannot do

Claude Code has no access to claude.ai settings and cannot type slash commands into its own
session. That leaves you with: zip uploads, plugin removal on claude.ai, the auto-update
toggle, `/skills`, `/plugin` → Stats, and merging the ship-kit PR. Each prompt ends by listing
exactly these.
