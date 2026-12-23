"""Apply the risk decision first, then let the installed issue screen veto shortcuts."""
import argparse
from pathlib import Path
import subprocess
import sys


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
    parser.add_argument("--change", required=True)
    parser.add_argument("--area", required=True)
    parser.add_argument("--risk", default="unknown")
    parser.add_argument("--issues", type=int, default=0)
    try:
        print(route(parser.parse_args()))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Stop. Update ship-kit and check the render. {exc}")
