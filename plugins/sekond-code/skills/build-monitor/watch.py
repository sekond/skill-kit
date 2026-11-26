#!/usr/bin/env python3
"""The build monitor's eyes: follow the builds' journal lines and print the ship-kit monitor
lines a chat should hear, one line per event. Two users write them: the build user of the old
dispatcher (its timer's `status` lines, health alerts) and the owner, whose `claude-build-serial@`
units run the serial loop (its block and run-end alerts, sekond/ship-kit#256): a system unit with
User=<owner> since sekond/ship-kit#243, a user unit before.

    watch.py            follow; print every `ship-kit-monitor` line except `status`, plus a
                        synthetic `quiet` line when no `status` line came for QUIET_MIN minutes
    watch.py --summary  print one JSON object: the latest status per repository, the open
                        alerts (each with `waits_owner`), the serial loop's alerts of the last
                        RECENT_H hours (`recent`), and how long the build side has been quiet
                        (`quiet_min`, null where no build user exists to write status lines; then
                        `repos` and `alerts` are empty, as only that user wrote them), and
                        `morning`: true until the first `--summary --hourly` at or after 09:00
                        Europe/Berlin each day has used it up (a call without --hourly, from
                        `start` or `status`, only reads it)

`status` lines (one per clone every 5 minutes) are not printed: they would wake the chat all the
time. They are stored per repository for `--summary`. The journal is read every 5 seconds from a
saved cursor, so a watch that is re-armed resumes where the last one stopped and loses nothing.

Only lines written by a build's own `python3` processes in `claude-build*` systemd units count (user
units, or the system unit that runs the serial loop), so another process of either user cannot pose
as the build. Lines older than
STALE_MIN minutes (a backlog after a long outage) are stored but not relayed as news.

Reads the journal only (the owner's account is in the `adm` group, and reads its own user journal).
Never the build user's home.
"""
from __future__ import annotations

import json
import os
import pwd
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PREFIX = "ship-kit-monitor "
QUIET_MIN = float(os.environ.get("BUILD_MONITOR_QUIET_MIN", "11"))
STALE_MIN = float(os.environ.get("BUILD_MONITOR_STALE_MIN", "120"))
RECENT_H = float(os.environ.get("BUILD_MONITOR_RECENT_H", "24"))   # how long a serial-loop alert is listed again
MORNING_HOUR = 9                                 # Europe/Berlin: the first --summary from then on each day sets `morning`
TZ = ZoneInfo("Europe/Berlin")


def is_alert(a) -> bool:
    return isinstance(a, dict) and isinstance(a.get("t"), (int, float))
BUILD_USER = os.environ.get("BUILD_MONITOR_USER", "claude-build")
UNIT_PREFIX = os.environ.get("BUILD_MONITOR_UNIT_PREFIX", "claude-build")
COMM = os.environ.get("BUILD_MONITOR_COMM", "python3")
SYSTEM_UNIT_PREFIX = "claude-build-serial@"     # the one system unit that runs a build (sekond/ship-kit#243)
STATE = Path(os.environ.get("BUILD_MONITOR_STATE",
                            Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "build-monitor"))


def save(name: str, data) -> None:
    """Best effort: a full disk must not end the watch."""
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        tmp = STATE / f"{name}.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(data))
        tmp.replace(STATE / name)
    except OSError:
        pass


def load(name: str, default):
    try:
        data = json.loads((STATE / name).read_text())
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def emit(rec: dict) -> None:
    print(PREFIX + json.dumps(rec, ensure_ascii=False), flush=True)


def summary(hourly: bool = False) -> int:
    statuses = load("status.json", {})
    last = load("last_status.json", {}).get("t", 0)
    build_uid, _ = watched_uids()
    # The serial loop writes no status lines and no `cleared`: its alerts (a block, a run end) are kept for
    # RECENT_H hours so the hourly check can list them again, oldest first.
    cutoff = time.time() - RECENT_H * 3600
    recent = sorted((a for a in load("recent.json", []) if is_alert(a) and a["t"] >= cutoff), key=lambda a: a["t"])
    # `morning`: true from MORNING_HOUR Berlin time until the hourly check (--hourly) has seen it once that day, so it
    # knows when to list `recent` without a clock of its own and without remembering what it posted.
    now = datetime.now(TZ)
    morning = now.hour >= MORNING_HOUR and load("morning.json", {}).get("date") != now.date().isoformat()
    if morning and hourly:
        save("morning.json", {"date": now.date().isoformat()})
    if build_uid is None:                     # status lines and their alerts came only from the old build user
        statuses = {}
    flags = load("alerts.json", {})           # repo|key -> waits_owner, from the alert lines
    # ship-kit 1.46 puts waits_owner in the status line; older lines fall back to the alert lines seen.
    alerts = [{**a, "repo": repo, "waits_owner": bool(a.get("waits_owner", flags.get(f"{repo}|{a.get('key')}")))}
              for repo, s in statuses.items() for a in s.get("alerts") or []]
    quiet = round((time.time() - last) / 60) if last and build_uid is not None else None   # nobody to be quiet
    print(json.dumps({"quiet_min": quiet, "recent": recent, "morning": morning,
                      "repos": {repo: {k: s.get(k) for k in ("t", "text", "dispatcher", "milestone", "issues", "sessions",
                                                             "paused_until")} for repo, s in statuses.items()},
                      "alerts": alerts}, ensure_ascii=False))
    return 0


def watched_uids() -> tuple[int | None, list[int]]:
    """(the build user's uid, or None when there is no such user; every uid to follow): the build
    user's and the owner's own, the user this watch runs as."""
    try:
        build = pwd.getpwnam(BUILD_USER).pw_uid
    except KeyError:
        build = None
    return build, sorted({os.getuid()} | ({build} if build is not None else set()))


def read_new(uids: list[int], cursor: str | None) -> tuple[list[dict], str | None, str]:
    """(entries after `cursor`, the new cursor, why journalctl failed or ""). Without a cursor,
    nothing is replayed: it only fixes where to start. journalctl runs to completion each time:
    following it through a pipe buffers its output, and lines arrive late. Several _UID matches
    are ORed, and one cursor covers them all."""
    args = ["journalctl", "-o", "json", "--no-pager", *[f"_UID={u}" for u in uids]]
    args += [f"--after-cursor={cursor}"] if cursor else ["-n", "1"]
    proc = subprocess.run(args, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        error = (proc.stderr.strip() or f"exit {proc.returncode}")[:300]
        # Only a cursor journalctl cannot seek to is dropped; any other failure keeps it for the next try.
        return [], (None if cursor and "cursor" in error.lower() else cursor), error
    entries = []
    for line in proc.stdout.splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    new = entries[-1].get("__CURSOR") if entries else cursor
    return ([] if not cursor else entries), new, ""


def from_the_build(entry: dict) -> bool:
    """A build's python3 in a claude-build* user unit, or in the system unit that runs the serial loop as
    the owner (claude-config's claude-build-serial@<repo>, sekond/ship-kit#243). A user unit's process
    carries its manager, user@<uid>.service, in _SYSTEMD_UNIT, so that field counts only when there is no
    user unit, and only for that one system unit name. This keeps out other processes, not the build's
    own children: a python3 started by a build, or a build instance the owner starts through the polkit
    rule, writes lines that pass. The monitor only relays them."""
    if entry.get("_COMM") != COMM:
        return False
    if entry.get("_SYSTEMD_USER_UNIT"):
        return str(entry["_SYSTEMD_USER_UNIT"]).startswith(UNIT_PREFIX)
    return str(entry.get("_SYSTEMD_UNIT") or "").startswith(SYSTEM_UNIT_PREFIX)


def follow(poll: float = 5) -> int:
    build_uid, uids = watched_uids()
    cursor = load("cursor.json", {}).get("cursor")
    statuses = load("status.json", {})
    flags = load("alerts.json", {})
    # Carried across re-arms, so a watch that restarts neither forgets a silence nor repeats its alert.
    known = load("last_status.json", {}).get("t")   # the newest status line ever seen
    last_status = known or time.time()             # none yet: the timer gets its full interval
    quiet_told = bool(load("quiet.json", {}).get("told"))
    failures, failure_told = 0, False
    while True:
        try:
            entries, new, error = read_new(uids, cursor)
        except (OSError, subprocess.TimeoutExpired) as e:
            entries, new, error = [], cursor, str(e)[:300]
        if error:
            failures += 1
            if cursor and new is None and failures == 1:
                emit({"kind": "watch", "severity": "routine",
                      "text": f"the journal refused where the watch stopped ({error}); following from now, "
                              "lines in between may be missed"})
            elif failures == 2 and not failure_told:
                failure_told = True
                emit({"kind": "alert", "key": "watch", "severity": "critical", "waits_owner": True,
                      "text": f"the watch cannot read the builds' journal: {error}",
                      "command": "journalctl " + " ".join(f"_UID={u}" for u in uids) + " -n 5"})
        else:
            if failure_told:
                emit({"kind": "cleared", "key": "watch", "severity": "critical", "text": "the watch reads the journal again"})
            failures, failure_told = 0, False
        cursor = new
        for entry in entries:
            msg = entry.get("MESSAGE")
            if not (isinstance(msg, str) and msg.startswith(PREFIX)) or not from_the_build(entry):
                continue
            try:
                rec = json.loads(msg[len(PREFIX):])
            except ValueError:
                continue
            if not isinstance(rec, dict):
                continue
            at = rec.get("t") if isinstance(rec.get("t"), (int, float)) else time.time()
            repo, key = rec.get("repo", "?"), rec.get("key")
            if rec.get("kind") == "status":
                statuses[repo] = rec
                save("status.json", statuses)
                if not known or at > last_status:
                    last_status = known = at
                    save("last_status.json", {"t": last_status})
                if quiet_told and time.time() - last_status < QUIET_MIN * 60:
                    quiet_told = False
                    save("quiet.json", {"told": False})
                    emit({"kind": "cleared", "key": "quiet", "severity": "critical", "text": "the build side writes again"})
                continue
            if rec.get("kind") == "alert" and key:
                flags[f"{repo}|{key}"] = bool(rec.get("waits_owner"))
                save("alerts.json", flags)
            elif rec.get("kind") == "alert":          # the serial loop's notices carry no key (ship-kit#256)
                cutoff = time.time() - RECENT_H * 3600
                kept = [a for a in load("recent.json", []) if is_alert(a) and a["t"] >= cutoff]
                kept.append({k: rec.get(k) for k in ("t", "repo", "text", "url", "issue", "milestone", "waits_owner")
                             if rec.get(k) is not None} | {"t": at})
                save("recent.json", kept[-50:])
            elif rec.get("kind") == "cleared" and key:
                flags.pop(f"{repo}|{key}", None)
                save("alerts.json", flags)
            if time.time() - at <= STALE_MIN * 60:
                emit(rec)
        if cursor:
            save("cursor.json", {"cursor": cursor})
        # Only the build user's timer writes status lines: without that user nothing is expected.
        if build_uid is not None and not quiet_told and time.time() - last_status > QUIET_MIN * 60:
            quiet_told = True
            save("quiet.json", {"told": True})
            emit({"kind": "alert", "key": "quiet", "severity": "critical", "waits_owner": True,
                  "text": f"no status line from the build user's timer for {int(QUIET_MIN)} min: "
                          "the timer, its user manager or the homeserver may be down",
                  # Readable from the owner's account (adm group); `systemctl --machine` is not.
                  "command": f"journalctl _UID={build_uid} _SYSTEMD_USER_UNIT=claude-build-autostart.service -n 20 --no-pager"})
        time.sleep(poll)


if __name__ == "__main__":
    sys.exit(summary("--hourly" in sys.argv[1:]) if "--summary" in sys.argv[1:] else follow())
