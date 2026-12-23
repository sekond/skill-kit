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
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "pwd", types.ModuleType("pwd"))
    spec = importlib.util.spec_from_file_location("watch", WATCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.STATE = tmp_path
    module.watched_uids = lambda: (202, [101, 202])
    module.time = types.SimpleNamespace(time=lambda: 100000, sleep=lambda _: sys.exit())
    return module


def poll(watch, rows=(), error=""):
    watch.read_new = lambda uids, cursor, since: (rows, rows[-1]["__CURSOR"] if rows else cursor, error)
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
    assert "quiet" not in capsys.readouterr().out  # dedicated account has no timer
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
    def check_start(uids, cursor, since):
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


def test_watch_armed_before_dedicated_account_is_not_covering_it(watch, capsys):
    watch.watched_uids = lambda: (None, [101])
    poll(watch)
    watch.watched_uids = lambda: (202, [101, 202])
    assert status(watch, capsys)["monitor"] != "connected"


@pytest.mark.parametrize("found", [[], ["next"], ["c1", "next"], ["c1"]])
def test_checkpoint_seek_must_find_exact_saved_row(watch, found):
    def journal(args, **kwargs):
        rows = [json.dumps(entry("notice", pos)) for pos in found]
        return types.SimpleNamespace(returncode=0, stdout="\n".join(rows), stderr="")
    watch.subprocess = types.SimpleNamespace(run=journal)
    rows, cursor, error = watch.read_new([202], "c1", 90000)
    if "c1" not in found:
        assert error and cursor is None and not rows
    else:
        assert not error and cursor == found[-1]
        assert [row["__CURSOR"] for row in rows] == found[1:]
