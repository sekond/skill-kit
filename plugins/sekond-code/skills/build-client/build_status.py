"""Read a single systemd attempt and its exact tracking comment. No mutations."""
import argparse
import hashlib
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


def latest_invocation(root, *, expected_states=("inactive",)):
    """Match the installed owner unit and the subject of its latest journal entry."""
    name, uid = owner(root)
    unit = f"claude-build-serial@{root.name}.service"
    legacy = subprocess.run(["systemctl", "--user", "is-active", unit, f"claude-build-serial-{root.name}.service"],
                            text=True, timeout=15, capture_output=True)
    if (legacy.returncode not in {3, 4} or legacy.stderr
            or legacy.stdout.splitlines() != ["inactive", "inactive"]):
        raise ValueError("Legacy unit busy or unknown")
    fields = read("systemctl", "show", unit, "--property=ActiveState,User,WorkingDirectory")
    service = unique_fields([line.split("=", 1) for line in fields.splitlines()])
    if (service.pop("ActiveState", None) not in expected_states
            or service != dict(User=name, WorkingDirectory=str(root))):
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


PHASES = {"prepare", "implementation", "review", "active", "push", "publish", "ci", "merge",
          "waiting", "hold", "completed"}
OUTCOMES = {None, "implemented", "approve", "changes", "escalate", "unavailable", "capacity", "timeout",
            "access_denied", "invalid_response", "gate_failed", "interrupted", "attempt_limit", "merged", "completed"}
EVENT_KEYS = set("id version run invocation issue phase role provider model actual_model reason reset elapsed_ms "
                 "attempt ci round checkpoint outcome usage extra_cents".split())


def routed_events(data):
    """Verify indexed controller events. A reconnect may repeat a previously verified row."""
    events, seen = [], {}
    for event in data["events"]:
        if event.keys() != EVENT_KEYS:
            raise ValueError("Unknown event shape")
        key = event["id"]
        row = {k: v for k, v in event.items() if k != "id"}
        if key in seen:
            if seen[key] != row:
                raise ValueError("Conflicting event")
            continue
        raw = json.dumps([data["run"], len(events), row], sort_keys=True, separators=(",", ":"), allow_nan=False)
        if (hashlib.sha256(raw.encode()).hexdigest() != key or row["run"] != data["run"]
                or not IDENTITY.fullmatch(row["invocation"]) or row["phase"] not in PHASES
                or row["version"] != 1 or type(row["version"]) is not int
                or row["role"] not in (None, "implementation", "review", "planning", "advice")
                or row["provider"] not in (None, "claude", "codex")
                or (row["outcome"] not in OUTCOMES and not (
                    row["role"] == "advice" and row["outcome"] in ("recommend", "reject", "council_unavailable")))
                or row["reason"] not in (None, "preferred", "fallback", "rank", "same_provider_fresh", "cross_provider")
                or row["ci"] not in (None, "green", "red", "pending", "ambiguous", "unknown")
                or row["checkpoint"] is not None and not re.fullmatch("(?:[0-9a-f]{40}|[0-9a-f]{64})", row["checkpoint"])
                or any(row[k] is not None and not re.fullmatch(
                    r"claude-[a-z]+-\d+-\d+(?:-\d+)?|gpt-\d+\.\d+(?:-[a-z0-9.]+)*", row[k])
                       for k in ("model", "actual_model"))):
            raise ValueError("Missing or invalid event evidence")
        usage = row["usage"]
        if usage is not None and (not isinstance(usage, dict) or usage.keys() != {"input_tokens", "output_tokens"}):
            raise ValueError("Unknown usage")
        counts = [row[k] for k in ("attempt", "round", "reset", "elapsed_ms", "extra_cents")]
        if (type(row["issue"]) is not int or row["issue"] < 1
                or any(n is not None and (type(n) is not int or n < 0) for n in counts + list((usage or {}).values()))):
            raise ValueError("Invalid metric")
        if events and events[-1]["phase"] == "completed":
            raise ValueError("Unexpected event after final")
        events.append(event)
        seen[key] = row
    if (not events or events[-1]["invocation"] != data["invocation"] or events[-1]["phase"] != data["phase"]
            or (events[-1]["outcome"] == "completed") != (data["phase"] == "completed")):
        raise ValueError("Incomplete history")
    return events


def summary_body(number, run, events):
    """Reconstruct ship-kit build_remote.summary from the events before completion."""
    counts, results, providers = {}, {}, {}
    for event in events:
        issue = event["issue"]
        counts[issue] = max(counts.get(issue, 0), event["attempt"] or 0)
        if event["outcome"] in ("merged", "blocked", "held", "failed", "interrupted", "waiting"):
            results[issue] = event["outcome"]
        if event["provider"] in ("claude", "codex") and event["role"] in ("implementation", "review"):
            providers.setdefault(issue, {})[event["role"]] = event["provider"]
    lines = [f"### Build summary for milestone {number}", f"<!-- build-run: {run} -->", "",
             f"{len(events)} recorded events across {len(counts)} issues."]
    for issue, attempts in counts.items():
        used = providers.get(issue, {})
        lines.append(f"- #{issue} · {results.get(issue, 'unconfirmed')} · {attempts} attempts"
                     f" · worker {used.get('implementation', 'unknown')} · review {used.get('review', 'unknown')}")
    return "\n".join(lines)


def routed_summary(data, number, events):
    repo = data["repo"]
    link = re.fullmatch(r"https://github\.com/" + re.escape(repo) + r"/issues/([1-9]\d*)#issuecomment-([1-9]\d*)",
                        data["summary"] or "")
    if not link:
        raise ValueError("Invalid summary URL")
    path = f"repos/{repo}/issues/{link[1]}"
    api = ("gh", "api", "--hostname", "github.com")
    issue = json.loads(read(*api, path), object_pairs_hook=unique_fields)
    pages = json.loads(read(*api, path + "/comments?per_page=100", "--paginate", "--slurp"),
                       object_pairs_hook=unique_fields)
    rows = [c for page in pages for c in page]
    if ("pull_request" in issue or issue["url"] != f"https://api.github.com/{path}"
            or issue["number"] != int(link[1]) or issue["comments"] != len(rows)
            or any(c["issue_url"] != issue["url"] for c in rows) or len({c["id"] for c in rows}) != len(rows)):
        raise ValueError("Incomplete tracking evidence")
    marker = f"<!-- build-run: {data['run']} -->"
    comment, = [c for c in rows if marker in c["body"]]
    if (not events or comment["id"] != int(link[2]) or comment["html_url"] != data["summary"]
            or comment["body"] != summary_body(number, data["run"], events)):
        raise ValueError("Summary mismatch")


def routed_report(root, number, read_status, *, recovering=False):
    """No cursor, reminder or service writes. Never echo journal or GitHub content."""
    data = read_status()
    if (data.keys() != {"version", "repo", "run", "invocation", "approval", "phase", "events", "summary"}
            or type(data["version"]) is not int or data["version"] != 1
            or not re.fullmatch("[A-Za-z0-9._-]+", root.name) or data["repo"] != f"sekond/{root.name}"
            or not IDENTITY.fullmatch(data["run"]) or not IDENTITY.fullmatch(data["invocation"])
            or not re.fullmatch("[0-9a-f]{64}", data["approval"])):
        raise ValueError("Unexpected run identity")
    events = routed_events(data)
    phase = data["phase"]
    actions = {"completed": "Read the verified summary. No restart.",
               "waiting": "Check capacity or CI and verify the checkpoint before approved recovery.",
               "hold": "Resolve the blocker with the owner before proceeding."}
    states = ("inactive", "failed") if phase in ("waiting", "hold") else ("active",)
    if phase == "completed":
        states = ("inactive",)

    def pending():
        return any(os.path.lexists(root / ".build" / path) for path in ("pending-run", "route-intent"))

    if recovering:
        # A crash can leave a nonterminal phase. Only the owner can reconcile its marker.
        if phase in ("hold", "completed") or pending():
            raise ValueError("Recovery requires a reconciled, resumable run")
        states = ("inactive", "failed")
    interrupted = False
    try:
        invocation = latest_invocation(root, expected_states=states)
    except ValueError:
        if states != ("active",) or recovering:
            raise
        states = ("inactive", "failed")
        invocation = latest_invocation(root, expected_states=states)
        interrupted = True
    if invocation != data["invocation"]:
        raise ValueError("Stale invocation")
    if phase == "completed":
        routed_summary(data, number, events[:-1])
    elif data["summary"] is not None:
        raise ValueError("Premature summary")
    if (read_status() != data or latest_invocation(root, expected_states=states) != data["invocation"]
            or recovering and pending()):
        raise ValueError("Attempt changed")
    if interrupted:
        actions[phase] = ("Interrupted. Reconcile the pending marker and confirm the same run before recovery."
                          if pending() else "Interrupted. Verify this checkpoint and obtain approval before recovery.")
    return dict(data, events=events, monitor="unknown", next=actions.get(phase, "Inspect status again. Do not restart."))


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
