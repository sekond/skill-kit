# Changelog

## 0.19.0 — 2026-12-28

- `build-queue` works in repositories whose work branch is not the default branch: a `branch: <name>` line in `.github/owner-merge-paths` names it, pull requests go there and nowhere else, and the queue closes the issue itself after such a merge. The file is read from GitHub on the default branch and on `develop`; copies that disagree about the branch stop the run. `check: <name> for <path>` requires a check only when that part of the repository changed; one plain `check:` line stays mandatory. The queue pushes only to an issue's own branch. An empty queue posts no comment. A blocked issue's comment carries the open blocking findings, and a later run reads them.

## 0.18.1 — 2026-12-28

- `build-queue`: a note that the reviewer itself marked as not blocking no longer holds a pull request. Blocking findings still must be fixed or withdrawn by the reviewer, and open notes are quoted in the pull request comment and the report. The first real run left an approved, green pull request open for three optional notes.

## 0.18.0 — 2026-12-27

- New skill `sekond-code:build-queue`: work a repository's `ready` issues unattended. Each issue is built with `checked-build`; its pull request is merged only when the checks are green on the commit the reviewer approved and the change touches nothing kept for the owner (the paths in `.github/owner-merge-paths`, CI and release files, dependencies, sign-in, secrets, money), as judged by the reviewer and the author both. Everything else stays an open pull request, and a repository without that file, or without a `check:` line in it naming its test check, gets no automatic merge.
- `checked-build`: the reviewer names the commit it read.

## 0.17.0 — 2026-12-27

- New skill `sekond-code:checked-build`: build one change with the checks inside the session. Acceptance tests first, a fresh agent on another model challenges the plan and reviews the result, deliberate defects prove the tests, the real program is run, and the owner gets a pull request with what was and was not checked. It needs no ship-kit build loop and merges nothing.

## 0.16.0 — 2026-12-25

- Route qualified TypeScript web starters through private admission and sealed multi-file review. Distinguish imported code from verified provider work.

## 0.15.2 — 2026-12-25

- Connect new-app to the qualified Python CLI starter and retain first-PRD checks before admission (#62).

## 0.15.1 — 2026-12-25

- Check the verified owner controller and remote project baseline before milestone work. Keep template checks for standalone issues and initial adoption (#62).
- Compare the active Claude plugin when multiple synced generations exist. Treat an unresolved selection as unknown.

## 0.15.0 — 2026-12-25

- Route dev, new-app and build-status through the shared milestone controller on migrated hosts (#62).

## 0.14.1 — 2026-12-24

- Check concrete model IDs, provider restrictions, effort, role ranks and input lists in both build clients before displaying or authorizing a proposal (#60).

## 0.14.0 — 2026-12-24

- Add `build-client` for routed ship-kit launch, approval checks, risk guidance and recovery from either client (#55, #56).
- Match status to the owner service, event history and GitHub summary. Deduplicate routed notices, remove implicit scheduling and keep alerts in the session (#57).

## 0.13.0 — 2026-12-24

- Stage and validate shared Claude Code and Codex instructions in a new directory. Add a read-only `build-guide` for ship-kit contract v1 and check both outputs for drift (#54).

## 0.12.6 — 2026-12-24

- Continue to plan approval when /build records a council outage. Keep pending reviews and objections visible until resolved.

## 0.12.5 — 2026-12-23

- Require the root-managed serial service running as the logged-in owner. Reject older launch checks and fallback commands.
- Read `.build/current-run.json` in the owner's checkout. Follow only the owner's serial system units, replay journal history after upgrades and flag coverage gaps in chat.

## 0.12.4 — 2026-12-23

- Require the dedicated ship-kit isolation check before unattended launch and host readiness. Read current run evidence from a read-only service export for isolated builds.
- Report stale watches, journal gaps and failed notification hooks in chat. Preserve serial attempt IDs on replay and clarify which hourly check consumes the morning reminder (#36).

## 0.12.3 — 2026-12-23

- Screen risk before sizing in `/dev`. Route sensitive or uncertain work to `/build`, check the rendered gates before handoff and require independent approval for eligible local billing exceptions (#46).
- Match `/build-status` to the current systemd invocation and a single run-marked summary on the exact tracking issue. Report unconfirmed results for interrupted retries and incomplete evidence (#47).

## 0.12.2 — 2026-12-23

- Bind local billing fallback to owner-approved checks, PR, base, head and tree. Verify the resulting squash commit and leave deployments to `/ship` (#43).
- Bootstrap a working PR test before the first build gate. Require safe integration and placeholder release guards before pushing a new project (#44).

## 0.12.1 — 2026-12-23

- Check both plugins, the committed catalog and the full Linux suite on every PR to main (#39).
- Compare synced paths with Git using forward slashes so an identical Windows checkout reports no drift.

## 0.12.0 — 2026-12-11

- New `sekond-code:server-audit`: a read-only security audit of the homeserver. Bundled scripts collect
  exposure (listeners by scope, published ports, Tailscale Serve/Funnel including sidecar nodes), container
  risk, host updates, accounts/SSH, secret hygiene (locations only) and build-unit isolation. The owner runs
  the Lynis/ufw/sshd root checks, the Trivy image scan (0.76.2, pinned by digest) and the CIS Docker Benchmark
  (docker-bench-security v1.6.1, built from the tag) because they need sudo or the docker socket. Reports go
  to `~/audits/<date>-server-audit.md`, compared with the previous one. No public skill covered this host
  (researched on skills.sh 2026-12-11); the Docker steps credit mukul975/Anthropic-Cybersecurity-Skills in
  `NOTICE`.

## 0.11.3 — 2026-12-01

- `LICENSE`: the kit is MIT-licensed (copyright Sebastian Knödel).
- `NOTICE`: lists the third-party skills with source, licence and copyright: coreyhaines31/marketingskills
  (`ai-seo`, `content-strategy`, `offers`, `pricing`, `seo-audit`, `prospecting`, `copywriting`), Profound's
  skills-marketing-library (part of `copywriting`), mattpocock/skills (`grill-me`), vercel-labs/skills
  (`find-skills`), vercel-labs/agent-skills (`web-design-guidelines`), Leonxlnx/taste-skill (`minimalist-ui`),
  all MIT, and anthropics/skills (`frontend-design`, Apache-2.0, with its `LICENSE.txt`).
- README: a License section that links both.

## 0.11.2 — 2026-11-26

Follow-ups from the reviews of #33 and #30 (#34, #31).

- `setup.sh` counts the account's copy of a plugin the way `kit.py status` does: in the live account folder (the
  one existing folder the `.bucket-<folder>` markers name, else the only folder), a synced `plugin.json` of that name whose meta file names the marketplace `skill-kit`. It handles both plugins,
  removes each terminal copy whose account copy has arrived, and removes the `sekond-skills` marketplace once a
  working `claude plugin list` shows no plugin of it left; a failing removal no longer stops the script.
- `kit.py status` reads the live account folder, the one the `.bucket-<folder>` marker names. Before, several
  folders (a leftover sign-in) meant exit 2 on every run.
- README: the rule is per plugin, and the uninstall command comes with its condition.
- `build-monitor`: `--summary` reports no `quiet_min` where no build user writes status lines, so the hourly check
  no longer raises `quiet` every hour on the homeserver. The serial loop's alerts (blocks, run ends) are kept for
  a day as `recent`, and `--summary` reports `morning` from 09:00 Berlin time until the hourly check
  (`--summary --hourly`) has seen it, when it lists those that wait for the owner. Without a build user the old
  dispatcher's statuses and `gap-*` alerts are no longer reported, and `ready?` answers from the open alerts
  alone. The hourly listing marks alerts that wait for the owner. The "about to be removed" note is gone: the monitor is where the serial
  loop's notices are relayed.

## 0.11.1 — 2026-11-26

- Imported `frontend-design` (anthropics/skills, Apache-2.0, commit e4bb5d9) into the `sekond` plugin with its
  `LICENSE.txt`, so it reaches every surface as `sekond:frontend-design`. `taste-skill` (Leonxlnx/taste-skill) is
  not imported: its main skill is a 36 MB Node/Chrome toolchain with a Stop hook, not plain Markdown; only
  `minimalist-ui` from that repo is in the kit.

## 0.11.0 — 2026-11-26

One channel for every skill. The claude.ai account has this repository added as a plugin marketplace, and syncs
its plugins to chat (web, desktop, mobile), Cowork, Claude Code terminals and cloud sessions. A push to `main` is
the release; nothing is uploaded or installed per machine.

- New plugin `sekond` with the skills for every surface: the former `universal/` skills, among them
  `copywriting`, `minimalist-ui` and `prospecting`, which were never uploaded to the account, and
  `research-led-design`, which was on the account but not in the kit. They are called `sekond:<name>` now.
- `sekond-code` stays for the skills that need Claude Code.
- Neither plugin carries a `version` any more, so that installations follow the commits of `main` (expected;
  whether claude.ai picks up a commit without a version change is to be confirmed after this release). The
  separate plugin counter is gone.
- `kit.py status` reads what the account synced to this machine and compares each plugin's skills with
  `origin/main` (a `SKILL.md` by its parsed frontmatter and body, because claude.ai writes the YAML out again).
  It names a plugin the account did not sync, a synced copy that is behind, a plugin a terminal also installed
  itself (that copy takes precedence, so the account's updates do not arrive there), and uploaded account
  skills that duplicate the plugin. A terminal that syncs no account plugins at all gets exit 2.
- Removed: `kit.py package`, `kit.py check`, `dist/`, `post-setup.sh`, and the terminal's own marketplace install in
  `setup.sh`.
- `catalog.md` no longer counts `__pycache__` files (#31).

## 0.10.3 — 2026-11-26

- `build-monitor` (plugin 0.7.10): nothing is pushed to the phone any more. Critical alerts are relayed in the
  monitor chat only, marked `**Needs you:**` when they wait for the owner; the hourly check lists alerts that have
  been open for more than an hour; the night rule and the `PushNotification` tool are gone. The owner's decision of
  2026-11-26, which replaces the phone channel of sekond/ship-kit#159.

## 0.10.2 — 2026-11-25

- `dev` (plugin 0.7.9): step 0 switches to the repository's integration branch (`integration_branch` in
  `.ship-kit.yml`, default `main`) instead of `main` by name, so a repository that builds on `develop` is read and
  prepared from it; the preparation PR targets that branch; in step 2a it is shown with the two notes 2b puts at
  its gate, and a PR with no check at all after five minutes stops the run (#28).

## 0.10.1 — 2026-11-25

- `dev` (plugin 0.7.8): kit-status's `next: bin/kit-update would skip …` goes to the owner like the other
  non-command `next:` lines; in step 2a, declining the ship-kit preparation, or a kit check that stops it, ends
  the run (#26).

## 0.10.0 — 2026-11-25

- `kit.py status` says, without changing anything, whether this machine is on the current skill-kit: the checkout
  against origin, the installed `sekond-code` plugin against the published one, the account skills against
  `universal/` (what `kit.py check` compares), and whether the outside skills a ship-kit build uses are present
  (`to-spec`, `impeccable`, and the account plugin `humanizer` under `plugins/synced/`).
  Each line that is not current names its fix. Exit 0 current, 1 something to do, 2 cannot tell (a failed
  fetch, no synced account folder, an unreadable published plugin version).
- `dev` (plugin 0.7.7): runs `~/repos/ship-kit/bin/kit-status` (sekond/ship-kit#283) and `kit.py status` before
  the size gate. A repository behind the kit gets `bin/kit-update` once; anything else goes to the owner. skill-kit
  lines never block. Both outcomes go into the report and the build's `Kits` gate line. The build-readiness
  check uses kit-status in place of `sync.py --check`.

## 0.9.2 — 2026-11-20

- `build-monitor`: `watch.py` also relays lines from the serial loop's system unit. Since
  sekond/ship-kit#243 (#260, sekond/claude-config `build-unit-system`) `claude-build-serial@<repo>` is a
  system unit with `User=<owner>`, whose lines carry `_SYSTEMD_UNIT`, not `_SYSTEMD_USER_UNIT`. That
  field counts only when an entry has no user unit, because a user unit's process carries its manager
  `user@<uid>.service` there, and only for `claude-build-serial@` units.
- `build-status`: reads the installed system unit `claude-build-serial@<repo>` and the `systemd-run`
  fallback `claude-build-serial-<repo>`. Until now it read only the fallback.

## 0.9.1 — 2026-11-20

- `build-monitor`: `watch.py` also follows the owner's own journal, where the serial loop's
  `claude-build-serial@<repo>` units write their block and run-end alerts (sekond/ship-kit#256,
  #257). Both users' lines come through one `journalctl` query and one cursor. Without a
  `claude-build` user it follows the owner alone and raises no `quiet` alert, since only that
  user's timer writes `status` lines.

## 0.9.0 — 2026-11-18

The new build process (owner's decision of 2026-11-18, sekond/skill-kit#19): builds are for new
projects and multi-issue jobs; one milestone is one run of ship-kit's serial loop
`scripts/build_serial.py`, started by the repo's `/build` after the owner's `go` as the owner's own
user unit `claude-build-serial-<repo>`. No second Unix user, autostart timer, contract page,
monitor chat or push channel.

- `dev`: starts with a size gate. A small change (fewer than three issues, no new project) goes to
  one `/issue` session in the repo; a new project or a multi-issue job goes to the repo's `/build`.
  The owner overrules in one word. The readiness check looks for `scripts/build_serial.py` and
  `build.required_checks`.
- `new-app`: no `build.workers`, no monitor-chat text, one milestone per `/build` run; it names
  `build.required_checks` and hands over to `/build`.
- `build-status` is back, reading the serial loop: `systemctl --user is-active`, `journalctl --user`
  for `claude-build-serial-<repo>`, `<repo>/.build/logs` and the tracking issue's summary comment.
- `build-monitor` stays for now, with a notice at its top that it belongs to the old dispatcher and
  will be removed after one real Wattlas milestone has run through the new loop.
- A test fails when a skill other than `build-monitor` mentions `claude-build-setup`, `autostart`
  or `ntfy`.

## 0.8.4 — 2026-11-18

- README: the plugin manifest `version` is the plugin's own counter, bumped when a release changes
  `plugins/sekond-code/`, not a copy of `VERSION` (0.7.3 next to kit 0.8.3 is correct). A test now
  checks that it is a valid version and that the marketplace entry points at the manifest.

## 0.8.3 — 2026-11-17

- `dev` and `new-app` no longer set up an ntfy topic in `~/.config/claude-build/notify_url` or
  point to `build.py notify-test`. The owner ruled out push apps (sekond/ship-kit#159), and
  ship-kit 1.54.0 (sekond/ship-kit#221) removes the push channel. Build events reach the phone
  only through the build monitor chat.

## 0.8.2 — 2026-11-15

- `build-monitor`: the `quiet` alert's command is one the owner's account can run
  (`journalctl _UID=<build user> _SYSTEMD_USER_UNIT=claude-build-autostart.service`), not `systemctl --machine`,
  which it is refused (#15).

## 0.8.1 — 2026-11-14

- `build-monitor`: `--summary` takes `waits_owner` from ship-kit's status line (1.46), so an
  alert already open when the monitor starts is still pushed at night. A `journalctl` that fails
  twice in a row (lost `adm` access, say) raises one `watch` alert instead of a later `quiet`
  that blames the build timer. From the review of #13.

## 0.8.0 — 2026-11-14

- `build-monitor` (plugin): turns a chat into the build monitor, the one place where the owner
  follows every build on the homeserver (sekond/ship-kit#159, #12). `watch.py` follows the build
  user's journal for ship-kit's monitor lines, resumes from a saved cursor, keeps `status` lines
  out of the chat, and raises a `quiet` alert when the build user's timer has written nothing
  for 11 minutes. The chat relays routine lines, pushes critical alerts through the Claude app
  (with a night rule), re-arms itself from an hourly scheduled task, and answers `status` and
  `ready?`. Report only. Only lines from the build's own units count; a backlog after an outage is
  not relayed as news; a cursor the journal dropped is said once. Needs ship-kit 1.45 on the build
  side (1.46 for the retro's issue references).
- `build-status` is removed: it read the owner's own clone, which is stale since builds run as
  `claude-build` (#11). `/dev` points to `/sekond-code:build-monitor status`.

## 0.7.1 — 2026-11-10

- `universal/humanizer` is removed again: the account's Anthropic Directory humanizer plugin
  already reaches every signed-in terminal (`~/.claude/plugins/synced/`), the build machine
  included, so a kit copy only adds a second skill with the same name. The catalog keeps the
  plugin, and ship-kit's build roles call it as `humanizer:humanizer`.

## 0.7.0 — 2026-11-10

- `universal/humanizer`: the kit's own humanizer. Rewrite mode returns the text without AI
  tells and keeps every fact, number, name and claim; review mode lists tells with a plainer
  version and, in a build, classifies them as blocking (prominent UI text, README first
  screen, untrue claims) or polish (follow-up). `references/tells.md` holds the catalogue
  (bans and caps, English and German, UI text). It replaces the Anthropic Directory
  humanizer plugin, which the catalog now marks to drop after the upload, and is what
  ship-kit's worker and reviewer roles call.

## 0.6.0 — 2026-11-10

- `dev` and `new-app` set up the machine's push channel once (`~/.config/claude-build/notify_url`,
  a random ntfy topic) and tell the owner how to subscribe, so parks, pauses and finished
  milestones reach the phone (sekond/ship-kit#62; ship-kit ≥ 1.18.0 reads the file).

## 0.5.1 — 2026-11-09

- `build-status` and `dev` find a repo folder whatever the case you type (`wattlas` →
  `~/repos/Wattlas`). ship-kit 1.13.1 names the build service after the folder's real case;
  `build-status` checks both the new and the old lowercase service name.

## 0.5.0 — 2026-11-09

- `plugins/sekond-code/dev`: `/dev <repo> <request>` from any homeserver session runs any
  development request — feature, improvement, fix, extension — through the autonomous build of
  an existing app. It finds or clones the repo, prepares it for the build once (areas, `build:`
  block with `verify_main`, `try_it`, council; sync and labels, in a PR merged at the gate),
  maps the code the request touches, then follows the repo's `/build` (ship-kit ≥ 1.13.0), which
  sizes it as small, feature or big. A repo that does not exist goes to `new-app`.
- `new-app` points to `/dev` when the repo already exists.

## 0.4.2 — 2026-11-09

- `new-app`: plans a roadmap of milestones (ship-kit ≥ 1.7.0) instead of a single `v1`, starts
  them in order, and reports the milestones page as the place to follow progress.

## 0.4.1 — 2026-11-09

- `plugins/sekond-code/build-status`: `/build-status <repo>` from any homeserver session (the
  `server` session included) prints a build's status board, whether its dispatcher is running,
  and the unpark command for parked issues. Repo skills such as `/status` exist only inside the
  repo's own session; this one does not.

## 0.4.0 — 2026-11-08

- `plugins/sekond-code/new-app`: one command from any session on the homeserver (the `server`
  session, typically) to a running autonomous build of a new application — grill the idea,
  create `sekond/<name>` with ship-kit (`.ship-kit.yml` with areas and a `build:` block,
  `CLAUDE.md`, changelog, version), sync, push, labels, start its Remote Control session at
  once, then follow the new repo's `/build` skill from this session through the one `go`.
  Needs ship-kit ≥ 1.5.0 and claude-config's `rc-up.sh`.

## 0.3.5 — 2026-11-01

- `setup.sh`: stale skills are moved without the trailing slash. Git Bash on Windows refused `mv 'name/'` for a junction ("Not a directory"), so setup stopped at the first linked skill.
- Imported from PC 1: `prospecting` and `copywriting` (coreyhaines31/marketingskills) and `minimalist-ui` (Leonxlnx/taste-skill) into `universal/`, as installed; `local-merge` into `plugins/sekond-code` (terminal-only: runs CI jobs, merges and deploys).

## 0.3.4 — 2026-11-01

- `caveman` removed from claude.ai: catalog records it, runbook step dropped.

## 0.3.3 — 2026-11-01

- Imported `phase-brief` (new account skill, 2026-10-31) into `universal/`; `kit.py check` no longer reports it as unmanaged.

## 0.3.2 — 2026-10-30

- Docs, `setup.sh`, catalog: `/skill-doctor` moved into `/plugin` → Stats (works over Remote Control too).

## 0.3.1 — 2026-10-30

- `kit.py check` reads the per-account folder newer Claude Code versions create under `~/.claude/skills/synced/` (`<account>_<org>/` with `manifest.json`); before, every skill showed as MISSING.

## 0.3.0 — 2026-10-30

- Imported server-local skills: `fact-check` and `wattlas-linkedin-draft` into `plugins/sekond-code`, `find-skills` into `universal/`.
- `post-setup.sh [--dry-run]`: shell version of the manual "enable auto-update" and "/skills" steps.
- `setup.sh`: new `KEEP_LOCAL` list. `impeccable` (settings.json hooks, 24 MB), `video-lens` and `video-lens-gallery` (locate scripts under `~/.claude/skills`) are no longer moved aside. `caveman` stays out of the kit (duplicate of the account plugin, catalog decision: drop).

## 0.1.0 — 2026-10-30

- Imported the 8 plain account skills into `universal/` (my-writing-style, grill-me, offers, pricing, content-strategy, seo-audit, ai-seo, web-design-guidelines). `verify-market-data` and `verify-scoring` are deprecated: drop from the account, no repo copy.
- Scaffold: `kit.py` with `lint`, `package`, `check`, `catalog`; tests.
- `plugins/sekond-code` marketplace for Claude Code-only skills (empty).
- `catalog.yml` / `catalog.md` seeded with the inventory as of 2026-10-30 and the
  keep / merge / move / drop decisions.
- `docs/MIGRATION.md`: per-machine setup and cleanup order.
