"""Offline snapshots of both systemd scopes, a run record and the tracking API."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/build-status"))

RUN, UNIT = "a" * 32, "b" * 32
URL = "https://api.github.com/repos/sekond/App/issues/8"
SUMMARY = f"### Build summary: `Atlas`\n<!-- build-run: {RUN} -->\n\n**2 merged, 0 blocked, 0 waiting.**"


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    folder = tmp_path / "App"
    folder.mkdir()
    record = folder / ".build/current-run.json"
    record.parent.mkdir()
    current = dict(repo="sekond/App", run_id=RUN, invocation_id=UNIT, milestone="Atlas", tracking=8)
    journal = dict(__REALTIME_TIMESTAMP="100", INVOCATION_ID=UNIT)
    state = dict(record=record, current=current, system=journal, user=None, active="inactive",
                 issue=dict(title="Build: Atlas", number=8, url=URL, comments=3),
                 pages=[[dict(id=1, issue_url=URL, body=SUMMARY.replace(RUN, "0" * 32))],
                        [dict(id=2, issue_url=URL, body=SUMMARY), dict(id=3, issue_url=URL, body="Thanks!")]])
    record.write_text(json.dumps(current))

    def read(cmd, **kwargs):
        if cmd[0] == "systemctl" and "show" in cmd:
            return state["active"] + "\n"
        if cmd[0] == "journalctl" and "-u" in cmd:
            unit = cmd[cmd.index("-u") + 1]
            row = state["system"] if "--user" not in cmd else (state["user"] if "@" not in unit else None)
            return json.dumps(row) if row else ""
        if cmd[:4] == ("gh", "api", "--hostname", "github.com"):
            if cmd[4:] == ("repos/sekond/App/issues/8",):
                return json.dumps(state["issue"])
            if cmd[4:] == ("repos/sekond/App/issues/8/comments?per_page=100", "--paginate", "--slurp"):
                if state.get("retry"):
                    state["retry"]()
                return json.dumps(state["pages"])
        raise AssertionError(f"Unexpected operation: {cmd}")

    monkeypatch.setattr(subprocess, "check_output", read)
    return state


def result(snapshot, milestone=None):
    import build_status
    return build_status.report(snapshot["record"].parent.parent, milestone)


def test_paged_current_summary_with_later_unrelated_comment(snapshot):
    before = snapshot["record"].read_bytes()
    text = result(snapshot, "Atlas")
    assert "2 merged" in text and "#8" in text and "Thanks!" not in text
    assert snapshot["record"].read_bytes() == before


def test_isolated_export_never_falls_back_to_owner_clone(snapshot, tmp_path):
    import build_status
    root = snapshot["record"].parent.parent
    export = tmp_path / "export.json"
    assert "No confirmed result" in build_status.report(root, status_export=export)
    export.write_bytes(snapshot["record"].read_bytes())
    snapshot["record"].write_text("stale")
    assert "2 merged" in build_status.report(root, status_export=export)
    export.write_text(json.dumps(dict(snapshot["current"], invocation_id="f"*32)))
    assert "No confirmed result" in build_status.report(root, status_export=export)


@pytest.mark.parametrize("change", ["active", "activating", "failed", "deactivating", "unknown"])
def test_not_confirmed_while_running_or_failed(snapshot, change):
    snapshot["active"] = change
    assert "No confirmed result" in result(snapshot)


@pytest.mark.parametrize("problem", ["missing", "malformed", "fresh retry", "repo", "invocation", "no journal",
                                     "new unit", "other title", "other number", "other issue", "other milestone",
                                     "duplicate", "double marker", "partial page", "no totals", "pull request",
                                     "no tracking", "bad id", "retry during read", "unit during read"])
def test_stale_ambiguous_or_interrupted_attempt(snapshot, problem):
    d = snapshot
    record = d["record"]
    comment = d["pages"][1][0]
    if problem == "missing":
        record.unlink()
    elif problem == "malformed":
        record.write_text("bad")
    elif problem in {"fresh retry", "repo", "invocation", "no tracking", "bad id"}:
        update = {"fresh retry": {"run_id": "c" * 32}, "repo": {"repo": "sekond/Other"},
                  "invocation": {"invocation_id": None}, "no tracking": {"tracking": None},
                  "bad id": {"run_id": "?"}}[problem]
        record.write_text(json.dumps(dict(d["current"], **update)))
    elif problem == "no journal":
        d["system"] = None
    elif problem == "new unit":
        d["user"] = dict(__REALTIME_TIMESTAMP="101", _SYSTEMD_INVOCATION_ID="c" * 32)
    elif problem == "other title":
        d["issue"]["title"] = "Build: Other"
    elif problem == "other number":
        d["issue"]["number"] = 99
    elif problem == "other issue":
        comment["issue_url"] = URL + "0"
    elif problem == "other milestone":
        comment["body"] = SUMMARY.replace("Atlas", "Other")
    elif problem == "duplicate":
        d["pages"][0][0]["body"] = SUMMARY
    elif problem == "double marker":
        comment["body"] += f"\n<!-- build-run: {'c' * 32} -->"
    elif problem == "partial page":
        d["pages"].pop(0)
    elif problem == "no totals":
        comment["body"] = SUMMARY.split("**")[0]
    elif problem == "pull request":
        d["issue"]["pull_request"] = {}
    elif problem == "retry during read":
        d["retry"] = lambda: record.write_text(json.dumps(dict(d["current"], run_id="c" * 32)))
    elif problem == "unit during read":
        d["retry"] = lambda: d.update(active="active")
    text = result(d)
    assert "No confirmed result" in text and "2 merged" not in text


def test_requested_milestone_must_match(snapshot):
    assert "No confirmed result" in result(snapshot, "Other")


def test_conflicting_record_fields_do_not_pick_the_last_id(snapshot):
    record = snapshot["record"]
    record.write_text('{"run_id": "' + 'f' * 32 + '",' + record.read_text()[1:])
    assert "No confirmed result" in result(snapshot)


def test_transient_service_collected_after_usage_limit(snapshot):
    snapshot.update(system=None, user=dict(__REALTIME_TIMESTAMP="100", USER_INVOCATION_ID=UNIT))
    snapshot["pages"][1][0]["body"] = SUMMARY.replace("**2", "**The run ended early at a usage limit:** reset.\n\n**2")
    assert "Ended early" in result(snapshot)
