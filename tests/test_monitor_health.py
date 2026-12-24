"""Drive individual poll cycles offline, including on Windows."""
import importlib.util
import json
from pathlib import Path
import sys
import types

import pytest

WATCH = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/build-monitor/watch.py"


@pytest.fixture
def watch(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("watch", WATCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.STATE = tmp_path
    monkeypatch.setattr(module.os, "getuid", lambda: 202, raising=False)
    module.time = types.SimpleNamespace(time=lambda: 100000, sleep=lambda _: sys.exit())
    return module


def poll(watch, rows=(), error=""):
    watch.read_new = lambda uid, cursor, since: (rows, rows[-1]["__CURSOR"] if rows else cursor, error)
    with pytest.raises(SystemExit):
        watch.follow()


def status(watch, capsys):
    capsys.readouterr()
    watch.summary()
    return json.loads(capsys.readouterr().out)


def entry(message, cursor="c1"):
    return dict(_COMM="python3", _UID="202", _SYSTEMD_UNIT="claude-build-serial@App.service",
                __CURSOR=cursor, MESSAGE=message, __REALTIME_TIMESTAMP="100000000000",
                _SYSTEMD_INVOCATION_ID="b"*32)


def test_monitor_unknown_fresh_stale_and_read_error(watch, capsys):
    assert status(watch, capsys)["monitor"] == "unknown"
    poll(watch)
    assert status(watch, capsys)["monitor"] == "connected"
    watch.time.time = lambda: 101000
    assert status(watch, capsys)["monitor"] == "stale"
    poll(watch, error="permission denied")
    assert status(watch, capsys)["monitor"] == "disconnected"
    poll(watch)
    assert "quiet" not in capsys.readouterr().out  # serial service has no timer
    assert status(watch, capsys)["monitor"] == "connected"


def test_serial_failure_preserves_run_and_redacts_hook_output_on_replay(watch, capsys):
    run = "a" * 32
    notice = dict(repo="sekond/App", kind="alert", t=99990, waits_owner=True, text="blocked", run_id=run)
    rows = [entry(watch.PREFIX + json.dumps(notice)),
            entry("[build] notify command failed (exit 3): SECRET", "c2")]
    poll(watch, rows)
    output = capsys.readouterr().out
    assert "notification" in output and "SECRET" not in output
    poll(watch, rows)
    assert not capsys.readouterr().out
    blocked, failure = status(watch, capsys)["recent"]
    assert blocked["run_id"] == run and blocked["invocation_id"] == "b"*32
    assert failure["key"] == "notification" and failure["waits_owner"]
    assert failure["repo"] == "sekond/App" and "SECRET" not in str(failure)


def test_empty_journal_keeps_a_restart_boundary_and_cursor_loss_is_visible(watch, capsys):
    poll(watch)
    watch.time.time = lambda: 100060
    def check_start(uid, cursor, since):
        assert cursor is None and since <= 100000
        return [], "c1", ""
    watch.read_new = check_start
    with pytest.raises(SystemExit):
        watch.follow()
    watch.read_new = lambda *args: ([], None, "invalid cursor")
    with pytest.raises(SystemExit):
        watch.follow()
    poll(watch)
    assert status(watch, capsys)["gap"]


def test_malformed_record_marks_gap_and_does_not_hide_next_notice(watch, capsys):
    poll(watch, [entry(watch.PREFIX + "{"),
                 entry(watch.PREFIX + json.dumps(dict(kind="alert", repo="sekond/App", text="B")), "c2")])
    s = status(watch, capsys)
    assert s["gap"] and s["recent"][0]["text"] == "B"


def test_broken_delivery_pipe_does_not_acknowledge_the_event(watch, capsys):
    row = entry(watch.PREFIX + json.dumps(dict(kind="alert", repo="sekond/App", text="B")))
    emit = watch.emit
    def broken(rec):
        raise BrokenPipeError()
    watch.emit = broken
    with pytest.raises(BrokenPipeError):
        poll(watch, [row])
    watch.emit = emit
    poll(watch, [row])
    assert '"text": "B"' in capsys.readouterr().out
    assert len(status(watch, capsys)["recent"]) == 1


def test_old_multi_uid_monitor_requires_rearm_and_fresh_history(watch, capsys):
    watch.save("monitor.json", dict(t=100000, ok=True, uids=[101, 202]))
    watch.save("cursor.json", dict(cursor="old", uids=[101, 202]))
    watch.save("recent.json", [dict(t=99999, text="old alert")])
    before = status(watch, capsys)
    assert before["monitor"] != "connected" and not before["recent"]

    def journal(args, **kwargs):
        assert [x for x in args if x.startswith("_UID=")] == ["_UID=202"]
        assert "--since=@13600" in args
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")
    watch.subprocess = types.SimpleNamespace(run=journal)
    with pytest.raises(SystemExit):
        watch.follow()
    after = status(watch, capsys)
    assert after["monitor"] == "connected" and after["gap"] and not after["recent"]


def test_relay_requires_owner_matching_repo_and_system_service(watch, capsys):
    msg = watch.PREFIX + json.dumps(dict(kind="alert", repo="sekond/App", text="blocked"))
    rows = [entry(msg, "u") | {"_SYSTEMD_USER_UNIT": "claude-build-serial@App.service"},
            entry(msg, "o") | {"_UID": "123"},
            entry(msg, "x") | {"_SYSTEMD_UNIT": "claude-build-serial@Other.service"},
            entry(msg, "s") | {"_SYSTEMD_UNIT": "claude-build-serial@App.scope"},
            entry(msg, "ok")]
    poll(watch, rows)
    assert [a["cursor"] for a in status(watch, capsys)["recent"]] == ["ok"]


@pytest.mark.parametrize("found", [[], ["next"], ["c1", "next"], ["c1"]])
def test_checkpoint_seek_must_find_exact_saved_row(watch, found):
    def journal(args, **kwargs):
        rows = [json.dumps(entry("notice", pos)) for pos in found]
        return types.SimpleNamespace(returncode=0, stdout="\n".join(rows), stderr="")
    watch.subprocess = types.SimpleNamespace(run=journal)
    rows, cursor, error = watch.read_new(202, "c1", 90000)
    if "c1" not in found:
        assert error and cursor is None and not rows
    else:
        assert not error and cursor == found[-1]
        assert [row["__CURSOR"] for row in rows] == found[1:]


def test_previous_owner_alerts_are_hidden_before_and_after_poll(watch, capsys, monkeypatch):
    poll(watch, [entry(watch.PREFIX + json.dumps(dict(kind="alert", repo="sekond/App", text="B")))])
    assert status(watch, capsys)["recent"][0]["text"] == "B"
    monkeypatch.setattr(watch.os, "getuid", lambda: 303)
    assert not status(watch, capsys)["recent"]
    poll(watch)
    assert not status(watch, capsys)["recent"]


def test_routed_alert_replay_across_cursors_and_private_fields(watch, capsys):
    notice = dict(repo="sekond/App", kind="alert", run_id="a"*32, event_id="e"*64, text="SECRET",
                  phase="completed", milestone="7", invocation_id="c"*32, prompt="SECRET")
    row = entry(watch.PREFIX + json.dumps(notice))
    poll(watch, [row])
    output = capsys.readouterr().out
    assert "SECRET" not in output and "e"*64 in output and "b"*32 in output
    poll(watch, [row | {"__CURSOR": "new-cursor"}])
    assert not capsys.readouterr().out
    kept = status(watch, capsys)["recent"]
    assert len(kept) == 1 and "SECRET" not in str(kept) and kept[0]["milestone"] == "7"
