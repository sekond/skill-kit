#!/usr/bin/env python3
"""The build monitor's eyes: follow the build user's journal and print the ship-kit monitor
lines a chat should hear, one line per event.

    watch.py            follow; print every `ship-kit-monitor` line except `status`, plus a
                        synthetic `quiet` line when no `status` line came for QUIET_MIN minutes
    watch.py --summary  print one JSON object: the latest status per repository, the open
                        alerts, and how long the build side has been quiet

`status` lines (one per clone every 5 minutes) are not printed: they would wake the chat all the
time. They are stored per repository for `--summary`. The journal is read every 5 seconds from a saved
cursor, so a watch that is re-armed resumes where the last one stopped and loses nothing.

Reads the journal only (the owner's account is in the `adm` group). Never the build user's home.
"""
from __future__ import annotations

import json
import os
import pwd
import subprocess
import sys
import time
from pathlib import Path

PREFIX = "ship-kit-monitor "
QUIET_MIN = float(os.environ.get("BUILD_MONITOR_QUIET_MIN", "11"))
BUILD_USER = os.environ.get("BUILD_MONITOR_USER", "claude-build")
STATE = Path(os.environ.get("BUILD_MONITOR_STATE",
                            Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "build-monitor"))


def save(name: str, data) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"{name}.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(STATE / name)


def load(name: str, default):
    try:
        return json.loads((STATE / name).read_text())
    except (OSError, ValueError):
        return default


def emit(rec: dict) -> None:
    print(PREFIX + json.dumps(rec, ensure_ascii=False), flush=True)


def summary() -> int:
    statuses = load("status.json", {})
    last = load("last_status.json", {}).get("t", 0)
    alerts = [{**a, "repo": repo} for repo, s in statuses.items() for a in s.get("alerts") or []]
    print(json.dumps({"quiet_min": round((time.time() - last) / 60) if last else None,
                      "repos": {repo: {k: s.get(k) for k in ("t", "text", "dispatcher", "milestone", "issues", "sessions",
                                                             "paused_until")} for repo, s in statuses.items()},
                      "alerts": alerts}, ensure_ascii=False))
    return 0


def read_new(uid: int, cursor: str | None) -> tuple[list[dict], str | None]:
    """The build user's journal entries after `cursor` (none: start from now). journalctl runs to
    completion each time: following it through a pipe buffers its output, and lines arrive late."""
    args = ["journalctl", "-o", "json", "--no-pager", f"_UID={uid}"]
    args += [f"--after-cursor={cursor}"] if cursor else ["-n", "1"]
    out = subprocess.run(args, capture_output=True, text=True, timeout=60).stdout
    entries = []
    for line in out.splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    if not cursor:      # the first look only fixes where to start: nothing before now is replayed
        return [], (entries[-1].get("__CURSOR") if entries else None)
    return entries, (entries[-1].get("__CURSOR") if entries else cursor)


def follow(poll: float = 5) -> int:
    uid = pwd.getpwnam(BUILD_USER).pw_uid
    cursor = load("cursor.json", {}).get("cursor")
    statuses = load("status.json", {})
    # Carried across re-arms, so a watch that restarts neither forgets a silence nor repeats its alert.
    last_status = load("last_status.json", {}).get("t") or time.time()
    quiet_told = bool(load("quiet.json", {}).get("told"))
    while True:
        try:
            entries, cursor = read_new(uid, cursor)
        except (OSError, subprocess.TimeoutExpired):
            entries = []
        for entry in entries:
            msg = entry.get("MESSAGE")
            if not (isinstance(msg, str) and msg.startswith(PREFIX)):
                continue
            try:
                rec = json.loads(msg[len(PREFIX):])
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            if rec.get("kind") == "status":
                statuses[rec.get("repo", "?")] = rec
                save("status.json", statuses)
                last_status = time.time()
                save("last_status.json", {"t": last_status})
                if quiet_told:
                    quiet_told = False
                    save("quiet.json", {"told": False})
                    emit({"kind": "cleared", "key": "quiet", "severity": "critical", "text": "the build side writes again"})
            else:
                emit(rec)
        if cursor:
            save("cursor.json", {"cursor": cursor})
        if not quiet_told and time.time() - last_status > QUIET_MIN * 60:
            quiet_told = True
            save("quiet.json", {"told": True})
            emit({"kind": "alert", "key": "quiet", "severity": "critical", "waits_owner": True,
                  "text": f"no status line from the build user's timer for {int(QUIET_MIN)} min: "
                          "the timer, its user manager or the homeserver may be down",
                  "command": "systemctl --machine=claude-build@ --user list-timers"})
        time.sleep(poll)


if __name__ == "__main__":
    sys.exit(summary() if "--summary" in sys.argv[1:] else follow())
