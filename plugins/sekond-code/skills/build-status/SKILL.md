---
name: build-status
description: Show how a serial build (ship-kit scripts/build_serial.py) of any repo under ~/repos is going, from whatever session you are in — is the unit running, the last log lines, the tracking issue's summary, blocked issues. Use when the user asks how a build is going, "build status", "what is the build doing", or names a repo and wants its progress.
argument-hint: "<repo>  (folder name under ~/repos; omit to list repos with a build running)"
disable-model-invocation: true
allowed-tools:
  - Bash
  - Read
---

# Build status: $ARGUMENTS

Read-only. Report, do not fix, do not restart anything.

If `$ARGUMENTS` is empty, list the running builds and stop:

```bash
systemctl --user list-units 'claude-build-serial-*' --no-legend
```

Otherwise:

```bash
R=$(ls ~/repos | grep -ix -- "$ARGUMENTS" | head -1)   # the folder's real case: Wattlas for "wattlas"
U=claude-build-serial-$R
systemctl --user is-active $U
journalctl --user -u $U -n 15 --no-pager
ls -t ~/repos/$R/.build/logs | head -5
gh issue list -R sekond/$R --search 'in:title "Build:"' --state all --limit 3 --json number,title,state
gh issue list -R sekond/$R --label blocked --state open --json number,title
```

Then read the tracking issue "Build: <milestone>" of the milestone you are asked about
(`gh issue view <n> -R sekond/$R --comments`); its last comment is the run's summary, written
once at the end.

Report in five lines at most: running or not (`active` / `inactive`), what the last log lines say
(only when they say something: an error, a usage-limit sleep, a stop), the newest file in
`.build/logs` when a session seems stuck, the summary comment if the run has ended, and the
blocked issues with their reason. A blocked issue is the one thing the owner may have to act on:
give the unblock command `gh issue edit N -R sekond/$R --remove-label blocked --add-label ready`.

If `<repo>/scripts/build_serial.py` does not exist, the repo has not adopted the serial loop:
say so and name `python3 ~/repos/ship-kit/sync.py .`.
