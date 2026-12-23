"""Exercise the plugin router against a disposable rendered kit, offline."""
import subprocess
import sys
from pathlib import Path

import pytest

ROUTER = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/dev/route.py"


@pytest.fixture
def repo(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "build_scope.py").write_text("RISK_GATE_VERSION = 1\n")
    for name in ("build_preflight.py", "build_risk.py", "build_review.py"):
        (scripts / name).write_text("# renderer fixture")
    (scripts / "standalone_review.py").write_text("""
import sys
args = sys.argv[1:]
assert args[0] == "route" and args[args.index("--assessment")+1] == "low"
change = args[args.index("--change")+1]
area = args[args.index("--area")+1]
print("/issue" if change == "Fix footer typo" and area == "footer.css" else "/build")
""")
    for skill in ["issue", "build"]:
        directory = tmp_path / ".claude/skills" / skill
        directory.mkdir(parents=True)
        command = ("standalone_review.py screen N\npython3 -B scripts/standalone_review.py merge N"
                   if skill == "issue" else "build_preflight.py")
        (directory / "SKILL.md").write_text("python3 -B scripts/" + command)
    return tmp_path


def route(repo, risk, request, area="footer.css", issues=1):
    return subprocess.run([sys.executable, "-B", str(ROUTER), "--risk", risk, "--change", request,
                           "--area", area, "--issues", str(issues)], cwd=repo, text=True, capture_output=True)


@pytest.mark.parametrize("risk,request_text", [
    ("auth", "Fix login"), ("security", "Tighten permissions"), ("money", "Fix payment rounding"),
    ("stored-data", "Rename customer column"), ("new-source", "Import a supplier feed"),
    ("unknown", "Make things better"),
])
def test_one_issue_risk_precedes_size(repo, risk, request_text):
    outcome = route(repo, risk, request_text)
    assert outcome.stdout.strip() == "/build"
    assert outcome.returncode == 0


@pytest.mark.parametrize("issues,expected", [(1, "/issue"), (2, "/issue"), (3, "/build"), (0, "/build")])
def test_only_clearly_small_work_can_take_the_shortcut(repo, issues, expected):
    outcome = route(repo, "low", "Fix footer typo", issues=issues)
    assert outcome.stdout.strip() == expected


@pytest.mark.parametrize("change,area", [("Fix footer typo", "auth.py"), ("Add payment button", "footer.css")])
def test_installed_screen_can_escalate_despite_low_assessment(repo, change, area):
    assert route(repo, "low", change, area).stdout.strip() == "/build"


@pytest.mark.parametrize("path", ["scripts/build_scope.py", "scripts/standalone_review.py",
                                  ".claude/skills/issue/SKILL.md", ".claude/skills/build/SKILL.md"])
def test_old_or_broken_kit_cannot_route(repo, path):
    (repo / path).write_text("print('legacy')\n" if path.endswith(".py") else "Use the old kit")
    outcome = route(repo, "low", "Fix footer typo")
    assert outcome.returncode != 0 and not outcome.stdout
    assert "Update ship-kit" in outcome.stderr


@pytest.mark.parametrize("file", ["build_risk.py", "build_preflight.py", "build_review.py"])
def test_missing_gate_blocks_even_for_sensitive_work(repo, file):
    (repo / "scripts" / file).unlink()
    outcome = route(repo, "auth", "Fix login")
    assert outcome.returncode != 0 and not outcome.stdout
    assert "Update ship-kit" in outcome.stderr
