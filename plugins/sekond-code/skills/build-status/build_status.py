"""Read a single systemd attempt and its exact tracking comment. No mutations."""
import argparse
import json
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


def latest_invocation(name):
    """Transient services disappear after --collect. Also check the last journal entry."""
    entries = []
    installed = f"claude-build-serial@{name}.service"
    fallback = f"claude-build-serial-{name}.service"
    for scope, unit in [((), installed), (("--user",), fallback), (("--user",), installed)]:
        state = read("systemctl", *scope, "show", unit, "--property=ActiveState", "--value")
        if state != "inactive":
            raise ValueError("Unit running, failed or unknown")
        line = read("journalctl", *scope, "-u", unit, "--no-pager", "-n", "1", "--output=json")
        if line:
            row = json.loads(line)
            # Manager messages identify the subject separately from the logging process.
            identity = row.get("USER_INVOCATION_ID") or row.get("INVOCATION_ID") or row.get("_SYSTEMD_INVOCATION_ID")
            entries.append((int(row["__REALTIME_TIMESTAMP"]), identity))
    latest = max(t for t, _ in entries)
    candidates = [identity for t, identity in entries if t == latest]
    if len(candidates) != 1:
        raise ValueError("Ambiguous unit history")
    return candidates[0]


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


def report(root, milestone=None, status_export=None):
    try:
        record = root / ".build/current-run.json" if status_export is None else status_export
        if status_export is not None and not record.is_absolute():
            raise ValueError("Expected an absolute operator export path")
        run = json.loads(record.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
        if (not re.fullmatch(r"[a-zA-Z0-9_.-]+", root.name) or run["repo"] != f"sekond/{root.name}"
                or not IDENTITY.fullmatch(run["run_id"]) or not IDENTITY.fullmatch(run["invocation_id"])
                or type(run["tracking"]) is not int or run["tracking"] < 1
                or not run["milestone"].strip() or len(run["milestone"].splitlines()) != 1
                or (milestone is not None and run["milestone"] != milestone)):
            raise ValueError("No matching run")
        if latest_invocation(root.name) != run["invocation_id"]:
            raise ValueError("Another invocation")
        totals = summary(run)
        if (latest_invocation(root.name) != run["invocation_id"]
                or json.loads(record.read_text(encoding="utf-8"), object_pairs_hook=unique_fields) != run):
            raise ValueError("Attempt changed")
        return f"{run['repo']} #{run['tracking']} ({run['milestone']}) {totals}"
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError):
        return "No confirmed result. Check the current attempt and journal."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--milestone")
    parser.add_argument("--status-export", type=Path, help="Read-only current-run.json supplied by the operator")
    args = parser.parse_args()
    print(report(Path.cwd(), args.milestone, args.status_export))
