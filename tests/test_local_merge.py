"""Exercise the plugin with a disposable origin and fake GitHub API. Never contact GitHub."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/local-merge"))
import guard  # noqa: E402

REPO = "sekond/example"
MERGE = "d" * 40


def git(*args):
    return subprocess.check_output(("git", *args), text=True).strip()


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "-b", "next")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    git("remote", "add", "origin", str(tmp_path))
    git("commit", "--allow-empty", "-m", "base")
    base = git("rev-parse", "HEAD")
    git("checkout", "-b", "feature")
    Path("app").write_text("code")
    git("add", "app")
    git("commit", "-m", "feature")
    head, tree = git("rev-parse", "HEAD", "HEAD^{tree}").splitlines()
    git("update-ref", "refs/pull/42/head", head)

    state = {
        "pr": {"number": 42, "state": "open", "draft": False, "user": {"id": 9},
               "base": {"repo": {"full_name": REPO}, "ref": "next", "sha": base},
               "head": {"repo": {"full_name": REPO}, "sha": head}},
        "reviews": [[{"id": 11, "user": {"id": 8, "type": "User"}, "author_association": "MEMBER",
                      "state": "APPROVED", "commit_id": head}]],
        "checks": [{"id": 32, "app": {"slug": "github-actions"}, "head_sha": head, "name": "test",
                    "status": "completed", "conclusion": "failure", "output": {"annotations_count": 1},
                    "details_url": f"https://github.com/{REPO}/actions/runs/123/job/789"}],
        "job": {"steps": [], "head_sha": head, "check_run_url": f"https://api.github.com/repos/{REPO}/check-runs/32"},
        "message": "The job was not started because recent account payments have failed or your spending limit needs to be increased.",
        "writes": [],
        "statuses": {"sha": head, "total_count": 0, "statuses": []},
        "actual": {"sha": MERGE, "tree": {"sha": tree}, "parents": [{"sha": base}]},
    }

    def api(path, *args):
        path = path.removeprefix(f"repos/{REPO}/")
        if path == "pulls/42":
            return state["pr"]
        if path == "pulls/42/reviews?per_page=100" and args == ("--paginate", "--slurp"):
            return state["reviews"]
        if path == f"commits/{state['job']['head_sha']}/check-runs?per_page=100":
            return {"total_count": len(state["checks"]), "check_runs": state["checks"]}
        if path == f"commits/{state['job']['head_sha']}/status?per_page=100":
            return state["statuses"]
        if path == "check-runs/32/annotations?per_page=100":
            return [{"message": state["message"]}]
        if path == "actions/jobs/789":
            return state["job"]
        if path == "pulls/42/merge":
            state["writes"].append(args)
            return {"merged": True, "sha": MERGE}
        if path == f"git/commits/{MERGE}":
            return state["actual"]
        raise AssertionError(path)

    monkeypatch.setattr(guard, "api", api)
    return state


def prepare():
    guard.prepare(Path("scratch"), REPO, 42, "next")
    Path("scratch/results.json").write_text(json.dumps({
        "non_production": True, "jobs": {"test": {"result": "pass", "summary": "pytest -q: 13 passed"}}
    }))
    return guard.report(Path("scratch"))


def test_squash_only_approved_head_and_verify_result(case):
    approval = prepare()
    pr = case["pr"]
    head = pr["head"]["sha"]
    assert git("-C", "scratch/src", "rev-parse", "HEAD") == head
    assert guard.merge(Path("scratch"), approval) == MERGE
    assert case["writes"] == [("-X", "PUT", "-f", "merge_method=squash", "-f", f"sha={head}")]


@pytest.mark.parametrize("problem", ["failure", "pending", "error", "incomplete", "stale"])
def test_external_status_must_still_pass(case, problem):
    status = case["statuses"]
    status.update(total_count=1, statuses=[{"state": "success"}])
    approval = prepare()
    if problem == "stale":
        status["sha"] = "b" * 40
    elif problem == "incomplete":
        status["total_count"] = 2
    else:
        status["statuses"][0]["state"] = problem
    with pytest.raises(ValueError):
        guard.merge(Path("scratch"), approval)
    assert case["writes"] == []


@pytest.mark.parametrize("change", ["repo", "number", "target", "base", "head", "dirty", "checkout", "approval",
                                    "tests", "failure", "production", "missing", "auth", "steps", "fork", "remote"])
def test_any_drift_or_incomplete_evidence_stops_before_merge(case, change):
    approval = prepare()
    pr = case["pr"]
    if change == "repo":
        pr["base"]["repo"]["full_name"] = "elsewhere/example"
    if change == "number":
        pr["number"] = 43
    if change == "target":
        pr["base"]["ref"] = "main"
    if change in ("base", "head"):
        pr[change]["sha"] = "a" * 40
    if change == "dirty":
        Path("scratch/src/app").write_text("other")
    if change == "checkout":
        git("-C", "scratch/src", "checkout", pr["base"]["sha"])
    if change == "approval":
        approval = "merge"
    if change in ("tests", "failure", "production", "missing"):
        path = Path("scratch/results.json")
        data = json.loads(path.read_text())
        if change == "production":
            data["non_production"] = False
        elif change == "missing":
            data["jobs"] = {}
        elif change == "failure":
            data["jobs"]["test"]["result"] = "fail"
        else:
            data["jobs"]["test"]["summary"] = "other run"
        path.write_text(json.dumps(data))
        if change != "tests":
            with pytest.raises(ValueError):
                guard.report(Path("scratch"))
    if change == "auth":
        case["message"] = "Authentication failed. Check billing settings."
    if change == "steps":
        case["job"]["steps"] = [{"name": "Run tests"}]
    if change == "fork":
        pr["head"]["repo"]["full_name"] = "other/example"
    if change == "remote":
        git("update-ref", "refs/heads/next", pr["head"]["sha"])
    with pytest.raises(ValueError):
        guard.merge(Path("scratch"), approval)
    assert case["writes"] == []


@pytest.mark.parametrize("problem", ["auth", "missing", "real failure", "version", "untested base", "direct deploy",
                                     "mandatory ci", "standalone", "serial"])
def test_ineligible_fallback(case, problem):
    if problem == "auth":
        case["message"] = "The job was not started because GitHub authentication failed."
    if problem == "missing":
        case["checks"].clear()
    if problem == "real failure":
        case["checks"].append({**case["checks"][0], "conclusion": "cancelled"})
    if problem in ("version", "untested base", "direct deploy", "mandatory ci", "standalone", "serial"):
        if problem == "direct deploy":
            Path(".ship-kit.yml").write_text("integration_branch: next\nbuild:\n  allow_main_deploy: true\n")
        elif problem == "mandatory ci":
            Path(".ship-kit.yml").write_text("integration_branch: next\nbuild:\n  required_checks: [test]\n")
        elif problem in ("standalone", "serial"):
            Path("scripts").mkdir()
            name = "standalone_review.py" if problem == "standalone" else "build_serial.py"
            (Path("scripts") / name).write_text("# managed")
        else:
            Path("VERSION").write_text("1.2.3")
        git("add", ".")
        git("commit", "-m", "release")
        if problem != "untested base":
            case["pr"]["head"]["sha"] = case["checks"][0]["head_sha"] = case["job"]["head_sha"] = git("rev-parse", "HEAD")
            case["statuses"]["sha"] = git("rev-parse", "HEAD")
            case["reviews"][0][0]["commit_id"] = git("rev-parse", "HEAD")
            git("update-ref", "refs/pull/42/head", git("rev-parse", "HEAD"))
        else:
            case["pr"]["base"]["sha"] = git("rev-parse", "HEAD")
            git("update-ref", "refs/heads/next", git("rev-parse", "HEAD"))
    reason = "mandatory" if problem in ("mandatory ci", "standalone", "serial") else None
    with pytest.raises((ValueError, subprocess.CalledProcessError), match=reason):
        prepare()
    assert case["writes"] == []


@pytest.mark.parametrize("problem", ["missing", "stale", "self", "unknown", "bot", "changes", "dismissed", "replaced"])
def test_current_independent_review_is_bound_to_owner_approval(case, problem):
    approval = prepare()
    review = case["reviews"][0][0]
    if problem == "missing":
        case["reviews"] = [[]]
    elif problem == "stale":
        review["commit_id"] = case["pr"]["base"]["sha"]
    elif problem == "self":
        review["user"]["id"] = 9
    elif problem == "unknown":
        review["author_association"] = "NONE"
    elif problem == "bot":
        review["user"]["type"] = "Bot"
    elif problem == "changes":
        case["reviews"].append([dict(review, id=12, state="CHANGES_REQUESTED")])
    elif problem == "dismissed":
        review["state"] = "DISMISSED"
    else:
        review["id"] = 12
    with pytest.raises(ValueError):
        guard.merge(Path("scratch"), approval)
    assert case["writes"] == []


@pytest.mark.parametrize("field", ["tree", "parents", "sha"])
def test_post_merge_drift_is_an_incident(case, field):
    approval = prepare()
    case["actual"][field] = {"tree": {"sha": "a" * 40}, "sha": "b" * 40, "parents": [{"sha": "c" * 40}]}[field]
    with pytest.raises(ValueError, match="merged"):
        guard.merge(Path("scratch"), approval)
    assert len(case["writes"]) == 1
