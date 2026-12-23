"""Apply the risk decision first, then let the installed issue screen veto shortcuts."""
import argparse
import re
from pathlib import Path
import subprocess
import sys

import yaml

METADATA = "ship-kit-issue-link"


def route(args):
    gate = Path("scripts/standalone_review.py")
    scope = Path("scripts/build_scope.py").read_text(encoding="utf-8")
    issue = Path(".claude/skills/issue/SKILL.md").read_text(encoding="utf-8")
    build = Path(".claude/skills/build/SKILL.md").read_text(encoding="utf-8")
    required = [gate, *(Path("scripts") / name for name in ("build_review.py", "build_risk.py", "build_preflight.py"))]
    if (not all(path.is_file() and path.stat().st_size for path in required)
            or "RISK_GATE_VERSION = 1" not in scope.splitlines()
            or "standalone_review.py screen" not in issue or "standalone_review.py merge" not in issue
            or "build_preflight.py" not in build):
        raise ValueError("Missing review or risk gate")
    workflow = yaml.safe_load(Path(".github/workflows/issue-link.yml").read_text(encoding="utf-8"))
    names = [job.get("name", key) for key, job in workflow["jobs"].items()]
    if names.count(METADATA) != 1:
        raise ValueError(f"Expected a single {METADATA} job")
    config = yaml.safe_load(Path(".ship-kit.yml").read_text(encoding="utf-8"))
    if not args.check_render:
        current = subprocess.check_output(["git", "branch", "--show-current"], text=True, timeout=15).strip()
        if not current or current != (config.get("integration_branch") or "main"):
            raise ValueError("Restart step 0 on the updated integration branch")
    checks = (config.get("build") or {}).get("required_checks")
    if (not isinstance(checks, list) or not all(isinstance(c, str) and c.strip() == c and c for c in checks)
            or not any(c != METADATA for c in checks)):
        reason = "Prepare build.required_checks with project CI in step 2b before filing"
        if args.check_render or args.check_launch:
            raise ValueError(reason)
        print(reason, file=sys.stderr)
        return "/build"
    if args.check_render:
        return "Render ready"
    if args.check_launch:
        isolation = Path("scripts/build_isolation.py")
        if not isolation.is_file() or not isolation.stat().st_size:
            raise ValueError("Missing isolation check. Unattended launch refused")
        serial = Path("scripts/build_serial.py").read_text(encoding="utf-8")
        prepare = "python3 scripts/build_isolation.py prepare '<exact milestone title>' &&"
        command = "python3 scripts/build_isolation.py check && systemctl start claude-build-serial@<repo>"
        starts = [line for line in build.splitlines() if re.search(r"\bsystemctl\s+(?:--\S+\s+)*(?:re)?start\b", line)]
        if ("OWNER_SERVICE_VERSION = 1" not in isolation.read_text(encoding="utf-8").splitlines()
                or starts != [command] or prepare + "\n" + command not in build
                or "systemd-run" in build or re.search(r"\bpython3?\s+(?:-\S+\s+)*scripts/build_serial\.py\b", build)
                or "isolation.require_service()" not in serial.partition("sys.exit(run(")[0]
                or "sys.exit(run(" not in serial):
            raise ValueError("Incompatible launcher or runtime. Update the whole kit before launch")
        subprocess.run([sys.executable, "-B", str(isolation), "check"], check=True, timeout=60)
        return "Isolation checked"
    if args.risk != "low" or not args.change.strip() or not args.area.strip():
        return "/build"
    if args.issues not in (1, 2):
        return "/build"
    result = subprocess.check_output(
        [sys.executable, "-B", str(gate), "route", "--change", args.change, "--area", args.area,
         "--assessment", "low", "--issues", str(args.issues)],
        text=True, encoding="utf-8", timeout=30).strip()
    if result not in ("/issue", "/build"):
        raise ValueError("Unknown screen result")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-render", action="store_true", help="Validate preparation without routing work")
    mode.add_argument("--check-launch", action="store_true", help="Require the owner-run system service before unattended launch")
    parser.add_argument("--change", default="")
    parser.add_argument("--area", default="")
    parser.add_argument("--risk", default="unknown")
    parser.add_argument("--issues", type=int, default=0)
    try:
        print(route(parser.parse_args()))
    except (OSError, ValueError, AttributeError, KeyError, TypeError, yaml.YAMLError, subprocess.SubprocessError) as exc:
        sys.exit(f"Stop. Update ship-kit and check the render. {exc}")
