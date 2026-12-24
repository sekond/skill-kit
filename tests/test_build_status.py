"""Offline snapshots of the owner-run system service, a run record and the tracking API."""
import json
import hashlib
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/build-status"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portable/build-client"))

SERVICE = "claude-build-serial@App.service"
RUN, UNIT = "a" * 32, "b" * 32
URL = "https://api.github.com/repos/sekond/App/issues/8"
SUMMARY = f"### Build summary: `Atlas`\n<!-- build-run: {RUN} -->\n\n**2 merged, 0 blocked, 0 waiting.**"


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    import build_status
    monkeypatch.setattr(build_status, "owner", lambda root: ("owner", 501), raising=False)
    folder = tmp_path / "App"
    folder.mkdir()
    record = folder / ".build/current-run.json"
    record.parent.mkdir()
    current = dict(repo="sekond/App", run_id=RUN, invocation_id=UNIT, milestone="Atlas", tracking=8)
    journal = dict(_UID="0", _PID="1", UNIT=SERVICE, INVOCATION_ID=UNIT)
    state = dict(record=record, current=current, system=journal, active="inactive", user="owner", checkout=str(folder),
                 issue=dict(title="Build: Atlas", number=8, url=URL, comments=3),
                 pages=[[dict(id=1, issue_url=URL, body=SUMMARY.replace(RUN, "0" * 32))],
                        [dict(id=2, issue_url=URL, body=SUMMARY), dict(id=3, issue_url=URL, body="Thanks!")]])
    record.write_text(json.dumps(current))

    def read(cmd, **kwargs):
        if cmd[0] in ("systemctl", "journalctl"):
            assert "--user" not in cmd and "claude-build-serial@App.service" in cmd
        if cmd[0] == "systemctl" and "show" in cmd:
            assert "--property=ActiveState,User,WorkingDirectory" in cmd
            return f'ActiveState={state["active"]}\nUser={state["user"]}\nWorkingDirectory={state["checkout"]}\n'
        if cmd[0] == "journalctl" and "-u" in cmd:
            row = state["system"]
            return json.dumps(row) if row else ""
        if cmd[:4] == ("gh", "api", "--hostname", "github.com"):
            if cmd[4:] == ("repos/sekond/App/issues/8",):
                return json.dumps(state["issue"])
            if cmd[4:] == ("repos/sekond/App/issues/8/comments?per_page=100", "--paginate", "--slurp"):
                if state.get("retry"):
                    state["retry"]()
                return json.dumps(state["pages"])
        raise AssertionError(f"Unexpected operation: {cmd}")

    def run(cmd, **kwargs):
        if cmd[:3] == ["systemctl", "--user", "is-active"]:
            return subprocess.CompletedProcess(cmd, 4, state.get("legacy", "inactive\ninactive\n"), "")
        assert cmd[0] == "journalctl"
        return subprocess.CompletedProcess(cmd, 0, read(cmd), state.get("journal_warning", ""))

    monkeypatch.setattr(subprocess, "check_output", read)
    monkeypatch.setattr(subprocess, "run", run)
    return state


def result(snapshot, milestone=None):
    import build_status
    return build_status.report(snapshot["record"].parent.parent, milestone)


def test_paged_current_summary_with_later_unrelated_comment(snapshot):
    before = snapshot["record"].read_bytes()
    text = result(snapshot, "Atlas")
    assert "2 merged" in text and "#8" in text and "Thanks!" not in text
    assert snapshot["record"].read_bytes() == before


def test_legacy_user_invocation_cannot_confirm_owner_service(snapshot):
    snapshot["system"] = dict(__REALTIME_TIMESTAMP="100", USER_INVOCATION_ID=UNIT)
    assert "No confirmed result" in result(snapshot)


def test_journal_permission_warning_fails_closed(snapshot):
    snapshot["journal_warning"] = "insufficient permissions"
    assert "No confirmed result" in result(snapshot)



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
        d["system"] = dict(__REALTIME_TIMESTAMP="101", _SYSTEMD_INVOCATION_ID="c" * 32)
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


def test_system_service_ended_after_usage_limit(snapshot):
    snapshot.update(system=dict(_UID="501", _SYSTEMD_UNIT=SERVICE, _SYSTEMD_INVOCATION_ID=UNIT))
    snapshot["pages"][1][0]["body"] = SUMMARY.replace("**2", "**The run ended early at a usage limit:** reset.\n\n**2")
    assert "Ended early" in result(snapshot)


@pytest.mark.parametrize("change", [
    dict(user="another"), dict(checkout="/other"), dict(legacy="inactive\nactive\n"),
    dict(system=dict(_UID="502", _SYSTEMD_UNIT=SERVICE, _SYSTEMD_INVOCATION_ID=UNIT)),
    dict(system=dict(_UID="501", _SYSTEMD_UNIT=SERVICE, INVOCATION_ID=UNIT)),
    dict(system=dict(_UID="0", _PID="1", UNIT="different", INVOCATION_ID=UNIT)),
])
def test_owner_service_identity(snapshot, change):
    snapshot.update(change)
    assert "No confirmed result" in result(snapshot)


@pytest.mark.parametrize("during", [False, True])
def test_never_confirm_interrupted_attempt(snapshot, during):
    def interrupt():
        snapshot["record"].with_name("pending-run").write_text(RUN)
    if during:
        snapshot["retry"] = interrupt
    else:
        interrupt()
    assert "No confirmed result" in result(snapshot)


def routed(phases=("active", "waiting")):
    data = dict(version=1, repo="sekond/App", run=RUN, invocation=UNIT, approval="d"*64,
                phase=phases[-1], events=[], summary=None)
    if phases[-1] == "completed":
        data["summary"] = "https://github.com/sekond/App/issues/8#issuecomment-2"
    for i, phase in enumerate(phases):
        ev = dict(version=1, run=RUN, invocation=UNIT if i else "c"*32, phase=phase, issue=9, role="implementation",
                  attempt=i+1, provider="codex" if i else "claude", model="gpt-5.2" if i else "claude-opus-4-7",
                  actual_model=None, reason="fallback" if i else "rank", reset=None, elapsed_ms=None, round=0,
                  ci="green", checkpoint="d"*40, outcome="completed" if phase == "completed" else None,
                  usage=None, extra_cents=None)
        ev["id"] = event_id(i, ev)
        data["events"].append(ev)
    return data


def event_id(i, ev):
    row = {k: v for k, v in ev.items() if k != "id"}
    return hashlib.sha256(json.dumps([RUN, i, row], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_routed(snapshot, data):
    import build_status
    return build_status.routed_report(snapshot["record"].parent.parent, 7, lambda: data)


@pytest.mark.parametrize("outcome", ["reject", "recommend", "council_unavailable"])
def test_advisor_result_is_visible_only_for_advice(snapshot, outcome):
    data = routed(("active", "hold"))
    snapshot["active"] = "failed"
    row = data["events"][-1]
    row.update(role="advice", outcome=outcome, usage=dict(input_tokens=2, output_tokens=1))
    row["id"] = event_id(1, row)
    assert read_routed(snapshot, data)["events"][-1] == row
    row["role"] = "review"
    row["id"] = event_id(1, row)
    with pytest.raises(ValueError):
        read_routed(snapshot, data)


@pytest.mark.parametrize("phase", ["active", "ci", "waiting", "hold", "review"])
def test_routed_status_offline_switch_and_unknown_usage(snapshot, phase):
    data = routed(("active", phase))
    snapshot["active"] = "failed" if phase in ("waiting", "hold") else "active"
    if phase == "waiting":
        row = data["events"][-1]
        row["ci"] = "ambiguous"
        row["id"] = event_id(1, row)
    original = json.dumps(data)
    report = read_routed(snapshot, data)
    assert report["phase"] == phase and report["next"] and report["monitor"] == "unknown"
    assert [row["provider"] for row in report["events"]] == ["claude", "codex"]
    assert report["events"][-1]["extra_cents"] is None and report["events"][-1]["reset"] is None
    assert json.dumps(data) == original


@pytest.mark.parametrize("problem", [None, "prior", "missing", "duplicate-final", "forged", "service",
                                     "rotation", "other-run", "bad-url", "secret", "unknown", "changed",
                                     "edited", "wrong-count", "wrong-provider", "extra-line"])
def test_routed_status_matches_one_final_summary_and_journal(snapshot, problem):
    data = routed(("active", "merge", "prepare", "completed"))
    for index, changes in enumerate([{}, {"role": "review"}, {"role": None, "outcome": "merged", "attempt": 2}]):
        data["events"][index].update(changes)
        data["events"][index]["id"] = event_id(index, data["events"][index])
    comment = snapshot["pages"][1][0]
    header = f"### Build summary for milestone 7\n<!-- build-run: {RUN} -->\n\n"
    comment.update(body=header + "3 recorded events across 1 issues.\n"
                   "- #9 · merged · 2 attempts · worker claude · review codex", html_url=data["summary"])
    if problem == "edited":
        comment["body"] = header + "0 recorded events across 0 issues.\nFailure"
    if problem == "wrong-count":
        comment["body"] = comment["body"].replace("3 recorded", "4 recorded")
    if problem == "wrong-provider":
        comment["body"] = comment["body"].replace("worker claude", "worker codex")
    if problem == "extra-line":
        comment["body"] += "\nSECRET"
    if problem == "prior":
        comment["body"] = comment["body"].replace(RUN, "0"*32)
    if problem == "missing":
        del data["events"][1]
    if problem == "duplicate-final":
        ev = data["events"][-1].copy()
        ev["id"] = event_id(4, ev)
        data["events"].append(ev)
    if problem == "forged":
        snapshot["system"]["_UID"] = "501"
    if problem == "service":
        snapshot["user"] = "someone-else"
    if problem == "rotation":
        snapshot["journal_warning"] = "missing journal"
    if problem == "other-run":
        data["run"] = "c"*32
    if problem == "bad-url":
        data["summary"] += "?SECRET"
    if problem in ("secret", "unknown"):
        row = data["events"][0]
        row["model" if problem == "secret" else "raw"] = "SECRET"
        row["id"] = event_id(0, row)
    if problem == "changed":
        snapshot["retry"] = lambda: snapshot["system"].update(INVOCATION_ID="c"*32)
    if problem:
        with pytest.raises(ValueError):
            read_routed(snapshot, data)
    else:
        data["events"].append(data["events"][-1].copy())
        report = read_routed(snapshot, data)
        assert report["summary"] == data["summary"] and "SECRET" not in str(report)
        assert sum(row["phase"] == "completed" for row in report["events"]) == 1


@pytest.mark.parametrize("pending", [True, False])
def test_stopped_checkpoint_is_readable_before_recovery(snapshot, pending):
    snapshot["active"] = "failed"
    data = routed(("active", "push"))
    marker = snapshot["record"].with_name("pending-run")
    if pending:
        marker.write_text(RUN)
    report = read_routed(snapshot, data)
    assert report["phase"] == "push" and "Interrupted" in report["next"]
    assert ("Reconcile" in report["next"]) == pending
    assert marker.exists() == pending


@pytest.mark.parametrize("name", ["claude", "codex"])
@pytest.mark.parametrize("case", ["waiting", "reconciled", "pending", "pending-late", "intent", "active",
                                  "stale", "stale-late", "wrong-run", "hold", "damaged"])
def test_recovery_rechecks_journal_and_complete_status(snapshot, monkeypatch, name, case):
    import client
    root = snapshot["record"].parent.parent
    monkeypatch.chdir(root)
    monkeypatch.setattr(client, "trusted_controller", lambda: None)
    data = routed(("active", "hold" if case == "hold" else "push" if case in ("reconciled", "active") else "waiting"))
    monkeypatch.setattr(client, "proposal", lambda response, number: response)
    marker = root / ".build/pending-run"
    if case in ("pending", "reconciled"):
        marker.write_text(RUN)
    if case == "reconciled":
        marker.unlink()  # owner completed the controller's reconciliation procedure
        snapshot["active"] = "failed"
    if case == "intent":
        (root / ".build/route-intent").write_text("prior launch")
    if case == "active":
        snapshot["active"] = "active"
    if case == "stale":
        snapshot["system"]["INVOCATION_ID"] = "9"*32
    if case == "damaged":
        data["events"][0]["id"] = "0"*64
    calls = []

    def request(tokens):
        calls.append(tokens[1])
        if tokens[1] == "verify":
            return dict(approval=data["approval"], plan=dict(repo=data["repo"]))
        if tokens[1] == "status":
            if calls.count("status") == 2:
                if case == "pending-late":
                    marker.write_text(RUN)
                if case == "stale-late":
                    snapshot["system"]["INVOCATION_ID"] = "9"*32
            return data
        return dict(version=1, repo=data["repo"], approval=data["approval"], phase="starting", run=RUN)

    monkeypatch.setattr(client, "request", request)
    args = [name, "recover", "7", "--approval", data["approval"], "--run", "e"*32 if case == "wrong-run" else RUN]
    if case in ("waiting", "reconciled"):
        assert client.run(args)["run"] == RUN
        assert calls == ["verify", "status", "status", "recover"]
    else:
        with pytest.raises(ValueError):
            client.run(args)
        assert "recover" not in calls
