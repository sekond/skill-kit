#!/usr/bin/env python3
"""Follow the owner's serial system services.

--summary reports the last journal poll, coverage gaps and recent serial alerts.
Only --summary --hourly consumes the morning
reminder. A fresh poll proves neither chat delivery nor successful completion.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PREFIX = "ship-kit-monitor "
STALE_MIN = float(os.environ.get("BUILD_MONITOR_STALE_MIN", "120"))
RECENT_H = float(os.environ.get("BUILD_MONITOR_RECENT_H", "24"))   # how long a serial-loop alert is listed again
MORNING_HOUR = 9  # Berlin time. Only --summary --hourly consumes the reminder.
STALE_WATCH_SECONDS = 30
TZ = ZoneInfo("Europe/Berlin")


def is_alert(a) -> bool:
    return isinstance(a, dict) and type(a.get("t")) in (int, float) and math.isfinite(a["t"])


SYSTEM_UNIT = re.compile(r"claude-build-serial@([A-Za-z0-9._-]+)\.service")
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
    # The serial loop writes no status lines and no `cleared`: its alerts (a block, a run end) are kept for
    # RECENT_H hours so the hourly check can list them again, oldest first.
    cutoff = time.time() - RECENT_H * 3600
    recent = sorted((a for a in load(f"owner-{os.getuid()}-recent.json", []) if is_alert(a) and a["t"] >= cutoff), key=lambda a: a["t"])
    # `morning`: true from MORNING_HOUR Berlin time until the hourly check (--hourly) has seen it once that day, so it
    # knows when to list `recent` without a clock of its own and without remembering what it posted.
    now = datetime.now(TZ)
    morning = now.hour >= MORNING_HOUR and load("morning.json", {}).get("date") != now.date().isoformat()
    if morning and hourly:
        save("morning.json", {"date": now.date().isoformat()})
    health = load("monitor.json", {})
    monitor = "unknown"
    if is_alert(health):
        monitor = "connected" if health.get("ok") is True and health.get("uid") == os.getuid() else "disconnected"
        if not 0 <= time.time() - health["t"] <= STALE_WATCH_SECONDS:
            monitor = "stale"
    gap = load("gap.json", {})
    print(json.dumps({"monitor": monitor, "poll_at": health.get("t"),
                      "gap": gap if is_alert(gap) and gap["t"] >= cutoff else None,
                      "recent": recent, "morning": morning}, ensure_ascii=False))
    return 0


def read_new(uid: int, cursor: str | None, since: float) -> tuple[list[dict], str | None, str]:
    """(entries after `cursor`, the new cursor, why journalctl failed or ""). Without a cursor,
    use the saved time boundary, including after an empty initial journal. journalctl runs to completion each time:
    following it through a pipe buffers its output, and lines arrive late."""
    args = ["journalctl", "-o", "json", "--no-pager", "_COMM=python3", f"_UID={uid}"]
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


def decode(entry: dict) -> dict | None:
    msg = entry.get("MESSAGE")
    unit = SYSTEM_UNIT.fullmatch(str(entry.get("_SYSTEMD_UNIT", "")))
    if (not unit or entry.get("_SYSTEMD_USER_UNIT") or entry.get("_COMM") != "python3"
            or str(entry.get("_UID")) != str(os.getuid()) or not isinstance(msg, str)):
        return None
    repo = "sekond/" + unit[1]
    if msg.startswith(PREFIX):
        rec = json.loads(msg[len(PREFIX):])
        if not isinstance(rec, dict) or not isinstance(rec.get("kind"), str) or not isinstance(rec.get("repo"), str):
            raise ValueError("invalid monitor event")
        if rec["repo"] != repo:
            raise ValueError("repository does not match the journal unit")
        # A routed alert is a pointer. Only a separate status read can confirm the result.
        if "event_id" in rec:
            if (not re.fullmatch("[0-9a-f]{64}", rec["event_id"])
                    or not re.fullmatch("[0-9a-f]{32}", rec.get("run_id", ""))
                    or not re.fullmatch("[0-9a-f]{32}", entry.get("_SYSTEMD_INVOCATION_ID", ""))):
                raise ValueError("invalid routed alert")
            milestone = rec.get("milestone")
            rec = dict(repo=repo, kind="alert", severity="critical", waits_owner=True,
                       run_id=rec["run_id"], event_id=rec["event_id"],
                       text="Routed build changed. Check the current run with build-client status.")
            if isinstance(milestone, str) and re.fullmatch("[1-9][0-9]*", milestone):
                rec["milestone"] = milestone
    elif msg.startswith("[build] notify command "):
        # Hook stderr can contain private material. Never relay it.
        rec = dict(kind="alert", repo=repo, severity="critical",
                   key="notification", waits_owner=True, text="Build notification failed. Check the tracking issue.")
    else:
        return None
    if entry.get("_SYSTEMD_INVOCATION_ID"):
        rec["invocation_id"] = entry["_SYSTEMD_INVOCATION_ID"]
    if not is_alert(rec):
        rec["t"] = int(entry.get("__REALTIME_TIMESTAMP", time.time() * 1e6)) / 1e6
    return rec


def follow(poll: float = 5) -> int:
    uid = os.getuid()
    checkpoint = load("cursor.json", {})
    cursor = checkpoint.get("cursor")
    since = checkpoint.get("since", time.time() - RECENT_H * 3600)
    if checkpoint and checkpoint.get("uid") != uid:
        cursor, since = None, time.time() - RECENT_H * 3600
        save("gap.json", {"t": time.time(), "reason": "journal scope changed"})
    elif not cursor and (STATE / "cursor.json").exists() and "since" not in checkpoint:
        save("gap.json", {"t": time.time(), "reason": "unreadable journal checkpoint"})
    failures, failure_told = 0, False
    while True:
        started = time.time()
        try:
            entries, new, error = read_new(uid, cursor, since)
        except (OSError, subprocess.TimeoutExpired) as e:
            entries, new, error = [], cursor, "poll failed"
        if error:
            failures += 1
            if cursor and new is None:
                save("gap.json", {"t": started, "reason": "journal cursor lost"})
                emit({"kind": "watch", "severity": "routine",
                      "text": "the journal refused where the watch stopped, replaying from the last poll, "
                              "lines in between may be missed"})
            elif failures == 2 and not failure_told:
                failure_told = True
                reason = "insufficient permissions" if "insufficient permissions" in error.lower() else "poll failed"
                emit({"kind": "alert", "key": "watch", "severity": "critical", "waits_owner": True,
                      "text": f"the watch cannot read the builds' journal ({reason})",
                      "command": f"journalctl _UID={uid} -n 5"})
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
            if rec["kind"] == "status":
                continue
            if rec["kind"] == "alert":
                cutoff = time.time() - RECENT_H * 3600
                kept = [a for a in load(f"owner-{os.getuid()}-recent.json", []) if is_alert(a) and a["t"] >= cutoff]
                if any(a.get("cursor") == entry["__CURSOR"] or
                       ("event_id" in rec and a.get("event_id") == rec["event_id"]) for a in kept):
                    continue
                fields = ("repo", "text", "url", "issue", "milestone", "waits_owner", "key", "run_id",
                          "invocation_id", "event_id")
                kept.append({k: rec[k] for k in fields if k in rec} | {"t": at, "cursor": entry["__CURSOR"]})
                # A closed Monitor pipe must leave the line eligible for replay.
                if time.time() - at <= STALE_MIN * 60:
                    emit(rec)
                save(f"owner-{os.getuid()}-recent.json", kept[-50:])
                continue
            if time.time() - at <= STALE_MIN * 60:
                emit(rec)
        if not error:
            since = started
        save("cursor.json", {"cursor": cursor, "since": since, "uid": uid})
        save("monitor.json", {"t": time.time(), "ok": not error, "uid": uid})
        time.sleep(poll)


def watch_once():
    """Only one session may advance the owner's durable cursor."""
    import fcntl
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / f"owner-{os.getuid()}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("A watcher is already running. Inspect --summary in this session.")
        return follow()


if __name__ == "__main__":
    sys.exit(summary("--hourly" in sys.argv[1:]) if "--summary" in sys.argv[1:] else watch_once())
