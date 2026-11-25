# skill-kit

One source of truth for every skill that belongs to *me* rather than to one repository.
Sibling of [ship-kit](https://github.com/sekond/ship-kit), same discipline: templates in
git, a sync script, `--check` for drift, `VERSION` and `CHANGELOG.md`.

The Ubuntu server is where skills are written. Nothing is edited on a PC, in
`~/.claude/skills/synced/`, or on claude.ai directly.

## Where a skill lives

| A skill belongs to… | Lives in | Reaches |
|---|---|---|
| one repository (`/ship`, `/issue`, `/triage`) | that repo's `.claude/skills/`, rendered by **ship-kit** | every clone: PCs, server, cloud sessions |
| me, and is plain Markdown | `universal/<name>/` here → uploaded to the **claude.ai account** | claude.ai web, phone app, Cowork, cloud sessions, and every terminal signed in with the account |
| me, and needs Claude Code features (`!` commands, `context: fork`, hooks, `paths`) | `plugins/sekond-code/skills/<name>/` here → **personal plugin marketplace** | each terminal that added the marketplace once |

Rule of thumb: start a skill in `universal/`. Move it to the plugin only when it needs a
Claude Code-only feature. Never keep two copies.

## Constraints on universal skills

claude.ai accepts only the Agent Skills spec frontmatter: `name`, `description`, `license`,
`compatibility`, `metadata`, `allowed-tools`. Any other key (`argument-hint`,
`disable-model-invocation`, `context`, …) fails the upload. `!`-command injection does not
run in synced skills. `kit.py lint` enforces this.

## Install the Claude Code-only plugin on a terminal

```text
/plugin install sekond-code --marketplace sekond/skill-kit
```

Then in `/plugin` → Marketplaces → `sekond-skills` → *Enable auto-update*.

## Commands

```bash
python3 kit.py lint                 # frontmatter, size, description quality; exit 1 on error
python3 kit.py package              # dist/<name>.zip for each universal skill
python3 kit.py check                # diff universal/ against ~/.claude/skills/synced/
python3 kit.py catalog              # regenerate catalog.md from the tree + catalog.yml
python3 kit.py status               # is this machine on the current skill-kit? changes nothing
python3 -m pytest                   # tests
```

`check` works because Claude Code downloads the account's skills to
`~/.claude/skills/synced/<name>/` on every signed-in terminal. That folder is the ground
truth for what the account currently has, so a diff against it is a free drift check. Run
it on the server after each upload.

## Publish a change

1. Edit the skill under `universal/` or `plugins/sekond-code/skills/`.
2. `python3 kit.py lint && python3 -m pytest`
3. Bump `VERSION`, add a `CHANGELOG.md` line, commit, push.
4. Universal skill: `python3 kit.py package`, upload `dist/<name>.zip` on claude.ai
   (Settings → Skills; replace the existing skill of the same name). Terminals pick it up
   on their next sync; `kit.py check` goes green.
5. Plugin skill: nothing else, except that a release which changes anything under
   `plugins/sekond-code/` also bumps `plugins/sekond-code/.claude-plugin/plugin.json`
   `version` (Claude Code updates a plugin only when this number grows). It is the plugin's own
   counter, one patch step per such release, not a copy of `VERSION`: a release that only touches
   `universal/` leaves it alone, so the two drift apart on purpose (kit 0.8.3, plugin 0.7.3).
   Marketplaces added from git auto-update when enabled.

Hand the whole setup to Claude Code with the prompts in `docs/RUNBOOK.md`. See `docs/MIGRATION.md` for the one-time setup per machine and the cleanup plan.
