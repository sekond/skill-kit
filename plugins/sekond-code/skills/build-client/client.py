"""Pass validated tokens to the trusted ship-kit build controller in the project root."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def command(tokens):
    """Transport only. The controller resolves preferences, checks approval and owns the lock."""
    client, action, milestone, *options = tokens
    providers = ("claude", "codex")
    if client not in providers or not re.fullmatch("[1-9][0-9]*", milestone):
        raise ValueError("Expected client and positive milestone number")
    if action in ("plan", "preview"):
        seen = set()
        flags = iter(options)
        for flag in flags:
            if flag == "--challenge" and flag not in seen:
                seen.add(flag)
            elif flag in ("--prefer", "--only") and "selection" not in seen and next(flags, None) in providers:
                seen.add("selection")
            else:
                raise ValueError("Invalid launch options")
    elif action in ("start", "recover"):
        if (len(options) != (2 if action == "start" else 4) or options[0] != "--approval"
                or not re.fullmatch("[0-9a-f]{64}", options[1])
                or action == "recover" and (options[2] != "--run" or not re.fullmatch("[0-9a-f]{32}", options[3]))):
            raise ValueError("Expected approved digest and, for recovery, the run ID")
    elif action not in ("verify", "status") or options:
        raise ValueError("Invalid build action or options")
    return [sys.executable, "-B", "scripts/build_client.py", *tokens]


def trusted_controller():
    """Use only the committed controller at the selected checkout root."""
    relative = "scripts/build_client.py"
    path = Path(relative)
    if not path.is_file() or path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction():
        raise ValueError("Missing or linked controller")
    for args in (["rev-parse", "--show-toplevel"], ["show", "HEAD:" + relative]):
        data = subprocess.check_output(["git", *args], timeout=10, stderr=subprocess.PIPE)
        if args[0] == "rev-parse" and Path(data.decode().strip()).resolve() != Path.cwd():
            raise ValueError("Expected project root")
        if args[0] == "show" and path.read_bytes().replace(b"\r\n", b"\n") != data.replace(b"\r\n", b"\n"):
            raise ValueError("Controller changed")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate response field")
    return result


def request(tokens):
    proc = subprocess.run(command(tokens), capture_output=True, timeout=120, check=True)
    answer = json.loads(proc.stdout, object_pairs_hook=unique)
    if type(answer["version"]) is not int or answer["version"] != 1:
        raise ValueError("Unsupported controller version")
    return answer


def check_routes(routes, launch):
    """Check concrete v3 choices without reading private registry or quota data."""
    patterns = {"claude": r"claude-[a-z]+-\d+-\d+(?:-\d+)?",
                "codex": r"gpt-\d+\.\d+(?:-[a-z0-9.-]+)?"}
    mode, provider = launch["mode"], launch["provider"]
    if (mode not in ("auto", "prefer", "only")
            or (provider is not None if mode == "auto" else provider not in patterns)):
        raise ValueError("Invalid provider selection")
    for role, choices in routes.items():
        if not isinstance(choices, list):
            raise ValueError("Expected ordered routes")
        for route in choices:
            p, model = route["provider"], route["model"]
            ranks, inputs = route["ranks"], route["inputs"]
            if (route.keys() != {"provider", "model", "effort", "inputs", "ranks"}
                    or p not in patterns or mode == "only" and p != provider
                    or not re.fullmatch(patterns[p], model) or "latest" in model
                    or route["effort"] not in ("low", "medium", "high")
                    or not isinstance(ranks, dict) or role not in ranks or ranks.keys() - routes.keys()
                    or any(type(n) is not int or n < 1 for n in ranks.values())
                    or not isinstance(inputs, list) or "issue" not in inputs
                    or not all(isinstance(s, str) and s for s in inputs) or len(inputs) != len(set(inputs))):
                raise ValueError("Invalid concrete role route")


def proposal(answer, milestone):
    pin = answer["plan"]
    digest = hashlib.sha256(json.dumps(pin, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    if (answer.keys() != {"version", "approval", "plan", "preferences"}
            or answer["preferences"].keys() != {"defaults", "repository", "argv"}
            or answer["approval"] != digest or pin["launch"]["milestone"] != int(milestone)
            or pin.keys() != {"version", "policy", "repo", "base", "launch", "tasks", "checks", "rounds", "extra_cents"}
            or any(type(pin[k]) is not int for k in ("version", "policy", "extra_cents"))
            or (pin["version"], pin["policy"], pin["extra_cents"]) != (3, 1, 0)
            or not pin["tasks"] or "ship-kit-issue-link" not in pin["checks"] or len(set(pin["checks"])) < 2):
        raise ValueError("Incompatible proposal")
    for task in pin["tasks"]:
        if (task.keys() != {"issue", "task", "risk", "routes", "writes", "challenge"}
                or task["risk"] not in ("standard", "high", "critical")
                or not isinstance(task["writes"], list)
                or task["routes"].keys() != {"planning", "implementation", "review", "advice"}
                or not task["routes"]["implementation"] or not task["routes"]["review"]
                or (task["risk"] != "standard" and not re.fullmatch("[a-f0-9]{64}", task["challenge"] or ""))):
            raise ValueError("Missing review, scope or challenge evidence")
        check_routes(task["routes"], pin["launch"])
    return answer


def verified_status(name, number, *, recovering=False):
    from build_status import routed_report
    return routed_report(Path.cwd(), int(number), lambda: request([name, "status", number]), recovering=recovering)


def run(tokens):
    command(tokens)
    trusted_controller()
    name, action, number, *options = tokens
    if action in ("plan", "preview", "verify"):
        return proposal(request(tokens), number)
    if action == "status":
        return verified_status(name, number)
    current = proposal(request([name, "verify", number]), number)
    if current["approval"] != options[1]:
        raise ValueError("Stale approval")
    if action == "recover":
        status = verified_status(name, number, recovering=True)
        if (status["run"] != options[3] or status["approval"] != options[1]
                or status["repo"] != current["plan"]["repo"] or status["phase"] in ("hold", "completed")):
            raise ValueError("Recovery target changed")
    reply = request(tokens)
    if (reply.keys() != {"version", "repo", "approval", "phase", "run"}
            or reply["repo"] != current["plan"]["repo"] or reply["approval"] != options[1]
            or reply["phase"] != "starting" or not re.fullmatch("[a-f0-9]{32}", reply["run"])
            or action == "recover" and reply["run"] != options[3]):
        raise ValueError("Unconfirmed launch")
    return reply


if __name__ == "__main__":
    try:
        print(json.dumps(run(sys.argv[1:]), sort_keys=True, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError, subprocess.SubprocessError):
        sys.exit("Unconfirmed build request. Inspect status and the approved run before retrying. "
                 "Check the trusted checkout and update incompatible ship-kit and skill-kit installations.")
