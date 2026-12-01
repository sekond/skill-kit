# skill-kit

One source of truth for every skill that belongs to *me* rather than to one repository.
Sibling of [ship-kit](https://github.com/sekond/ship-kit), same discipline: templates in
git, a sync script, `--check` for drift, `VERSION` and `CHANGELOG.md`.

The Ubuntu server is where skills are written. Nothing is edited on a PC, under `~/.claude/`, or on
claude.ai directly.

## One channel

This repository is a plugin marketplace, and the claude.ai account has it added (Customize → Plugins →
Add marketplace → `sekond/skill-kit`, with **Sync automatically** on). The account syncs its plugins to
every surface: chat on the web, desktop and mobile, Cowork, Claude Code terminals and Claude Code cloud
sessions. A push to `main` is the release. There is nothing to upload, package or install per machine.

| A skill belongs to… | Lives in | Reaches |
|---|---|---|
| one repository (`/ship`, `/issue`, `/triage`) | that repo's `.claude/skills/`, rendered by **ship-kit** | every clone: PCs, server, cloud sessions |
| me, and should work everywhere | `plugins/sekond/skills/<name>/` | every surface, as `sekond:<name>` |
| me, and needs Claude Code features (`!` commands, `context: fork`, hooks, `paths`) | `plugins/sekond-code/skills/<name>/` | the same channel, as `sekond-code:<name>`; it only does something in Claude Code |

Rule of thumb: start a skill in `plugins/sekond`. Move it to `plugins/sekond-code` only when it needs a
Claude Code-only feature. Never keep two copies.

## Constraints on `plugins/sekond`

Its skills must work in a plain chat, so they use only the Agent Skills spec frontmatter: `name`,
`description`, `license`, `compatibility`, `metadata`, `allowed-tools`. No Claude Code keys
(`argument-hint`, `disable-model-invocation`, `context`, …) and no `!`-command injection.
`kit.py lint` enforces this.

## Commands

```bash
python3 kit.py lint                 # frontmatter, size, description quality; exit 1 on error
python3 kit.py catalog              # regenerate catalog.md from the tree + catalog.yml
python3 kit.py status               # is this machine on the current skill-kit? changes nothing
python3 -m pytest                   # tests
```

`status` reads what the account synced to this machine (`~/.claude/plugins/synced/`) and compares each
plugin's skills with `origin/main`. Because every surface gets the same synced copy, that is the check
for "up to date everywhere". It also names a plugin a terminal installed a second time by itself, and
individually uploaded account skills that duplicate the plugin.

## Publish a change

1. Edit the skill under `plugins/sekond/skills/` or `plugins/sekond-code/skills/`.
2. `python3 kit.py lint && python3 -m pytest`
3. Bump `VERSION`, add a `CHANGELOG.md` line, `python3 kit.py catalog`, commit, open a PR, merge.
4. Nothing else is expected. The plugins carry no `version`, so that an installation follows the commits of
   `main`; Claude Code's docs say so for plugins a terminal installs itself, and for the claude.ai side they
   only say that marketplace plugins "update from their source" (to be confirmed with the first commit after
   0.11.0). `python3 kit.py status` in a new session shows whether a change has arrived. If it has not, press
   **Check for updates** on the marketplace on claude.ai.

## Once per account, in the browser

- Add the marketplace and install both plugins (above). The repository is private: the dialog asks to
  connect GitHub and to give the Claude GitHub App access to it.
- Delete individually uploaded skills that the plugin now carries (Customize → Skills); `kit.py status`
  lists them.

A terminal that still has `sekond-code@sekond-skills` from `claude plugin install` keeps running that copy: it
takes precedence, the account's copy is not loaded there, and its updates do not arrive. Once the account's copy
of `sekond-code` is on that machine (`kit.py status` says so), remove the terminal's with
`claude plugin uninstall sekond-code@sekond-skills`, and once no plugin of it is left,
`claude plugin marketplace remove sekond-skills`. `setup.sh` does this under the same condition as `kit.py status`
(a copy from the marketplace `skill-kit` in the live account folder); claude-config's bootstrap stopped installing
the copy with sekond/claude-config#21 and applies the same condition since sekond/claude-config#22. Where the
account's copy has not arrived, the terminal keeps its own copy.

Several account folders under `~/.claude/plugins/synced/` (a leftover of an earlier sign-in) are fine:
`kit.py status` reads the one the `.bucket-<folder>` marker beside them names.

A new terminal needs `bash setup.sh` once (it removes a terminal-installed copy when the account's copy has
arrived, and ends with `kit.py status`).
`docs/RUNBOOK.md` and `docs/MIGRATION.md` describe the upload path from before 0.11.0 and are kept as history.

## License

MIT, see [LICENSE](LICENSE). Skills adapted from other collections keep their own licences; [NOTICE](NOTICE)
lists each one with its source, licence and copyright holder.
