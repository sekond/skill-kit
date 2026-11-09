---
name: build-status
description: Show the state of an autonomous build (ship-kit scripts/build.py) of any repo under ~/repos from whatever session you are in — the status board, parked issues, sessions to resume. Use when the user asks how a build is going, "build status", "what is the build doing", or names a repo and wants its progress.
argument-hint: "<repo>  (folder name under ~/repos; omit to list repos with a build)"
disable-model-invocation: true
allowed-tools:
  - Bash
  - Read
---

# Build status: $ARGUMENTS

Read-only. Report, do not fix, do not restart anything.

If `$ARGUMENTS` is empty, list the repos that have a build at all and stop:

```bash
for d in ~/repos/*/; do [ -f "$d/.build/milestone" ] && echo "$(basename "$d"): $(cat "$d/.build/milestone")"; done
```

Otherwise:

```bash
R=$(ls ~/repos | grep -ix -- "$ARGUMENTS" | head -1)   # the folder's real case: Wattlas for "wattlas"
cd ~/repos/$R && python3 scripts/build.py status
for u in claude-build@$R claude-build-$R claude-build@${R,,} claude-build-${R,,}; do systemctl --user is-active --quiet $u && echo "$u active" && U=$u; done
journalctl --user -u ${U:-claude-build@$R} -n 8 --no-pager 2>/dev/null
```

Print the board as `status` returns it (it is already formatted), then one line: whether the
dispatcher is running (`active`) or not, and the last few log lines only if they say
something the board does not (an error, a pause, a stop). Parked issues are the one thing
the owner may have to act on: list them with their reason and the unpark command
`gh issue edit N --remove-label blocked --add-label ready && python3 scripts/build.py start <slug>`.

If `scripts/build.py` does not exist in that repo, say the repo has not adopted ship-kit's
build (`python3 ~/repos/ship-kit/sync.py .` with a `build:` block in `.ship-kit.yml`).
