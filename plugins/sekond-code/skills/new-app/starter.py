"""Validate the narrow /new-app starter contract before the first push."""
from pathlib import Path
import sys

import yaml


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def check():
    config = read(".ship-kit.yml")
    build = config["build"]
    require(config.get("publication_only") is True
            and config.get("integration_branch") == "main"
            and build.get("allow_main_deploy") is False
            and not any(config.get(k) for k in ("deploy_workflow", "firebase_project", "smoke_command",
                                                "live_version_url", "deploy_paths", "staging_branch")),
            "Start with publication only and a non-production integration branch")
    require(Path("VERSION").read_text().strip() == "0.0.0", "Initial VERSION must be 0.0.0")
    workflows = Path(".github/workflows")
    require({p.name for p in workflows.iterdir()} <= {"test.yml", "release.yml", "issue-link.yml"},
            "Unexpected workflow in fresh scaffold")
    ci = read(workflows / "test.yml")
    job = ci["jobs"]["test"]
    command = build["verify_main"]
    # PyYAML 1.1 treats an unquoted on as True.
    require(ci.get("on", ci.get(True)) == {"pull_request": None}
            and list(ci["jobs"]) == ["test"] and job.get("name", "test") == "test"
            and build["required_checks"] == ["test"]
            and not {"if", "continue-on-error", "strategy", "environment"}.intersection(job)
            and command.strip() and config["verify_command"] == command
            and job["steps"][-1] == {"run": command}
            and any(step.get("uses", "").startswith("actions/checkout@") for step in job["steps"]),
            "Require an unconditional test job on all PRs running the local verification command")

    # Stop on old kits before even the first push can tag v0.0.0.
    jobs = read(workflows / "release.yml")["jobs"]
    tag, publish = jobs["tag"], jobs["publish"]
    script = next((s["run"] for s in tag["steps"] if s.get("id") == "t"), "")
    require('if [ "$VERSION" = 0.0.0 ]; then echo "placeholder=true" >> "$GITHUB_OUTPUT" exit 0 fi'
            in " ".join(script.split())
            and tag["outputs"].get("placeholder") == "${{ steps.t.outputs.placeholder }}"
            and publish.get("needs") == "tag" and publish.get("if") == "needs.tag.outputs.placeholder != 'true'",
            "Upgrade ship-kit and render again. Missing 0.0.0 tag or publication guard")


if __name__ == "__main__":
    try:
        check()
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OSError, yaml.YAMLError) as exc:
        sys.exit(f"Stop before pushing. {exc}")
    print("Starter checks passed. Confirm external hosting is disabled before pushing.")
