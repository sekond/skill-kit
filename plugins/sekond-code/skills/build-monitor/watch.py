#!/usr/bin/env python3
"""Follow journal notices from the dedicated build account and legacy owner units.

--summary reports the last journal poll, coverage gaps, dispatcher
statuses and recent serial alerts. Only --summary --hourly consumes the morning
reminder. A fresh poll proves neither chat delivery nor successful completion.
"""
from __future__ import annotations

import json
import math
import os
import pwd
import re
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
MORNING_HOUR = 9  # Berlin time. Only --summary --hourly consumes the reminder.
STALE_WATCH_SECONDS = 30
TZ = ZoneInfo("Europe/Berlin")


def is_alert(a) -> bool:
    return isinstance(a, dict) and type(a.get("t")) in (int, float) and math.isfinite(a["t"])


BUILD_USER = os.environ.get("BUILD_MONITOR_USER", "claude-build")
UNIT_PREFIX = os.environ.get("BUILD_MONITOR_UNIT_PREFIX", "claude-build")
COMM = os.environ.get("BUILD_MONITOR_COMM", "python3")
SYSTEM_UNIT_PREFIX = "claude-build-serial@"     # the one system unit that runs a build (sekond/ship-kit#243)
STATE = Path(os.environ.get("BUILD_MONITOR_STATE",
                            Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")) / "build-monitor"))


def save(name: str, data) -> None:
    """Never advance the cursor past notices that could not be saved."""
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = STATE / f"{name}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(STATE / name)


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
    build_uid, uids = watched_uids()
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
    health = load("monitor.json", {})
    monitor = "unknown"
    if is_alert(health):
        monitor = "connected" if health.get("ok") is True and health.get("uids") == uids else "disconnected"
        if not 0 <= time.time() - health["t"] <= STALE_WATCH_SECONDS:
            monitor = "stale"
    gap = load("gap.json", {})
    print(json.dumps({"monitor": monitor, "poll_at": health.get("t"),
                      "gap": gap if is_alert(gap) and gap["t"] >= cutoff else None,
                      "quiet_min": quiet, "recent": recent, "morning": morning,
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


def read_new(uids: list[int], cursor: str | None, since: float) -> tuple[list[dict], str | None, str]:
    """(entries after `cursor`, the new cursor, why journalctl failed or ""). Without a cursor,
    use the saved time boundary, including after an empty initial journal. journalctl runs to completion each time:
    following it through a pipe buffers its output, and lines arrive late. Several _UID matches
    are ORed, and one cursor covers them all."""
    args = ["journalctl", "-o", "json", "--no-pager", f"_COMM={COMM}", *[f"_UID={u}" for u in uids]]
    args += [f"--cursor={cursor}"] if cursor else [f"--since=@{int(since)}"]
    proc = subprocess.run(args, capture_output=True, text=True, timeout=20)
    if proc.returncode != 0 or any(warning in proc.stderr.lower() for warning in
                                   ("insufficient permissions", "not seeing messages from other users", "permission denied")):
        error = (proc.stderr.strip() or f"exit {proc.returncode}")[:300]
        # Only a cursor journalctl cannot seek to is dropped; any other failure keeps it for the next try.
        return [], (None if cursor and "cursor" in error.lower() else cursor), error
    entries = []
    for line in proc.stdout.splitlines():
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or not row.get("__CURSOR"):
                raise ValueError()
            entries.append(row)
        except ValueError:
            return [], cursor, "unreadable journal entry"
    if cursor:
        # A successful seek after journal rotation can land on the nearest surviving row.
        if not entries or entries[0]["__CURSOR"] != cursor:
            return [], None, "journal checkpoint missing after seek"
        entries = entries[1:]
    new = entries[-1].get("__CURSOR") if entries else cursor
    return entries, new, ""


def from_the_build(entry: dict) -> bool:
    """A build's python3 in a claude-build* user unit, or in the system unit that runs the serial loop as
    the isolated account or legacy owner (claude-config's claude-build-serial@<repo>, sekond/ship-kit#243). A user unit's process
    carries its manager, user@<uid>.service, in _SYSTEMD_UNIT, so that field counts only when there is no
    user unit, and only for that one system unit name. This keeps out other processes, not the build's
    own children: a python3 started by a build, or a build instance the owner starts through the polkit
    rule, writes lines that pass. The monitor only relays them."""
    if entry.get("_COMM") != COMM:
        return False
    if entry.get("_SYSTEMD_USER_UNIT"):
        return str(entry["_SYSTEMD_USER_UNIT"]).startswith(UNIT_PREFIX)
    return str(entry.get("_SYSTEMD_UNIT") or "").startswith(SYSTEM_UNIT_PREFIX)


def decode(entry: dict) -> dict | None:
    msg = entry.get("MESSAGE")
    if not isinstance(msg, str) or not from_the_build(entry):
        return None
    if msg.startswith(PREFIX):
        rec = json.loads(msg[len(PREFIX):])
        if not isinstance(rec, dict) or not isinstance(rec.get("kind"), str) or not isinstance(rec.get("repo"), str):
            raise ValueError("invalid monitor event")
        if rec["kind"] == "status" and not all(isinstance(a, dict) for a in rec.get("alerts") or []):
            raise ValueError("invalid alerts")
    elif msg.startswith("[build] notify command "):
        # Hook stderr can contain private material. Never relay it.
        unit = entry.get("_SYSTEMD_UNIT") or ""
        match = re.fullmatch(r"claude-build-serial@([A-Za-z0-9._-]+)\.service", unit)
        if not match:
            return None
        rec = dict(kind="alert", repo="sekond/" + match[1], severity="critical",
                   key="notification", waits_owner=True, text="Build notification failed. Check the tracking issue.")
    else:
        return None
    if entry.get("_SYSTEMD_INVOCATION_ID"):
        rec["invocation_id"] = entry["_SYSTEMD_INVOCATION_ID"]
    if not is_alert(rec):
        rec["t"] = int(entry.get("__REALTIME_TIMESTAMP", time.time() * 1e6)) / 1e6
    return rec


def follow(poll: float = 5) -> int:
    build_uid, uids = watched_uids()
    checkpoint = load("cursor.json", {})
    cursor = checkpoint.get("cursor")
    since = checkpoint.get("since", time.time() - RECENT_H * 3600)
    if "uids" in checkpoint and checkpoint["uids"] != uids:
        cursor, since = None, time.time() - RECENT_H * 3600
        save("gap.json", {"t": time.time(), "reason": "watched accounts changed"})
    elif not cursor and (STATE / "cursor.json").exists() and "since" not in checkpoint:
        save("gap.json", {"t": time.time(), "reason": "unreadable journal checkpoint"})
    statuses = load("status.json", {})
    flags = load("alerts.json", {})
    # Carried across re-arms, so a watch that restarts neither forgets a silence nor repeats its alert.
    known = load("last_status.json", {}).get("t")   # the newest status line ever seen
    last_status = known
    quiet_told = bool(load("quiet.json", {}).get("told"))
    failures, failure_told = 0, False
    while True:
        started = time.time()
        try:
            entries, new, error = read_new(uids, cursor, since)
        except (OSError, subprocess.TimeoutExpired) as e:
            entries, new, error = [], cursor, str(e)[:300]
        if error:
            failures += 1
            if cursor and new is None:
                save("gap.json", {"t": started, "reason": "journal cursor lost"})
                emit({"kind": "watch", "severity": "routine",
                      "text": f"the journal refused where the watch stopped ({error}); replaying from the last poll, "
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
            try:
                rec = decode(entry)
            except (ValueError, TypeError, OverflowError):
                save("gap.json", {"t": started, "reason": "invalid build event"})
                continue
            if rec is None:
                continue
            at = rec["t"]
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
            if rec.get("kind") == "alert" and key and key != "notification":
                flags[f"{repo}|{key}"] = bool(rec.get("waits_owner"))
                save("alerts.json", flags)
            elif rec.get("kind") == "alert":
                cutoff = time.time() - RECENT_H * 3600
                kept = [a for a in load("recent.json", []) if is_alert(a) and a["t"] >= cutoff]
                if any(a.get("cursor") == entry["__CURSOR"] for a in kept):
                    continue
                fields = ("repo", "text", "url", "issue", "milestone", "waits_owner", "key", "run_id", "invocation_id")
                kept.append({k: rec[k] for k in fields if k in rec} | {"t": at, "cursor": entry["__CURSOR"]})
                # A closed Monitor pipe must leave the line eligible for replay.
                if time.time() - at <= STALE_MIN * 60:
                    emit(rec)
                save("recent.json", kept[-50:])
                continue
            elif rec.get("kind") == "cleared" and key:
                flags.pop(f"{repo}|{key}", None)
                save("alerts.json", flags)
            if time.time() - at <= STALE_MIN * 60:
                emit(rec)
        if not error:
            since = started
        save("cursor.json", {"cursor": cursor, "since": since, "uids": uids})
        save("monitor.json", {"t": time.time(), "ok": not error, "uids": uids})
        # A dedicated serial account can exist without a dispatcher timer. Require a prior status.
        if build_uid is not None and known and not quiet_told and time.time() - last_status > QUIET_MIN * 60:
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
