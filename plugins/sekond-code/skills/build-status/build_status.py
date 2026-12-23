"""Read a single systemd attempt and its exact tracking comment. No mutations."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

IDENTITY = re.compile("[0-9a-f]{32}")
TOTALS = re.compile(r"\*\*[0-9]+ merged, [0-9]+ blocked, [0-9]+ waiting"
                    r"(?:, [0-9]+ (?:stopped|not started|closed by hand|unconfirmed))*\.\*\*")


def read(*cmd):
    return subprocess.check_output(cmd, text=True, encoding="utf-8", timeout=45).strip()


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate run fields")
    return fields


def owner(root):
    import pwd
    uid = os.getuid()
    account = pwd.getpwuid(uid)
    if (not uid or uid != os.geteuid() or root.stat().st_uid != uid
            or root != Path(account.pw_dir) / "repos" / root.name):
        raise ValueError("Unexpected owner checkout")
    return account.pw_name, uid


def latest_invocation(root):
    """Match the installed owner unit and the subject of its latest journal entry."""
    name, uid = owner(root)
    unit = f"claude-build-serial@{root.name}.service"
    legacy = subprocess.run(["systemctl", "--user", "is-active", unit, f"claude-build-serial-{root.name}.service"],
                            text=True, timeout=15, capture_output=True)
    if (legacy.returncode not in {3, 4} or legacy.stderr
            or legacy.stdout.splitlines() != ["inactive", "inactive"]):
        raise ValueError("Legacy unit busy or unknown")
    fields = read("systemctl", "show", unit, "--property=ActiveState,User,WorkingDirectory")
    if dict(line.split("=", 1) for line in fields.splitlines()) != dict(
            ActiveState="inactive", User=name, WorkingDirectory=str(root)):
        raise ValueError("Unit busy, failed or unexpected")
    journal = subprocess.run(["journalctl", "-u", unit, "--no-pager", "-n", "1", "--output=json"],
                             text=True, encoding="utf-8", timeout=45, capture_output=True, check=True)
    if journal.stderr.strip():
        raise ValueError("Incomplete journal coverage")
    row = json.loads(journal.stdout, object_pairs_hook=unique_fields)
    # Manager messages identify the subject separately from the logging process.
    if row.get("_SYSTEMD_USER_UNIT") or row.get("USER_INVOCATION_ID"):
        raise ValueError("Unexpected user unit")
    if row.get("_UID") == "0" and row.get("_PID") == "1" and row.get("UNIT") == unit:
        return row.get("INVOCATION_ID")
    if row.get("_UID") == str(uid) and row.get("_SYSTEMD_UNIT") == unit:
        return row.get("_SYSTEMD_INVOCATION_ID")
    raise ValueError("Unconfirmed journal source")


def summary(run):
    path = f"repos/{run['repo']}/issues/{run['tracking']}"
    url = f"https://api.github.com/{path}"
    api = ("gh", "api", "--hostname", "github.com")
    issue = json.loads(read(*api, path))
    if ("pull_request" in issue or issue["url"] != url or issue["number"] != run["tracking"]
            or issue["title"] != f"Build: {run['milestone']}"):
        raise ValueError("Wrong tracking issue")
    pages = json.loads(read(*api, path + "/comments?per_page=100", "--paginate", "--slurp"))
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        raise ValueError("Missing comments")
    comments = [row for page in pages for row in page]
    if len(comments) != issue["comments"] or len({c["id"] for c in comments}) != len(comments):
        raise ValueError("Incomplete comment history")
    marker = f"<!-- build-run: {run['run_id']} -->"
    matches = []
    for comment in comments:
        if comment["issue_url"] != url:
            raise ValueError("Wrong comment")
        lines = comment["body"].splitlines()
        if marker not in lines:
            continue
        if (lines[0] != f"### Build summary: `{run['milestone']}`"
                or sum("<!-- build-run:" in line for line in lines) != 1):
            raise ValueError("Ambiguous summary")
        totals, = [line for line in lines if TOTALS.fullmatch(line)]
        early = any(line.startswith("**The run ended early") for line in lines)
        matches.append(("Ended early. " if early else "") + totals.strip("*"))
    result, = matches
    return result


def report(root, milestone=None):
    try:
        record = root / ".build/current-run.json"
        run = json.loads(record.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        if (not re.fullmatch(r"[a-zA-Z0-9_.-]+", root.name) or run["repo"] != f"sekond/{root.name}"
                or not IDENTITY.fullmatch(run["run_id"]) or not IDENTITY.fullmatch(run["invocation_id"])
                or type(run["tracking"]) is not int or run["tracking"] < 1
                or not run["milestone"].strip() or len(run["milestone"].splitlines()) != 1
                or (milestone is not None and run["milestone"] != milestone)):
            raise ValueError("No matching run")
        pending = record.with_name("pending-run")
        if os.path.lexists(pending) or latest_invocation(root) != run["invocation_id"]:
            raise ValueError("Another invocation")
        totals = summary(run)
        if (latest_invocation(root) != run["invocation_id"] or os.path.lexists(pending)
                or json.loads(record.read_text(encoding="utf-8"), object_pairs_hook=unique_fields) != run):
            raise ValueError("Attempt changed")
        return f"{run['repo']} #{run['tracking']} ({run['milestone']}) {totals}"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
        return "No confirmed result. Check the current attempt and journal."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--milestone")
    args = parser.parse_args()
    print(report(Path.cwd(), args.milestone))
