"""watch.py of the build-monitor skill, against a fake journalctl."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

WATCH = Path(__file__).resolve().parents[1] / "plugins" / "sekond-code" / "skills" / "build-monitor" / "watch.py"

FAKE = r'''#!/usr/bin/env python3
import json, os, sys
entries = [json.loads(l) for l in open(os.environ["FAKE_JOURNAL"]) if l.strip()]
after = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--after-cursor=")), None)
if after is not None:
    known = [e["__CURSOR"] for e in entries]
    if after not in known:                # as journalctl does for a cursor it cannot seek to
        print("Failed to seek to cursor: Invalid argument", file=sys.stderr)
        sys.exit(1)
    entries = entries[known.index(after) + 1:]
elif "-n" in sys.argv:
    entries = entries[-int(sys.argv[sys.argv.index("-n") + 1]):]
uids = [a.split("=", 1)[1] for a in sys.argv if a.startswith("_UID=")]
entries = [e for e in entries if "_UID" not in e or str(e["_UID"]) in uids]   # several matches: ORed
for e in entries:
    print(json.dumps(e))
'''


class Journal:
    def __init__(self, tmp: Path):
        self.path = tmp / "journal.jsonl"
        self.path.write_text("")
        self.n = 0
        bindir = tmp / "bin"
        bindir.mkdir()
        (bindir / "journalctl").write_text(FAKE)
        (bindir / "journalctl").chmod(0o755)
        self.env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "FAKE_JOURNAL": str(self.path),
                    "BUILD_MONITOR_STATE": str(tmp / "state"), "BUILD_MONITOR_USER": os.environ.get("USER") or "root",
                    "PYTHONDONTWRITEBYTECODE": "1"}

    def add(self, rec: dict | str, comm: str = "python3", unit: str = "claude-build-autostart.service",
            uid: int | None = None, system_unit: str | None = None) -> None:
        self.n += 1
        msg = rec if isinstance(rec, str) else "ship-kit-monitor " + json.dumps({"t": time.time(), **rec})
        entry = {"__CURSOR": f"c{self.n}", "MESSAGE": msg, "_COMM": comm}
        entry.update({"_SYSTEMD_UNIT": system_unit} if system_unit else {})
        entry.update({"_SYSTEMD_USER_UNIT": unit} if unit else {})
        with open(self.path, "a") as fh:
            fh.write(json.dumps({**entry, **({"_UID": uid} if uid is not None else {})}) + "\n")

    def watch(self, seconds: float, **env: str) -> list[dict]:
        try:
            out = subprocess.run([sys.executable, str(WATCH)], env={**self.env, **env}, capture_output=True,
                                 text=True, timeout=seconds).stdout
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        return [json.loads(l[len("ship-kit-monitor "):]) for l in out.splitlines() if l.startswith("ship-kit-monitor ")]

    def summary(self) -> dict:
        return json.loads(subprocess.run([sys.executable, str(WATCH), "--summary"], env=self.env,
                                         capture_output=True, text=True, timeout=30).stdout)


def test_relays_build_lines_keeps_status_out_and_resumes(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    j.add("autostart: nothing to start")
    assert j.watch(2) == [], "the first run only fixes where to start"
    j.add({"repo": "sekond/x", "kind": "status", "severity": "routine", "text": "no build running", "alerts": []})
    j.add({"repo": "sekond/x", "kind": "merged", "severity": "routine", "text": "#2 merged (PR #5)"})
    j.add("noise")
    j.add({"repo": "sekond/x", "kind": "merged", "severity": "routine", "text": "forged"}, comm="systemd-cat")
    j.add({"repo": "sekond/x", "kind": "merged", "severity": "routine", "text": "forged"}, unit="other.service")
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "key": "held-m1", "waits_owner": True,
           "text": "held"})
    lines = j.watch(2)
    assert [l["text"] for l in lines] == ["#2 merged (PR #5)", "held"]
    assert j.watch(2) == [], "a re-armed watch resumes after the last line"
    # The status line that carries the open alert: --summary adds waits_owner from the alert line.
    j.add({"repo": "sekond/x", "kind": "status", "severity": "routine", "text": "x",
           "alerts": [{"key": "held-m1", "severity": "critical", "text": "held", "since": 1}]})
    j.watch(2)
    assert j.summary()["alerts"][0]["waits_owner"] is True
    j.add({"repo": "sekond/x", "kind": "cleared", "severity": "critical", "key": "held-m1", "text": "cleared"})
    assert [l["kind"] for l in j.watch(2)] == ["cleared"]


def test_quiet_once_across_rearms_and_old_lines_are_not_news(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    j.add("start")
    j.watch(2)
    j.add({"repo": "sekond/x", "kind": "merged", "severity": "routine", "text": "old", "t": time.time() - 3 * 3600})
    j.add({"repo": "sekond/x", "kind": "status", "severity": "routine", "text": "x", "alerts": []})
    assert j.watch(2) == [], "a backlog line from hours ago is stored, not relayed"
    time.sleep(1)
    quiet = j.watch(3, BUILD_MONITOR_QUIET_MIN="0.01")
    assert [l["key"] for l in quiet] == ["quiet"]
    assert quiet[0]["command"].startswith("journalctl _UID=") and "claude-build-autostart.service" in quiet[0]["command"]
    assert j.watch(3, BUILD_MONITOR_QUIET_MIN="0.01") == [], "said once, also after a re-arm"
    j.add({"repo": "sekond/x", "kind": "status", "severity": "routine", "text": "x", "alerts": []})
    assert [l["kind"] for l in j.watch(2, BUILD_MONITOR_QUIET_MIN="5")] == ["cleared"]


def test_a_cursor_the_journal_no_longer_knows_is_said_and_replaced(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "cursor.json").write_text(json.dumps({"cursor": "vacuumed"}))
    j.add("start")
    lines = j.watch(7)
    assert [l["kind"] for l in lines] == ["watch"] and "refused where the watch stopped" in lines[0]["text"]
    j.add({"repo": "sekond/x", "kind": "merged", "severity": "routine", "text": "after"})
    assert [l["text"] for l in j.watch(2)] == ["after"]


def test_dedicated_account_replays_from_empty_journal_and_handles_notify_failure(tmp_path):
    import pwd
    j = Journal(tmp_path)
    j.env["BUILD_MONITOR_USER"] = "nobody"
    assert j.watch(2) == []
    unit = dict(unit="", system_unit="claude-build-serial@App.service", uid=pwd.getpwnam("nobody").pw_uid)
    j.add(dict(repo="sekond/App", kind="alert", run_id="a"*32, text="blocked"), **unit)
    j.add("[build] notify command killed after 1 s", **unit)
    assert [row.get("key") for row in j.watch(2)] == [None, "notification"]
    assert j.watch(2) == []
    summary = j.summary()
    assert summary["monitor"] == "connected" and summary["quiet_min"] is None
    assert summary["recent"][0]["run_id"] == "a"*32


def test_a_journal_that_keeps_failing_raises_one_alert_and_status_waits_owner_wins(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "journalctl").write_text("#!/bin/sh\necho 'No journal files were opened due to insufficient permissions.' >&2\nexit 1\n")
    (broken / "journalctl").chmod(0o755)
    lines = j.watch(12, PATH=f"{broken}:{os.environ['PATH']}")
    assert [l["key"] for l in lines if l["kind"] == "alert"] == ["watch"] and "insufficient permissions" in lines[0]["text"]
    # waits_owner in the status line wins over what the watch saw (an alert open before it started)
    j.add("start")
    j.watch(2)
    j.add({"repo": "sekond/x", "kind": "status", "severity": "routine", "text": "x",
           "alerts": [{"key": "gh-login", "severity": "critical", "text": "login", "since": 1, "waits_owner": True}]})
    j.watch(2)
    assert j.summary()["alerts"][0]["waits_owner"] is True


def test_one_failed_read_keeps_the_cursor_and_loses_no_line(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    j.add("start")
    j.watch(2)
    flaky = tmp_path / "flaky"
    flaky.mkdir()
    (flaky / "journalctl").write_text(f"""#!/bin/sh
if [ ! -f {tmp_path}/failed-once ]; then touch {tmp_path}/failed-once; echo 'Connection timed out' >&2; exit 1; fi
exec {tmp_path}/bin/journalctl "$@"
""")
    (flaky / "journalctl").chmod(0o755)
    j.add({"repo": "sekond/x", "kind": "merged", "severity": "routine", "text": "written meanwhile"})
    lines = j.watch(8, PATH=f"{flaky}:{os.environ['PATH']}")
    assert [l["text"] for l in lines] == ["written meanwhile"], "a passing failure neither skips a line nor says so"


def test_relays_the_owner_s_serial_loop_lines_beside_the_build_user_s(tmp_path: Path) -> None:
    # The serial loop runs as the owner (claude-build-serial@<repo>), the old dispatcher as the build user.
    import pwd
    j = Journal(tmp_path)
    build = pwd.getpwnam("nobody").pw_uid
    j.add("start", uid=os.getuid())
    assert j.watch(2, BUILD_MONITOR_USER="nobody") == []
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "waits_owner": True, "text": "#4 blocked: x"},
          unit="claude-build-serial@x.service", uid=os.getuid())
    j.add({"repo": "sekond/y", "kind": "merged", "severity": "routine", "text": "#2 merged (PR #5)"}, uid=build)
    j.add({"repo": "sekond/z", "kind": "merged", "severity": "routine", "text": "someone else"}, uid=build + 7)
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "text": "forged"},
          unit="other.service", uid=os.getuid())
    assert [l["text"] for l in j.watch(2, BUILD_MONITOR_USER="nobody")] == ["#4 blocked: x", "#2 merged (PR #5)"]


def test_without_the_build_user_the_owner_s_lines_still_arrive_and_no_quiet_alert(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    j.add("start", uid=os.getuid())
    env = {"BUILD_MONITOR_USER": "no-such-user-here", "BUILD_MONITOR_QUIET_MIN": "0"}
    assert j.watch(2, **env) == []
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "waits_owner": True,
           "text": "`m1` run ended: 3 merged, 0 blocked, 0 waiting."}, unit="claude-build-serial@x.service",
          uid=os.getuid())
    lines = j.watch(3, **env)
    assert [l["text"] for l in lines] == ["`m1` run ended: 3 merged, 0 blocked, 0 waiting."], "no quiet alert"


def test_relays_the_serial_loop_s_system_unit_and_rejects_a_forged_user_unit(tmp_path: Path) -> None:
    # sekond/ship-kit#243: the serial loop runs in a system unit with User=<owner>. Its lines carry
    # _SYSTEMD_UNIT; a user unit's carry user@<uid>.service there, which must not count.
    j = Journal(tmp_path)
    j.add("start", uid=os.getuid())
    assert j.watch(2) == []
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "waits_owner": True, "text": "#4 blocked: x"},
          unit="", system_unit="claude-build-serial@x.service", uid=os.getuid())
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "text": "forged"},
          unit="other.service", system_unit=f"user@{os.getuid()}.service", uid=os.getuid())
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "text": "forged too"},
          unit="", system_unit="sshd.service", uid=os.getuid())
    j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "text": "not the build's system unit"},
          unit="", system_unit="claude-build-other.service", uid=os.getuid())
    assert [l["text"] for l in j.watch(2)] == ["#4 blocked: x"]


def test_summary_has_no_quiet_without_the_build_user_and_lists_serial_loop_alerts(tmp_path: Path) -> None:
    """skill-kit#31: no build user means nothing writes status lines, so `quiet_min` is null; the serial loop's
    alerts (no key, never cleared) are kept for a day as `recent`, oldest first."""
    j = Journal(tmp_path)
    env = {"BUILD_MONITOR_USER": "no-such-user-here"}
    j.env.update(env)
    j.add("start", uid=os.getuid())
    assert j.watch(2) == []
    old = time.time() - 30 * 3600
    for text, t in (("#4 blocked: x", time.time() - 600), ("#9 blocked: y", time.time() - 300)):
        j.add({"repo": "sekond/x", "kind": "alert", "severity": "critical", "waits_owner": True, "text": text, "t": t,
               "url": "https://github.com/sekond/x/issues/4"}, unit="claude-build-serial@x.service", uid=os.getuid())
    j.watch(2)
    state = tmp_path / "state"
    (state / "last_status.json").write_text(json.dumps({"t": old}))          # a stale status from the old user
    recent = json.loads((state / "recent.json").read_text())
    (state / "recent.json").write_text(json.dumps([{"t": old, "text": "a day old", "waits_owner": True}] + recent))
    s = j.summary()
    assert s["quiet_min"] is None
    assert [a["text"] for a in s["recent"]] == ["#4 blocked: x", "#9 blocked: y"], "older than a day drops out"
    assert all(a["waits_owner"] and a["repo"] == "sekond/x" for a in s["recent"])


def test_morning_is_true_once_a_day_from_nine_berlin_time(tmp_path: Path) -> None:
    """skill-kit#35 review: the hourly check has no clock; --summary tells it when to list `recent`."""
    import datetime as dt
    import importlib.util
    spec = importlib.util.spec_from_file_location("watch", WATCH)
    w = importlib.util.module_from_spec(spec)
    os.environ["BUILD_MONITOR_STATE"] = str(tmp_path / "state")
    try:
        spec.loader.exec_module(w)
    finally:
        del os.environ["BUILD_MONITOR_STATE"]
    w.watched_uids = lambda: (None, [os.getuid()])
    seen = []

    class Clock(dt.datetime):
        at = None

        @classmethod
        def now(cls, tz=None):
            return cls.at

    w.datetime = Clock
    import io
    import contextlib
    # (hour, day, hourly): `start` or `status` at 9:30 (no --hourly) reads it and leaves it for the hourly check.
    for hour, day, hourly in ((8, 1, True), (9, 1, False), (9, 1, True), (10, 1, True), (23, 1, True), (7, 2, True),
                              (9, 2, True)):
        Clock.at = dt.datetime(2026, 12, day, hour, 3, tzinfo=w.TZ)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            w.summary(hourly)
        seen.append(json.loads(out.getvalue())["morning"])
    assert seen == [False, True, True, False, False, False, True]


def test_without_the_build_user_old_statuses_are_not_reported_and_a_corrupt_recent_is_skipped(tmp_path: Path) -> None:
    j = Journal(tmp_path)
    j.env["BUILD_MONITOR_USER"] = "no-such-user-here"
    state = tmp_path / "state"
    state.mkdir()
    (state / "status.json").write_text(json.dumps({"sekond/w": {"t": 1, "alerts": [{"key": "gap-x", "severity": "routine"}]}}))
    (state / "recent.json").write_text(json.dumps([{"t": "x"}, "junk", {"t": time.time(), "text": "ok"}]))
    s = j.summary()
    assert s["repos"] == {} and s["alerts"] == [] and [a["text"] for a in s["recent"]] == ["ok"]
