"""Local CI fallback for a same-repo, non-production squash. No deploy or bypass."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args):
    return subprocess.check_output(args, text=True, encoding="utf-8", timeout=90).strip()


def api(path, *args):
    return json.loads(run("gh", "api", "--hostname", "github.com", path, *args))


def billing_jobs(repo, head):
    """Only completed Actions failures with no executed steps and a billing refusal qualify."""
    root = f"repos/{repo}"
    status = api(f"{root}/commits/{head}/status?per_page=100")
    require(status["sha"] == head and len(status["statuses"]) == status["total_count"]
            and all(s["state"] == "success" for s in status["statuses"]),
            "Incomplete, stale or unsuccessful external status")
    data = api(f"{root}/commits/{head}/check-runs?per_page=100")
    runs = data["check_runs"]
    require(len(runs) == data["total_count"], "Incomplete check listing")
    refused = {}
    for check in runs:
        require(check["head_sha"] == head and check["status"] == "completed", "Stale or pending check")
        if check["conclusion"] == "success":
            continue
        require(check["conclusion"] == "failure" and check["app"]["slug"] == "github-actions",
                "Not a GitHub Actions failure")
        match = re.fullmatch(rf"https://github.com/{re.escape(repo)}/actions/runs/\d+/job/(\d+)",
                             check["details_url"])
        require(match, "Cannot identify Actions job")
        job = api(f"{root}/actions/jobs/{match[1]}")
        url = f"{root}/check-runs/{check['id']}"
        require(job["steps"] == [] and job["head_sha"] == head and
                job["check_run_url"] == f"https://api.github.com/{url}", "Steps ran or job identity changed")
        notes = api(f"{url}/annotations?per_page=100")
        require(notes and len(notes) == check["output"]["annotations_count"] and all(
            re.search(r"^The job was not started because (?:recent account payments have failed|"
                      r"your spending limit needs to be increased|your account is locked due to a billing issue)\b",
                      note["message"], re.I) for note in notes), "Missing or non-billing refusal")
        require(check["name"] not in refused, "Ambiguous check name")
        refused[check["name"]] = check["id"]
    require(refused, "No billing refusal")
    return refused


def independent_review(repo, number, head, author):
    """Keep each reviewer's latest decision across the chronological review pages."""
    pages = api(f"repos/{repo}/pulls/{number}/reviews?per_page=100", "--paginate", "--slurp")
    require(isinstance(pages, list) and all(isinstance(page, list) for page in pages),
            "Incomplete review listing")
    decisions = {}
    seen = set()
    require(type(author) is int and author > 0, "Missing author")
    for page in pages:
        for review in page:
            rid, state = review["id"], review["state"]
            require(type(rid) is int and rid > 0 and rid not in seen, "Ambiguous review")
            seen.add(rid)
            if state == "COMMENTED":
                continue
            require(state in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}, "Unknown or pending review")
            uid = review["user"]["id"]
            require(type(uid) is int and uid > 0, "Unknown reviewer")
            decisions[uid] = review
    require(all(row["state"] != "CHANGES_REQUESTED" for row in decisions.values()), "Changes requested")
    approvals = {uid: row["id"] for uid, row in decisions.items()
                 if row["state"] == "APPROVED" and row["commit_id"] == head and uid != author
                 and row["user"]["type"] == "User" and row["author_association"] in {"MEMBER", "COLLABORATOR", "OWNER"}}
    require(approvals, "Missing current independent approval")
    return {str(uid): rid for uid, rid in approvals.items()}


def snapshot(repo, number, target):
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and number > 0, "Invalid repository or PR")
    pr = api(f"repos/{repo}/pulls/{number}")
    base, head = pr["base"], pr["head"]
    require(pr["number"] == number and pr["state"] == "open" and pr["draft"] is False
            and base["repo"]["full_name"] == head["repo"]["full_name"] == repo
            and base["ref"] == target, "Wrong repository, PR or target, draft, closed PR or fork")
    require(all(re.fullmatch("[0-9a-f]{40}", side["sha"]) for side in (base, head)), "Invalid commit")
    reviews = independent_review(repo, number, head["sha"], pr["user"]["id"])
    return dict(repo=repo, number=number, target=target, base=base["sha"], head=head["sha"], reviews=reviews)


def check_origin(c):
    expected = {f"refs/heads/{c['target']}": c["base"], f"refs/pull/{c['number']}/head": c["head"]}
    refs = run("git", "ls-remote", "--refs", "origin", *expected)
    require({ref: sha for sha, ref in (line.split() for line in refs.splitlines())} == expected,
            "Origin differs from approved PR or base")


def prepare(scratch, repo, number, target):
    c = snapshot(repo, number, target)
    check_origin(c)
    c["refusals"] = billing_jobs(repo, c["head"])
    run("git", "fetch", "--no-tags", "origin", f"refs/heads/{target}", f"refs/pull/{number}/head")
    run("git", "merge-base", "--is-ancestor", c["base"], c["head"])
    require(not run("git", "diff", "--name-only", c["base"], c["head"], "--", "VERSION"),
            "VERSION changed. Use /ship")
    for sha in (c["base"], c["head"]):
        require(not run("git", "ls-tree", "--name-only", sha, "--", "scripts/standalone_review.py",
                        "scripts/build_serial.py"), "Use the mandatory ship-kit checks and review")
        if run("git", "ls-tree", "--name-only", sha, "--", ".ship-kit.yml"):
            import yaml
            config = yaml.safe_load(run("git", "show", f"{sha}:.ship-kit.yml"))
            require(not config.get("build", {}).get("required_checks"), "Cannot replace mandatory CI")
            require(config.get("integration_branch", "main") == target
                    and not (target == "main" and config.get("deploy_workflow"))
                    and config.get("build", {}).get("allow_main_deploy", False) is False,
                    "Refusing promotion or deployment on integration")
    c["run"] = secrets.token_hex(16)  # A new test run always needs a new reply.
    c["tree"] = run("git", "rev-parse", c["head"] + "^{tree}")
    scratch.mkdir(mode=0o700)
    run("git", "worktree", "add", "--detach", str(scratch / "src"), c["head"])
    (scratch / "candidate.json").write_text(json.dumps(c, indent=2), encoding="utf-8")
    print(json.dumps(c, indent=2))


def evidence(scratch):
    c = json.loads((scratch / "candidate.json").read_text(encoding="utf-8"))
    results = json.loads((scratch / "results.json").read_text(encoding="utf-8"))
    jobs = results["jobs"]
    require(results["non_production"] is True, "Production requires /ship")
    require(jobs.keys() >= c["refusals"].keys() and all(
        item["result"] == "pass" and item["summary"].strip() for item in jobs.values()),
        "Missing or failed local job")
    git = ("git", "-C", str(scratch / "src"))
    require(run(*git, "rev-parse", "HEAD") == c["head"]
            and run(*git, "rev-parse", "HEAD^{tree}") == c["tree"]
            and not run(*git, "status", "--porcelain", "--untracked-files=all"),
            "Checkout changed or dirty")
    record = json.dumps({"candidate": c, "results": results}, sort_keys=True, indent=2)
    return c, record, "merge " + hashlib.sha256(record.encode()).hexdigest()[:16]


def report(scratch):
    _, record, approval = evidence(scratch)
    print(record)
    print(approval)
    return approval


def merge(scratch, approval):
    c, _, expected = evidence(scratch)
    require(approval == expected, "Approval missing or evidence changed")
    repo, n, head = c["repo"], c["number"], c["head"]
    require(billing_jobs(repo, head) == c["refusals"], "Refusal changed")
    check_origin(c)
    current = snapshot(repo, n, c["target"])
    require(all(c[k] == value for k, value in current.items()), "PR changed after checks")
    print(f"Requesting squash of {repo}#{n} at {head}. If interrupted verify its state before retrying.", flush=True)
    response = api(f"repos/{repo}/pulls/{n}/merge", "-X", "PUT", "-f", "merge_method=squash", "-f", f"sha={head}")
    require(response["merged"] is True, "Merge refused")
    sha = response["sha"]
    require(re.fullmatch("[0-9a-f]{40}", sha), "PR merged but merge SHA unknown")
    print(f"PR merged at {sha}. Verification pending.", flush=True)
    commit = api(f"repos/{repo}/git/commits/{sha}")
    require(commit["sha"] == sha and [p["sha"] for p in commit["parents"]] == [c["base"]]
            and commit["tree"]["sha"] == c["tree"], "PR merged with unexpected commit, parent or tree")
    print(f"Verified {sha} tree {c['tree']}. No deployment.")
    return sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("prepare")
    start.add_argument("scratch", type=Path)
    start.add_argument("repo")
    start.add_argument("number", type=int)
    start.add_argument("target")
    commands.add_parser("report").add_argument("scratch", type=Path)
    finish = commands.add_parser("merge")
    finish.add_argument("scratch", type=Path)
    finish.add_argument("--approval", required=True)
    args = vars(parser.parse_args())
    {"prepare": prepare, "report": report, "merge": merge}[args.pop("action")](**args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Stop. Verify PR state and leave production untouched. {exc}")
