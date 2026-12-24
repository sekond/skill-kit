"""Exercise the plugin router against a disposable rendered kit, offline."""
import subprocess
import sys
from pathlib import Path

import pytest

ROUTER = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/dev/route.py"


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / ".ship-kit.yml").write_text("build:\n  required_checks: [test]\n")
    workflows = tmp_path / ".github/workflows"
    workflows.mkdir(parents=True)
    (workflows / "issue-link.yml").write_text("jobs:\n  check:\n    name: ship-kit-issue-link\n")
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


def route(repo, risk, request, area="footer.css", issues=1, ready=False):
    return subprocess.run([sys.executable, "-B", str(ROUTER), "--risk", risk, "--change", request,
                           "--area", area, "--issues", str(issues), *(["--check-render"] if ready else [])],
                          cwd=repo, text=True, capture_output=True)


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


@pytest.mark.parametrize("config", ["{}", "build: {}", "build: {required_checks: []}",
                                    "build: {required_checks: [ship-kit-issue-link]}",
                                    "build: {required_checks: [' ']}", "build: {required_checks: test}"])
def test_missing_project_checks_require_preparation_before_filing(repo, config):
    (repo / ".ship-kit.yml").write_text(config)
    outcome = route(repo, "low", "Fix footer typo")
    assert outcome.returncode == 0 and outcome.stdout.strip() == "/build"
    assert "2b" in outcome.stderr
    after_render = route(repo, "low", "Fix footer typo", ready=True)
    assert after_render.returncode != 0 and not after_render.stdout


def test_new_app_and_preparation_accept_distinct_metadata_job(repo):
    result = route(repo, "unknown", "Initial project", ready=True)
    assert result.returncode == 0 and result.stdout.strip() == "Render ready"


def test_unattended_launch_alone_requires_isolation(repo):
    def check():
        return subprocess.run([sys.executable, "-B", str(ROUTER), "--check-launch"],
                              cwd=repo, text=True, capture_output=True)

    assert check().returncode != 0
    gate = repo / "scripts/build_isolation.py"
    gate.write_text("raise SystemExit(4)")
    assert route(repo, "unknown", "Plan").stdout.strip() == "/build"
    assert route(repo, "low", "Fix footer typo").stdout.strip() == "/issue"
    assert route(repo, "unknown", "Prepare", ready=True).returncode == 0
    assert check().returncode != 0
    policy = "OWNER_SERVICE_VERSION = 1\n"
    gate.write_text(policy + "import sys\nassert sys.argv[1:] == ['check']\n")
    # A new helper alongside a stale operator skill or unchecked loop is incomplete.
    assert check().returncode != 0
    serial = repo / "scripts/build_serial.py"
    serial.write_text("isolation.require_service()\nsys.exit(run(sys.argv[1]))")
    assert check().returncode != 0
    build = repo / ".claude/skills/build/SKILL.md"
    prepare = "python3 scripts/build_isolation.py prepare '<exact milestone title>' &&\n"
    updated = (build.read_text() + "\n" + prepare
               + "python3 scripts/build_isolation.py check && systemctl start claude-build-serial@<repo>")
    build.write_text(updated + "\nsystemd-run --user")
    assert check().returncode != 0
    build.write_text(updated)
    serial.write_text("sys.exit(run(sys.argv[1]))")
    assert check().returncode != 0
    serial.write_text("isolation.require_service()\nsys.exit(run(sys.argv[1]))")
    # An older account-based check must never authorize this service.
    gate.write_text("import sys\nassert sys.argv[1:] == ['check']\n")
    assert check().returncode != 0
    gate.write_text(policy + "raise SystemExit(4)")
    assert check().returncode != 0
    gate.write_text(policy + "import sys\nassert sys.argv[1:] == ['check']\n")
    for bad in (updated.replace(prepare, ""), updated.replace("<repo>", "AnotherRepo"), updated + " || true",
                updated + "\nsystemctl --user start claude-build-serial@<repo>",
                updated + "\nsudo systemctl start claude-build-serial@<repo>",
                updated + "\npython3 scripts/build_serial.py", updated + "\npython3 -B scripts/build_serial.py"):
        build.write_text(bad)
        assert check().returncode != 0, bad
    build.write_text(updated)
    assert check().returncode == 0
    subprocess.run(["git", "switch", "-q", "-c", "draft"], cwd=repo, check=True)
    assert check().returncode != 0
    subprocess.run(["git", "switch", "-q", "-c", "main"], cwd=repo, check=True)
    (repo / ".ship-kit.yml").write_text("build: {}")
    assert check().returncode != 0


def test_cannot_start_issue_or_build_on_pending_preparation_branch(repo):
    (repo / ".ship-kit.yml").write_text("integration_branch: develop\nbuild:\n  required_checks: [test]\n")
    for branch in ("chore/build-ready", "main"):
        subprocess.run(["git", "switch", "-q", "-c", branch], cwd=repo, check=True)
        for risk in ("low", "unknown"):
            result = route(repo, risk, "Fix footer typo")
            assert result.returncode != 0 and not result.stdout
            assert "integration branch" in result.stderr
    subprocess.run(["git", "switch", "-q", "-c", "develop"], cwd=repo, check=True)
    assert route(repo, "low", "Fix footer typo").stdout.strip() == "/issue"


@pytest.mark.parametrize("jobs", ["  check: {}", "  ship-kit-issue-link: {name: check}",
                                  "  check: {name: ship-kit-issue-link}\n  ship-kit-issue-link: {}"])
def test_wrong_or_ambiguous_metadata_job_blocks_legacy_render(repo, jobs):
    (repo / ".github/workflows/issue-link.yml").write_text("jobs:\n" + jobs + "\n")
    for ready in (False, True):
        result = route(repo, "low", "Fix footer typo", ready=ready)
        assert result.returncode != 0 and not result.stdout
        assert "ship-kit-issue-link" in result.stderr


@pytest.mark.parametrize("skill", ["dev", "new-app"])
def test_defer_council_outages_to_build(skill):
    guide = (ROUTER.parents[1] / skill / "SKILL.md").read_text(encoding="utf-8")
    assert "unavailable" in guide and "without council review" in guide
    assert "REVISE" in guide and "pending" in guide


def test_dev_uses_the_portable_risk_instructions():
    guide = (ROUTER.parent / "SKILL.md").read_text(encoding="utf-8")
    assert "${CLAUDE_SKILL_DIR}/../build-client/SKILL.md" in guide
    assert "Independent challenge" in guide and "routed" in guide


@pytest.mark.parametrize("scenario,expected", [
    ("copy fix", "independent final code review"), ("multi-service change", "requirements and architecture"),
    ("access-control migration", "independent proposals"), ("council timeout", "record the outage"),
    ("pending assessment", "wait"), ("rejection", "resolve the objection"),
    ("scope change", "request new approval"), ("no independent reviewer", "hold"),
])
def test_client_review_and_escalation_decisions(scenario, expected):
    import kit
    outcomes = []
    for guide in kit.render_portable("build-client"):
        policy = guide.split("## Independent challenge", 1)[1]
        row, = [line for line in policy.splitlines() if line.startswith("| ") and scenario in line]
        assert expected in row
        assert "advisor, then an available council, then the owner" in policy
        assert "explicit **go**" in guide
        outcomes.append(row)
    assert outcomes[0] == outcomes[1]
