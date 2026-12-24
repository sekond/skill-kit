# skill-kit

One source of truth for every skill that belongs to *me* rather than to one repository.
Sibling of [ship-kit](https://github.com/sekond/ship-kit), same discipline: templates in
git, a sync script, `--check` for drift, `VERSION` and `CHANGELOG.md`.

The Ubuntu server is where skills are written. Nothing is edited on a PC, under `~/.claude/`, or on
claude.ai directly.

## Claude distribution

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
Claude Code-only feature. For instructions shared with Codex, follow the portable workflow below.

## Portable skills

Starting with 0.13.0, `build-guide` explains [ship-kit build contract v1](https://github.com/sekond/ship-kit/blob/main/docs/build-contract.md)
from a supplied question or plan. It cannot start a build. The controller owns provider selection, approvals
and execution. Without contract v1 support, keep the existing Claude workflow and its v2 approval scope.
Changing clients gives no additional permission.

| Owner | Input | Responsibility |
|---|---|---|
| skill-kit | `catalog.yml` → `portable` | List each shared skill once. |
| skill-kit | `portable/<name>/SKILL.md` | Define the name, description and common rules for both clients. |
| skill-kit | `claude.md` and `codex.md` beside that file | Supply invocation or tool conventions only. The Claude wrapper can add `argument-hint`, `disable-model-invocation` and `allowed-tools`. The Codex wrapper is plain text. |
| ship-kit | Repository templates | Render project rules and reserve `build`, `issue`, `review`, `ship`, `status` and `triage`. Keep project instructions under repository control. |

Use Python 3.12 and PyYAML 6.0.3. To preview both outputs locally, pick a **new** staging directory.

```bash
python3 kit.py portable --output ../skill-preview
python3 kit.py lint
python3 kit.py catalog --check
```

- Claude Code discovers `/sekond-code:build-guide` through the existing plugin at
  `plugins/sekond-code/skills/build-guide/SKILL.md`. The staged plugin file is a preview.
  Keep the existing installation. No second marketplace or account upload is needed.
- For Codex with repository skill discovery, run `python3 kit.py portable --codex-repo /path/to/project`
  on an existing, trusted project. Start a new session there and look for `$build-guide` at
  `.agents/skills/build-guide/SKILL.md`. The command checks the catalog first and refuses
  existing names, including previously generated copies. It only inspects that project's skills.
  Check other active skill locations separately for duplicate names.
- For local tests, use a temporary project. Staging and tests leave home directories, account plugins,
  `CLAUDE.md` and `AGENTS.md` alone. Neither command publishes or invokes a model.

When editing a shared skill, stage the outputs and review the diff. Copy only its generated Claude
`SKILL.md` into the matching plugin directory in this checkout, then run `python3 kit.py catalog`.
Commit the sources, generated Claude file and catalog together. Lint checks the Claude file against
the renderer. The catalog records SHA-256 over the UTF-8 Claude and Codex instructions, then any shared
helpers in manifest order, separated by zero bytes. For `build-client`, refresh the staged helper files
too. Edit `client.py` under `portable/build-client` and `build_status.py` under the `build-status` plugin
skill. Both clients get identical copies. A change to a helper, wrapper or rule requires a fresh catalog.

To update or roll back Codex, compare the installed files with a fresh preview of the installed
revision. Move only matching generated folders to a backup outside discovery. Resolve any local edits
before proceeding. Run the desired revision's installer or leave the folders backed up for Claude-only
use. Restart the client. For Claude, revert the corresponding change through the usual PR process.
Keep active builds on their approved controller and reconcile them before changing versions.

## Routed builds

Use `/sekond-code:build-client` in Claude Code and `$build-client` in Codex.
Since 0.14.1 both wrappers validate the exact model and role choices in the
controller response. The optional [ship-kit registry](https://github.com/sekond/ship-kit/blob/main/docs/routed-controller.md#optional-shared-model-registry)
stays with the owner. Clients receive the same concrete proposal for inline and shared policies.
Use these only from an owner-trusted integration checkout with routing enabled, controller v1
at `scripts/build_client.py` and a compatible v3 approval workflow. Verify the installed helper
against the reviewed kit before use. Never run project code from a proposed change.
Project-specific `/build` stays with ship-kit.

| Action | Claude Code | Codex |
|---|---|---|
| Read-only preview | `/sekond-code:build-client preview 7 --prefer codex` | `$build-client preview 7 --prefer codex` |
| Plan | `/sekond-code:build-client plan 7 --only claude --challenge` | `$build-client plan 7 --only claude --challenge` |
| Inspect approval | `/sekond-code:build-client verify 7` | `$build-client verify 7` |
| Approved start | `/sekond-code:build-client start 7 --approval DIGEST` | `$build-client start 7 --approval DIGEST` |
| Read status | `/sekond-code:build-client status 7` | `$build-client status 7` |
| Approved recovery | `/sekond-code:build-client recover 7 --approval DIGEST --run RUN` | `$build-client recover 7 --approval DIGEST --run RUN` |

Use the exact approved 64-character digest and the current 32-character run ID. The client
forwards validated tokens to the controller using a subprocess argument list. A digest identifies a
proposal. Only explicit owner consent, current controller evidence and the approved ref authorize work.
Review the model routes and input boundaries per role, risk and checks for every issue. An
unconfirmed start requires inspection before any retry. Status reads neither arm the watcher nor
consume reminders. A null metric means unknown. A missing or mismatched journal or GitHub result
leaves completion unconfirmed. Keep alerts in the current session. Extended wake-up and cost
validation remain in [ship-kit #160](https://github.com/sekond/ship-kit/issues/160).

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

1. Edit the skill under `plugins/sekond/skills/` or `plugins/sekond-code/skills/`. For a generated skill,
   edit its portable sources and refresh the Claude file as described above.
2. Bump `VERSION`, add a `CHANGELOG.md` line and run `python3 kit.py catalog`.
3. Run the checks below, commit, open a PR to `main` and wait for `skill-kit-ci` on its latest commit before merging.
4. Nothing else is expected. The plugins carry no `version`, so that an installation follows the commits of
   `main`; Claude Code's docs say so for plugins a terminal installs itself, and for the claude.ai side they
   only say that marketplace plugins "update from their source" (to be confirmed with the first commit after
   0.11.0). `python3 kit.py status` in a new session shows whether a change has arrived. If it has not, press
   **Check for updates** on the marketplace on claude.ai.

## Pull request checks

Every pull request to `main`, including a draft or documentation change, runs
`skill-kit-ci` on GitHub-hosted Linux with Python 3.12. To reproduce it in a clean virtual environment, run

```bash
python3 -m pip install pytest==9.1.1 PyYAML==6.0.3
python3 kit.py lint
python3 kit.py catalog --check
python3 -m pytest -q
```

The monitor tests use a fake journal. No live account or server is needed. CI checks the committed
catalog without rewriting it. For a stale catalog, regenerate it locally and commit the diff.
For an infrastructure failure, rerun failed jobs in Actions. Check the latest commit again with
`gh pr checks <PR> --watch`.

The repository administrator manages the rule for `main`. Require a PR and the GitHub Actions
check `skill-kit-ci` after its first successful run. Before changing the rule, save the current
ruleset and branch protection settings. To roll back, restore that snapshot or disable only the
new rule if there was no previous one. Preserve all unrelated restrictions.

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
