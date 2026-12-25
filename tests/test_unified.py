from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills"


def test_starter_requires_checked_prd_and_qualification_before_go():
    body = (SKILLS / "new-app/SKILL.md").read_text(encoding="utf-8")
    starter = body.split("Write `.ship-kit.yml`.")[0]
    assert "sekond-flow init" in starter
    assert "sekond-flow admit" in starter
    assert starter.index("ship-kit-issue-link") < starter.index("sekond-flow admit")
    assert "controller.md" in starter and "stop" in starter


def test_qualified_projects_check_the_controller_before_template_sync():
    body = (SKILLS / "dev/SKILL.md").read_text(encoding="utf-8")
    early = body.split("Otherwise require ship-kit exit 0")[0]
    assert ".sekond-build/unified" in early
    assert "sekond-flow check" in early
    assert "risk screen" in early
    assert "standalone /issue" in early
    risk = body.split("## 1. Screen risk")[1].split("For a new adoption")[0]
    assert "controller.md" in risk and "skip route.py" in risk


def test_controller_routing_precedes_legacy_instructions():
    for skill, old in [("dev", "Load the repo's skill as text"),
                       ("new-app", "The orchestrator skill now exists"),
                       ("build-status", "systemctl list-units")]:
        body = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
        route = body.split(old)[0]
        assert ".sekond-build/unified" in route
        assert "controller.md" in route
        assert "stop" in route.lower()
    rules = (SKILLS / "dev/controller.md").read_text(encoding="utf-8")
    for word in ["sekond-flow preview", "sekond-flow go", "explicit approval",
                 "sekond-build --report", "never fall back", "council", "deployment"]:
        assert word in rules
