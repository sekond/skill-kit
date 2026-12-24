"""Both installed wrappers forward a constrained argv to one controller."""
from pathlib import Path
import json
import subprocess
import hashlib
import concurrent.futures
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "portable/build-client"))
import client  # noqa: E402


@pytest.mark.parametrize("name", ["claude", "codex"])
@pytest.mark.parametrize("args", [
    ["plan", "7"], ["preview", "7", "--prefer", "codex", "--challenge"],
    ["plan", "7", "--only", "claude"], ["verify", "7"], ["status", "7"],
    ["start", "7", "--approval", "a" * 64],
    ["recover", "7", "--approval", "a" * 64, "--run", "b" * 32],
])
def test_forward_tokens_unchanged(name, args):
    assert client.command([name, *args]) == [sys.executable, "-B", "scripts/build_client.py", name, *args]


@pytest.mark.parametrize("args", [
    [], ["plan", "7; touch /tmp/escaped"], ["plan", "7", "--only", "codex", "--prefer", "claude"],
    ["preview", "7", "--spend", "5"], ["plan", "7", "--challenge", "--challenge"],
    ["plan", "0"], ["start", "7"], ["start", "7", "--approval", "bad"],
    ["recover", "7", "--approval", "a" * 64], ["status", "7", "--challenge"],
])
def test_no_unsafe_dispatch(args):
    with pytest.raises(ValueError):
        client.command(["codex", *args])


def plan(risk="standard", challenge=False, provider=None):
    launch = dict(version=1, milestone=7, mode="prefer" if provider else "auto",
                  provider=provider, challenge=challenge)
    route = dict(provider="codex", model="gpt-5.2", effort="high", inputs=["issue"], ranks={})
    roles = {role: [dict(route, ranks={role: 1})] for role in ("planning", "implementation", "review", "advice")}
    task = dict(issue=9, task="c" * 64, risk=risk, routes=roles, writes=[],
                challenge=None if risk == "standard" else "e"*64)
    pin = dict(version=3, policy=1, repo="sekond/App", base="a" * 40, launch=launch, tasks=[task],
               checks=["ship-kit-issue-link", "test"], rounds=2, extra_cents=0)
    approval = hashlib.sha256(json.dumps(pin, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return dict(version=1, approval=approval, plan=pin,
                preferences=dict(defaults={}, repository={}, argv=["--challenge"] if challenge else []))


FAKE = """
import sys, json
from pathlib import Path
client, action, number, *args = sys.argv[1:]
assert client in ('claude', 'codex') and number == '7'
response = json.loads(Path("reply").read_text())
if action == 'start':
    Path('started').touch(exist_ok=False)
    response = dict(version=1, repo='sekond/App', approval=args[1], run='a'*32, phase='starting')
print(json.dumps(response))
"""


@pytest.fixture
def repo(tmp_path, monkeypatch):
    project = tmp_path / "App"
    (project / "scripts").mkdir(parents=True)
    (project / "scripts/build_client.py").write_text(FAKE)
    monkeypatch.chdir(project)
    subprocess.run(["git", "init", "-q"], check=True)
    subprocess.run(["git", "add", "scripts"], check=True)
    subprocess.run(["git", "-c", "user.email=t@example.org", "-c", "user.name=Test",
                    "commit", "-qm", "controller"], check=True)
    (project / "reply").write_text(json.dumps(plan()))
    return project


def call(name, *args):
    return subprocess.run([sys.executable, "-B", client.__file__, name, *args],
                          capture_output=True, text=True, timeout=30)


def test_both_clients_receive_one_unchanged_proposal(repo):
    replies = [call(name, "preview", "7") for name in ("claude", "codex")]
    assert all(r.returncode == 0 for r in replies)
    assert replies[0].stdout == replies[1].stdout
    assert json.loads(replies[0].stdout)["plan"] == plan()["plan"]
    assert not (repo / "started").exists()


def reseal(repo, reply):
    data = json.dumps(reply["plan"], sort_keys=True, separators=(",", ":")).encode()
    reply["approval"] = hashlib.sha256(data).hexdigest()
    (repo / "reply").write_text(json.dumps(reply))


@pytest.mark.parametrize("name", ["claude", "codex"])
@pytest.mark.parametrize("change", [
    {"model": "latest"}, {"model": "gpt-6.3-latest"}, {"model": "claude-opus-5-6"},
    {"effort": "auto"}, {"inputs": "issue"}, {"inputs": ["issue", "issue"]},
    {"ranks": {"planning": 1}}, {"ranks": {"review": True}}, {"qualified": True},
])
def test_invalid_concrete_route_cannot_start(repo, name, change):
    reply = plan()
    reply["plan"]["tasks"][0]["routes"]["review"][0].update(change)
    reseal(repo, reply)
    assert call(name, "start", "7", "--approval", reply["approval"]).returncode
    assert not (repo / "started").exists()


def test_cross_provider_alternatives_and_exclusivity(repo):
    reply = plan()
    routes = reply["plan"]["tasks"][0]["routes"]
    routes["planning"] = routes["advice"] = []
    routes["implementation"][0]["model"] = "gpt-6.3-astra"
    routes["review"].insert(0, dict(routes["review"][0], provider="claude", model="claude-opus-5-6"))
    reseal(repo, reply)
    for name in ("claude", "codex"):
        assert json.loads(call(name, "preview", "7").stdout) == reply
    reply["plan"]["launch"].update(mode="only", provider="codex")
    reseal(repo, reply)
    assert call("codex", "verify", "7").returncode


def test_conflicting_clients_cannot_duplicate_start(repo):
    def start(name):
        return call(name, "start", "7", "--approval", plan()["approval"])
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        results = list(pool.map(start, ("claude", "codex")))
    assert sorted(result.returncode for result in results) == [0, 1]
    assert json.loads(next(r.stdout for r in results if not r.returncode))["phase"] == "starting"
    assert (repo / "started").exists()


@pytest.mark.parametrize("problem", ["stale", "changed", "spend", "untrusted", "missing", "extra", "version"])
def test_invalid_approval_never_reaches_start(repo, problem):
    answer = plan()
    if problem == "changed":
        answer["plan"]["rounds"] = 10
    if problem == "spend":
        answer["plan"]["extra_cents"] = 2
    if problem == "untrusted":
        (repo / "scripts/build_client.py").write_text("raise Exception('SECRET')")
    if problem == "missing":
        (repo / "scripts/build_client.py").unlink()
    if problem == "extra":
        answer["secret"] = "SECRET"
    if problem == "version":
        answer["version"] = 2
    (repo / "reply").write_text(json.dumps(answer))
    result = call("codex", "start", "7", "--approval", "e" * 64 if problem == "stale" else answer["approval"])
    assert result.returncode == 1 and not result.stdout
    assert "SECRET" not in result.stderr and "ship-kit" in result.stderr
    assert not (repo / "started").exists()


@pytest.mark.parametrize("risk", ["standard", "high", "critical"])
def test_review_and_scope_evidence_reaches_both_clients(risk, monkeypatch):
    answer = plan(risk, challenge=risk != "standard", provider="claude")
    answer["preferences"]["defaults"] = {"prefer": "codex"}
    answer["preferences"]["repository"] = {"prefer": "claude"}
    monkeypatch.setattr(client, "trusted_controller", lambda: None)
    def request(tokens):
        assert tokens[3:] == answer["preferences"]["argv"]
        return answer
    monkeypatch.setattr(client, "request", request)
    def both():
        return [client.run([name, "preview", "7", *answer["preferences"]["argv"]]) for name in ("claude", "codex")]
    assert both() == [answer, answer]
    task = answer["plan"]["tasks"][0]
    if risk == "standard":
        task["routes"]["review"] = []
    else:
        task["challenge"] = None
    answer["approval"] = hashlib.sha256(json.dumps(answer["plan"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    with pytest.raises(ValueError):
        both()
