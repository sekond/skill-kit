"""Run the starter checks on the actual skill's YAML and a stub ship-kit render."""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

SKILL = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/new-app"
sys.path.insert(0, str(SKILL))
import starter  # noqa: E402


def test_dev_resolves_starter_from_its_own_directory():
    dev = (SKILL.parent / "dev/SKILL.md").read_text(encoding="utf-8")
    assert 'cat "${CLAUDE_SKILL_DIR}/../new-app/SKILL.md"' in dev
    assert 'python3 "${CLAUDE_SKILL_DIR}/../new-app/starter.py"' in dev


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    examples = re.findall(r"```yaml\n(.*?)\n```", (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.S)
    config, ci = [yaml.safe_load(text) for text in examples]
    release = {"jobs": {
        "tag": {"outputs": {"placeholder": "${{ steps.t.outputs.placeholder }}"}, "steps": [
            {"id": "t", "run": 'if [ "$VERSION" = 0.0.0 ]; then\n  echo "placeholder=true" >> "$GITHUB_OUTPUT"\n  exit 0\nfi'}]},
        "publish": {"needs": "tag", "if": "needs.tag.outputs.placeholder != 'true'"},
    }}
    Path("VERSION").write_text("0.0.0\n")
    Path(".github/workflows").mkdir(parents=True)
    return {".ship-kit.yml": config, ".github/workflows/test.yml": ci, ".github/workflows/release.yml": release}


def verify(app):
    for path, obj in app.items():
        Path(path).write_text(yaml.safe_dump(obj), encoding="utf-8")
    starter.check()


def test_starter_ready_before_first_gate(app):
    verify(app)
    config = app[".ship-kit.yml"]
    assert config["integration_branch"] == "main"
    assert config["publication_only"] is True
    assert config["build"]["allow_main_deploy"] is False
    assert config["build"]["required_checks"] == ["test"]
    # Execute the example job as the first PR would, including its failure path.
    bootstrap = re.search(r"```python\n(.*?)\n```", (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.S)
    Path("tests").mkdir()
    Path("tests/test_bootstrap.py").write_text(bootstrap[1])
    command = app[".github/workflows/test.yml"]["jobs"]["test"]["steps"][-1]["run"]
    args = [sys.executable, *command.split()[1:]]
    subprocess.run(args, check=True)
    Path("VERSION").write_text("invalid")
    assert subprocess.run(args).returncode != 0


@pytest.mark.parametrize("change", ["production", "firebase_project", "deploy_workflow", "live_version_url",
                                    "smoke_command", "deploy_paths", "ambiguous", "unmatched", "push", "skip", "command",
                                    "old kit", "publish", "version"])
def test_starter_refuses_unsafe_or_incomplete_scaffold(app, change):
    config, ci, release = app.values()
    if change == "production":
        config["build"]["allow_main_deploy"] = True
    elif change == "ambiguous":
        del config["publication_only"]
    elif change == "unmatched":
        config["build"]["required_checks"] = ["other"]
    elif change == "push":
        ci["on"] = {"push": None}
    elif change == "skip":
        ci["jobs"]["test"]["if"] = "false"
    elif change == "command":
        ci["jobs"]["test"]["steps"][-1]["run"] = "true"
    elif change == "old kit":
        release["jobs"]["tag"]["steps"][0]["run"] = "git tag"
    elif change == "publish":
        del release["jobs"]["publish"]["if"]
    elif change == "version":
        Path("VERSION").write_text("0.1.0")
    else:
        config[change] = "production"
    with pytest.raises(ValueError):
        verify(app)


def test_web_starter_requires_owner_admission():
    skills = Path(__file__).resolve().parents[1] / 'plugins/sekond-code/skills'
    create = (skills / 'new-app/SKILL.md').read_text()
    assert create.index('installed guide explicitly') < create.index('sekond-flow init-web')
    assert create.index('init-web') < create.index('admit-web --prd N')
    assert 'local prototype is never a completed build' in create
    guide = (skills / 'dev/controller.md').read_text()
    for expected in ['## Files', '## Acceptance criteria', 'other-provider approval',
                     'actual model', 'rollback rehearsal', 'Never start the retired loop']:
        assert expected in guide
