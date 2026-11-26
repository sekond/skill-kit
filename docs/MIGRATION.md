# Migration and per-machine setup

> **Historical (before 0.11.0).** This describes the old path, in which universal skills were uploaded to
> claude.ai as zip files and each terminal installed the plugin itself. Since 0.11.0 the account's `skill-kit`
> marketplace delivers both plugins everywhere; see the README.

Target: one home per skill, the Ubuntu server as the only place skills are edited, and
every surface (claude.ai web, phone app, Cowork, cloud sessions, PC 1, PC 2, server) seeing
the same set.

Order matters: get the server right first, then the account, then the other machines,
then delete the old copies. Each step is checkable.

## 0. Prerequisites

- Claude Code ≥ v2.1.273 on all three terminals (`claude --version`). Older versions don't
  sync account skills in the terminal.
- Each terminal signed in with `/login` using the claude.ai account, not an API key
  (`ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` or `apiKeyHelper` disable the sync).
- `python3 -m pip install pyyaml pytest` on the server.

## 1. Server: adopt the kit

```bash
git clone git@github.com:sekond/skill-kit.git ~/skill-kit
cd ~/skill-kit && python3 -m pytest && python3 kit.py lint
```

The 8 plain account skills are already imported into `universal/` (identical to the
account as of 2026-10-30, so `kit.py check` is green from day one). Now import whatever
else lives only on a machine. For each folder in `~/.claude/skills/` on the server (ignore
`synced/` and `.trash/`):

- plain Markdown, no `!` commands → `git mv`-style copy into `universal/<name>/`
- uses Code-only features → `plugins/sekond-code/skills/<name>/`
- belongs to one repo → that repo's `.claude/skills/` (via ship-kit if it is shared across repos)

Then `python3 kit.py lint` until green. Repeat for anything in `~/.claude/commands/`
(convert each `x.md` to `x/SKILL.md`).

## 2. Account: upload what changed

```bash
python3 kit.py package          # dist/<name>.zip
```

Nothing to upload yet for the 8 imported skills. For every skill you add or edit later,
upload its zip on claude.ai → Settings → Skills, replacing the existing skill of the same
name. Then on the server:

```bash
claude            # start a session so the sync runs, wait ~1 min, exit
python3 kit.py check
```

`check` must print `ok` for every universal skill. `unmanaged` lines are account skills the
kit doesn't own; either import them (step 1) or list them under `external:` in
`catalog.yml` with a decision.

## 3. Account: apply the cleanup decisions

Work through `catalog.md`:

- **drop** → disable the skill or plugin on claude.ai.
- **move** → the skill leaves the account for the place named in `why`, then is disabled.
- **merge** → fold the useful parts into the kit skill named in `why`, upload, then disable
  the source.

Afterwards `claude` once more and `python3 kit.py check` — the `unmanaged` list should be
empty or fully declared.

## 4. Terminals: add the marketplace (PC 1, PC 2, server)

```bash
claude plugin marketplace add sekond/skill-kit
claude plugin install sekond-code@sekond-skills        # user scope
```

In a session: `/plugin` → Marketplaces → `sekond-skills` → *Enable auto-update*. From then
on the plugin follows `main`.

Private repo: the clone uses the machine's own git credentials (SSH key in `known_hosts`,
or `gh auth login` for HTTPS). No prompt is shown, so test with `git ls-remote` first.

## 5. Terminals: delete the old copies

On each terminal, once steps 2–4 are green there:

```bash
ls ~/.claude/skills/            # should be: synced/  (and .trash/)
```

Anything else is a stale personal copy. Remove it, or move it into `~/.claude/skills/.trash/`
for 30 days if unsure. Same for `~/.claude/commands/`. A skill that exists both locally and
on the account shadows the synced one (`/name` runs the local copy), which is exactly the
drift this kit removes.

## 6. Repos: ship-kit follow-up

- Migrate `templates/.claude/commands/*.md` → `templates/.claude/skills/<name>/SKILL.md`
  (same `/ship`, `/issue`, `/status`, `/triage`; adds supporting files and loads in cloud
  sessions). Tracked as an issue on `sekond/ship-kit`.

## Steady state

| Change | You do | Check |
|---|---|---|
| universal skill edited | `lint`, bump VERSION, commit, `package`, upload zip | `kit.py check` on the server |
| plugin skill edited | `lint`, bump VERSION + plugin version, commit, push | `/plugin` shows the new version after auto-update |
| repo skill edited | ship-kit: edit template, bump, re-sync repos | `sync.py --check` in each repo |
| wondering what you have | `python3 kit.py catalog` | `catalog.md`; `/plugin` → Stats for usage and context cost |

Open `/plugin` → Stats (it replaced `/skill-doctor` and also works over Remote Control). It
lists each loaded skill with its per-session context cost, 7-day tokens, uses and last use;
never-invoked skills are the input for the next round of `drop` decisions.
