import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402


@pytest.mark.parametrize("selection", ["sekond-code~g2", "other", None, "foreign", "unverified"])
def test_status_follows_active_sync_generation(tmp_path, monkeypatch, selection):
    root = tmp_path / "synced/account"
    for folder in ("sekond-code~g2", "sekond-code~g6"):
        manifest = root / folder / ".claude-plugin/plugin.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{"name":"sekond-code"}')
        (root / (folder + ".meta.json")).write_text('{"marketplace_name":"skill-kit"}')
    active = selection
    if selection in ("foreign", "unverified"):
        active = "sekond-code~g2"
        (root / (active + ".meta.json")).write_text('{"marketplace_name":"other"}' if selection == "foreign" else "{}")
    monkeypatch.setattr(kit, "active_synced", lambda name: root / active if active else None)
    found, unknown = kit.account_plugins(tmp_path)
    if selection == "sekond-code~g2":
        assert found["sekond-code"] == root / selection
    else:
        assert "sekond-code" in unknown and "sekond-code" not in found


def write_skill(root: Path, name: str, fm: str, body: str = "Do the thing.\n") -> Path:
    d = root / name
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(f"---\n{fm}---\n\n{body}", encoding="utf-8")
    return d


def skill(root: Path, name: str, tier: str = "universal") -> kit.Skill:
    return kit.load_skills(root, tier)[0]


def test_frontmatter_split():
    fm, body, err = kit.split_frontmatter("---\nname: a\ndescription: b\n---\n\nBody\n")
    assert err is None and fm == {"name": "a", "description": "b"} and body == "Body\n"


def test_frontmatter_must_be_first_line():
    _, _, err = kit.split_frontmatter("\n---\nname: a\n---\nBody")
    assert err


def test_spec_frontmatter_passes(tmp_path):
    write_skill(tmp_path, "good-skill", "name: good-skill\ndescription: Use when X.\nallowed-tools: Read\n")
    errors, warnings = kit.lint_skill(skill(tmp_path, "good-skill"))
    assert errors == [] and warnings == []


def test_code_only_key_fails_in_universal(tmp_path):
    write_skill(tmp_path, "deploy", "description: Deploy.\ndisable-model-invocation: true\n")
    errors, _ = kit.lint_skill(skill(tmp_path, "deploy"))
    assert any("only Claude Code understands" in e for e in errors)


def test_code_only_key_ok_in_plugin(tmp_path):
    write_skill(tmp_path, "deploy", "description: Deploy.\ndisable-model-invocation: true\ncontext: fork\n")
    errors, _ = kit.lint_skill(skill(tmp_path, "deploy", tier="plugin"))
    assert errors == []


def test_injection_fails_in_universal_only(tmp_path):
    write_skill(tmp_path, "diff", "description: Summarize.\n", body="## Changes\n\n!`git diff HEAD`\n")
    errors, _ = kit.lint_skill(skill(tmp_path, "diff"))
    assert any("injection" in e for e in errors)
    errors, _ = kit.lint_skill(skill(tmp_path, "diff", tier="plugin"))
    assert errors == []


def test_unknown_key_and_name_mismatch(tmp_path):
    write_skill(tmp_path, "alpha", "name: beta\ndescription: x\nfoo: 1\n")
    errors, _ = kit.lint_skill(skill(tmp_path, "alpha"))
    assert any("unknown frontmatter keys: foo" in e for e in errors)
    assert any("differs from folder name" in e for e in errors)


def test_missing_description_and_reserved_name(tmp_path):
    write_skill(tmp_path, "synced", "name: synced\n")
    errors, _ = kit.lint_skill(skill(tmp_path, "synced"))
    assert any("reserved" in e for e in errors) and any("description missing" in e for e in errors)


def test_long_body_warns(tmp_path):
    write_skill(tmp_path, "long", "description: x\n", body="line\n" * 501)
    errors, warnings = kit.lint_skill(skill(tmp_path, "long"))
    assert errors == [] and any("500" in w for w in warnings)


def test_catalog_renders_tiers_and_external(tmp_path, monkeypatch):
    uni = tmp_path / "universal"
    write_skill(uni, "one", "description: First | skill\n")
    (tmp_path / "VERSION").write_text("9.9.9\n")
    (tmp_path / "catalog.yml").write_text(
        "inventory_date: 2026-10-30\nexternal:\n  humanizer:\n    source: plugin\n    tier: account\n"
        "    decision: merge\n    why: overlaps linkedin-humanizer\n", encoding="utf-8")
    monkeypatch.setattr(kit, "KIT", tmp_path)
    monkeypatch.setattr(kit, "UNIVERSAL", uni)
    monkeypatch.setattr(kit, "PLUGIN_SKILLS", tmp_path / "plugins" / "x" / "skills")
    monkeypatch.setattr(kit, "CATALOG_YML", tmp_path / "catalog.yml")
    md = kit.render_catalog()
    assert "Kit version 9.9.9" in md
    assert "| `one` | First \\| skill | 1 | 1 |" in md
    assert "_None yet._" in md
    assert "| `humanizer` | plugin | account | **merge** | overlaps linkedin-humanizer |" in md


def test_catalog_check_detects_stale(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(kit, "KIT", tmp_path)
    monkeypatch.setattr(kit, "UNIVERSAL", tmp_path / "universal")
    monkeypatch.setattr(kit, "PLUGIN_SKILLS", tmp_path / "plugins" / "x" / "skills")
    monkeypatch.setattr(kit, "CATALOG_YML", tmp_path / "catalog.yml")
    monkeypatch.setattr(kit, "CATALOG_MD", tmp_path / "catalog.md")
    (tmp_path / "VERSION").write_text("0.0.1\n")
    assert kit.cmd_catalog(check=True) == 1
    assert kit.cmd_catalog(check=False) == 0
    assert kit.cmd_catalog(check=True) == 0


def test_plugin_manifest_matches_marketplace():
    # No plugin carries a `version`: without one, an account or terminal tracks the repository's commits, so a
    # push is the release. A fixed version would hold every commit back until someone remembers to raise it.
    import json
    market = json.loads((kit.KIT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    root = market.get("metadata", {}).get("pluginRoot", ".")
    assert market["plugins"]
    for entry in market["plugins"]:
        src = (kit.KIT / entry["source"]).resolve()
        manifest = json.loads((src / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert manifest["name"] == entry["name"], root
        assert "version" not in manifest, f"{entry['name']}: a fixed version stops updates between bumps"
    assert [e["name"] for e in market["plugins"]] == list(kit.KIT_PLUGINS)


def test_no_old_build_process_in_skills():
    root = Path(__file__).resolve().parents[1] / "plugins" / "sekond-code" / "skills"
    banned = ("claude-build-setup", "autostart", "ntfy", "build.py", "monitor chat")
    for f in root.glob("*/SKILL.md"):
        text = f.read_text(encoding="utf-8")
        for word in banned:
            assert word not in text, f"{f.parent.name} mentions {word}"


def test_build_monitor_is_kept_for_the_serial_loop():
    # skill-kit#31: ship-kit's docs name the monitor chat as where the serial loop's notices are relayed.
    f = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/build-monitor/SKILL.md"
    text = f.read_text(encoding="utf-8")
    assert "about to be removed" not in text and "recent" in text and "**Needs you:**" in text


# ----------------------------------------------------------------------------- status

import json  # noqa: E402
import shutil  # noqa: E402


def machine(tmp_path: Path, synced: tuple = kit.KIT_PLUGINS, own: dict | None = None, local: tuple = ("impeccable",),
            uploads: tuple = (), others: tuple = ("humanizer",)) -> tuple[Path, Path, Path]:
    """A fake ~/.claude: the kit's plugins as the account synced them (a copy of this tree's), other account
    plugins, what the terminal installed itself, local skills, and individually uploaded account skills."""
    pl, sk, sy = tmp_path / "plugins", tmp_path / "skills", tmp_path / "synced"
    acct = pl / "synced" / "acct_org"
    acct.mkdir(parents=True)
    for i, name in enumerate(synced):      # the real layout: a folder per plugin and a meta file beside it
        shutil.copytree(kit.KIT / "plugins" / name, acct / f"uuid-{i}", ignore=shutil.ignore_patterns("__pycache__"))
        (acct / f"uuid-{i}.meta.json").write_text(json.dumps({"marketplace_name": kit.ACCOUNT_MARKETPLACE}))
    for i, name in enumerate(others):
        m = acct / f"id{i}" / ".claude-plugin"
        m.mkdir(parents=True)
        (m / "plugin.json").write_text(json.dumps({"name": name, "version": "3.1.0"}))
    own = {"mattpocock-skills@mattpocock": "1.0", **(own or {})}
    (pl / "installed_plugins.json").write_text(json.dumps(
        {"plugins": {k: [{"scope": "user", "version": v}] for k, v in own.items()}}))
    for name in local:
        (sk / name).mkdir(parents=True)
        (sk / name / "SKILL.md").write_text("x\n")
    (sy / "acct_org").mkdir(parents=True)
    (sy / "acct_org" / "manifest.json").write_text("{}")
    for name in uploads:
        (sy / "acct_org" / name).mkdir()
    return pl, sk, sy


def status(tmp_path: Path, **kw) -> tuple[str, int]:
    """Status against HEAD (no fetch). The tree must be committed for the comparison to mean anything, so a
    plugin's files are compared with the working tree's own copy: identical unless the test changes them."""
    pl, sk, sy = machine(tmp_path, **kw)
    lines, code = kit.status_lines(False, pl, sk, sy)
    return "\n".join(lines), code


def committed() -> bool:
    return not kit.git_out("status", "--porcelain", "--", "plugins").stdout.strip()


def test_status_all_current_reports_each_part(tmp_path):
    text, code = status(tmp_path)
    assert "not compared with origin (--no-fetch)" in text
    assert "build skills: to-spec, impeccable, humanizer present" in text
    assert "loads twice" not in text and "uploaded skills" not in text
    if committed():                     # with uncommitted plugin edits the tree differs from HEAD by design
        for name in kit.KIT_PLUGINS:
            assert f"plugin {name}: synced from the account and identical to HEAD" in text
        assert code == 0


def test_status_names_a_plugin_the_account_did_not_sync(tmp_path):
    text, code = status(tmp_path, synced=("sekond-code",))
    assert code == 1 and "plugin sekond: not synced from the account to this machine" in text
    assert "Customize, Plugins, marketplace skill-kit, install sekond" in text
    text, code = status(tmp_path / "own", synced=("sekond",), own={"sekond-code@sekond-skills": "0.7.10"})
    assert code == 1 and "plugin sekond-code: not synced from the account" in text
    assert "this terminal's own copy (sekond-code@sekond-skills) stays until the account's has arrived" in text
    assert "claude plugin uninstall" not in text, "the only copy on the machine must not be removed"


def test_status_names_a_synced_copy_that_differs_and_how_to_update(tmp_path):
    pl, sk, sy = machine(tmp_path)
    skill = next((pl / "synced" / "acct_org" / "uuid-0" / "skills").iterdir())
    (skill / "SKILL.md").write_text((skill / "SKILL.md").read_text() + "\nan older line\n")
    (skill / "extra.md").write_text("only on the account\n")
    lines, code = kit.status_lines(False, pl, sk, sy)
    text = "\n".join(lines)
    assert code == 1 and "file(s) differ from HEAD" in text
    assert "Check for updates (or turn on Sync automatically)" in text
    if committed():
        assert "plugin sekond: 2 file(s) differ from HEAD" in text


def test_a_skill_file_claude_ai_reformatted_counts_as_the_same():
    ours = b"---\nname: a\nallowed-tools:\n  - Bash\n  - Read\n---\n\nBody.  \nMore.\n"
    theirs = b"---\nname: a\nallowed-tools:\n- Bash\n- Read\n---\nBody.\r\nMore.\n\n"
    assert kit.same_skill_file("skills/a/SKILL.md", ours, theirs), "YAML layout, trailing blanks, line endings"
    assert not kit.same_skill_file("skills/a/SKILL.md", ours, theirs.replace(b"Read", b"Write"))
    assert not kit.same_skill_file("skills/a/watch.py", b"x = 1\n", b"x = 2\n")
    assert kit.same_skill_file("skills/a/watch.py", b"x = 1\r\n", b"x = 1\n")
    assert kit.same_skill_file("skills/a/SKILL.md", ours, ours.replace(b"\n", b"\r\n")), "CRLF throughout"
    assert kit.same_skill_file("skills/a/logo.png", b"\x89PNG\xff\x00", b"\x89PNG\xff\x00"), "binary files compare"


def test_status_names_a_plugin_this_terminal_also_installed(tmp_path):
    text, code = status(tmp_path, own={"sekond-code@sekond-skills": "0.7.10"})
    assert code == 1 and "plugin sekond-code: also installed by this terminal (sekond-code@sekond-skills)" in text
    assert "takes precedence" in text and "claude plugin uninstall sekond-code@sekond-skills" in text
    text, _ = status(tmp_path / "two", own={"sekond-code@sekond-skills": "1", "sekond-code@other": "1"})
    assert "claude plugin uninstall sekond-code@other && claude plugin uninstall sekond-code@sekond-skills" in text


def test_status_cannot_tell_without_one_account_folder(tmp_path):
    pl, sk, sy = machine(tmp_path)
    shutil.rmtree(pl / "synced")
    lines, code = kit.status_lines(False, pl, sk, sy)
    assert code == 2 and any(l.startswith("account plugins: none synced to this machine") for l in lines)
    assert not any(l.startswith("plugin sekond") for l in lines), "no install advice for a terminal that does not sync"
    assert not any("missing" in l and "humanizer" in l for l in lines), "an account plugin is unknown, not missing"
    assert any("humanizer not checked" in l for l in lines)
    pl2, sk2, sy2 = machine(tmp_path / "two")
    (pl2 / "synced" / "other_acct").mkdir()
    (sy2 / "other_acct").mkdir()
    (sy2 / "other_acct" / "manifest.json").write_text("{}")
    lines, code = kit.status_lines(False, pl2, sk2, sy2)
    assert code == 2 and any("uploaded skills: not checked" in l for l in lines)


def test_a_bucket_marker_names_the_live_account_folder(tmp_path):
    """skill-kit#34: a leftover account folder from an earlier sign-in; the `.bucket-<folder>` marker beside them
    names the one Claude Code syncs into, so status can still tell."""
    pl, sk, sy = machine(tmp_path, uploads=("grill-me",))
    (pl / "synced" / "a_old_acct").mkdir()                 # sorts first, holds nothing
    (pl / "synced" / ".bucket-acct_org").write_text("")
    (sy / "a_old_acct").mkdir()
    (sy / "a_old_acct" / "manifest.json").write_text("{}")
    (sy / ".bucket-acct_org").write_text("")
    lines, code = kit.status_lines(False, pl, sk, sy)
    assert not any(l.startswith("account plugins: none synced") for l in lines)
    assert any("uploaded skills: 1 still on the account" in l for l in lines), "the live folder's uploads are read"
    if committed():
        assert any(l.startswith("plugin sekond: synced from the account and identical") for l in lines)


def test_the_marker_wins_over_a_single_leftover_folder(tmp_path):
    """The marker names the live folder; a lone folder it does not name is not taken for it."""
    root = tmp_path / "s"
    (root / "old").mkdir(parents=True)
    (root / ".bucket-live").write_text("")
    assert kit.live_account(root, [root / "old"]) is None
    (root / "live").mkdir()
    assert kit.live_account(root, [root / "live", root / "old"]) == root / "live"


def test_setup_sh_step_4_counts_only_the_live_folders_copy_and_keeps_going(tmp_path):
    """setup.sh's guard against a fake claude: uninstall only for a copy from skill-kit in the live folder (kit.py's
    rule, several markers included); the marketplace goes only when a working plugin list shows none of it left;
    a failing removal does not stop the script."""
    import subprocess
    sh = (kit.KIT / "setup.sh").read_text()
    step = sh[sh.index('say "4/7'):sh.index('say "5/7')]
    # layout -> (plugins the step uninstalls, marketplace removed)
    cases = {"live": (["sekond-code"], False), "leftover": ([], False), "both-kit": (["sekond", "sekond-code"], True),
             "markers-stale": (["sekond-code"], False), "foreign": ([], False), "no-meta": ([], False),
             "stuck": ([], False), "list-fails": ([], False)}
    for layout, (want_uninstalled, want_removed) in cases.items():
        d = tmp_path / layout
        (d / "bin").mkdir(parents=True)
        (d / "bin" / "claude").write_text('#!/bin/sh\ncase "$*" in\n'
            '  "plugin list") [ -f "$HOME/list-fails" ] && exit 1\n'
            '    for p in sekond sekond-code; do [ -f "$HOME/gone-$p" ] || echo "  $p@sekond-skills"; done;;\n'
            '  "plugin marketplace list") echo "  sekond-skills";;\n'
            '  "plugin uninstall "*) [ -f "$HOME/stuck" ] && exit 1; p=${3%@*}; touch "$HOME/gone-$p";;\n'
            '  "plugin marketplace remove "*) touch "$HOME/market-removed"; exit 1;;\nesac\n')
        (d / "bin" / "claude").chmod(0o755)
        if layout in ("stuck", "list-fails"):
            (d / layout).write_text("")
        root = d / ".claude/plugins/synced"
        acct = root / ("old" if layout == "leftover" else "acct")
        for name in (("sekond", "sekond-code") if layout == "both-kit" else ("sekond-code",)):
            m = acct / f"{name}~g2/.claude-plugin"
            m.mkdir(parents=True)
            (m / "plugin.json").write_text(json.dumps({"name": name}, indent=2))
            if layout != "no-meta":
                market = "someone-else" if layout == "foreign" else "skill-kit"
                (acct / f"{name}~g2.meta.json").write_text(json.dumps({"marketplace_name": market}))
        (root / "acct").mkdir(parents=True, exist_ok=True)
        (root / ".bucket-acct").write_text("")
        if layout == "markers-stale":                 # a second folder and a marker naming a folder that is gone
            (root / "other").mkdir()
            (root / ".bucket-gone").write_text("")
        script = 'set -euo pipefail\nDRY=0\nsay(){ :; }; ok(){ echo "ok $*"; }; warn(){ echo "warn $*"; }\nrun(){ eval "$@"; }\n'
        r = subprocess.run(["bash", "-c", script + step + '\necho END'], capture_output=True, text=True,
                           env={"HOME": str(d), "PATH": f"{d / 'bin'}:/usr/bin:/bin"})
        assert r.returncode == 0 and r.stdout.strip().endswith("END"), (layout, r.stdout, r.stderr)
        gone = sorted(p.name[len("gone-"):] for p in d.glob("gone-*"))
        assert gone == want_uninstalled, (layout, gone)
        assert (d / "market-removed").exists() == want_removed, layout


def test_build_monitor_readiness_requires_isolation_and_fresh_coverage():
    """A null dispatcher heartbeat must never authorize an unattended launch."""
    text = (kit.KIT / "plugins/sekond-code/skills/build-monitor/SKILL.md").read_text()
    ready = text[text.index("## ready?"):]
    assert "--check-launch" in ready and "Build host readiness unconfirmed" in ready
    assert "connected coverage" in ready and "cannot establish readiness" in ready
    assert "owner" in ready and "claude-build-serial@" in ready
    hourly = text[text.index("## hourly"):text.index("## Handling a line")]
    assert "--summary --hourly" in hourly, "only the hourly check uses up `morning`"


def test_a_synced_kit_plugin_without_a_meta_file_cannot_be_told(tmp_path):
    pl, sk, sy = machine(tmp_path)
    (pl / "synced" / "acct_org" / "uuid-0.meta.json").unlink()
    (pl / "synced" / ".staging").mkdir()                       # a hidden folder beside it is not a second account
    bad = pl / "synced" / "acct_org" / "odd" / ".claude-plugin"
    bad.mkdir(parents=True)
    (bad / "plugin.json").write_text(json.dumps({"name": ["not", "a", "string"]}))
    lines, code = kit.status_lines(False, pl, sk, sy)
    assert code == 2 and any(l.startswith("plugin sekond: a synced copy is here, but its meta file") for l in lines)
    (pl / "installed_plugins.json").write_text(json.dumps({"plugins": {"sekond@sekond-skills": [{"scope": "user"}]}}))
    lines, _ = kit.status_lines(False, pl, sk, sy)
    assert any("this terminal's own copy (sekond@sekond-skills) stays" in l for l in lines)
    assert not any("claude plugin uninstall" in l for l in lines), "no uninstall while the account's copy is unsure"


def test_a_same_named_plugin_from_another_marketplace_is_not_ours(tmp_path):
    pl, sk, sy = machine(tmp_path)
    (pl / "synced" / "acct_org" / "uuid-0.meta.json").write_text(json.dumps({"marketplace_name": "someone-else"}))
    lines, code = kit.status_lines(False, pl, sk, sy)
    assert code == 1 and any(l.startswith("plugin sekond: not synced from the account") for l in lines)


def test_status_names_uploaded_skills_that_duplicate_the_plugin(tmp_path):
    text, code = status(tmp_path, uploads=("grill-me", "pricing", "pdf"))
    assert code == 1 and "uploaded skills: 2 still on the account beside the plugin (grill-me, pricing)" in text


def test_status_names_missing_build_skills(tmp_path):
    text, code = status(tmp_path, local=(), others=(), own={})
    assert code == 1 and "impeccable (skill or plugin" in text and "humanizer (claude.ai account plugin" in text


def test_installed_plugins_prefers_the_user_scope_and_skips_malformed_entries(tmp_path):
    pl = tmp_path / "p"
    pl.mkdir()
    (pl / "installed_plugins.json").write_text(json.dumps({"plugins": {
        "a@m": [{"scope": "project", "projectPath": "/x", "version": "0.7.1"}, {"scope": "user", "version": "0.7.6"}],
        "only-project@m": [{"scope": "project", "version": "1.0"}],
        "broken@m": ["not a dict", 5], "odd@m": "nope"}}))
    got = kit.installed_plugins(pl)
    assert got["a@m"] == "0.7.6" and got["only-project@m"] == "1.0"
    assert "broken@m" not in got and "odd@m" not in got
    for bad in ([1, 2], "x", None):
        (pl / "installed_plugins.json").write_text(json.dumps({"plugins": bad}))
        assert kit.installed_plugins(pl) == {}


# ----------------------------------------------------------------------------- portable

def files(root):
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def test_portable_outputs_are_deterministic_and_discoverable(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for root in (a, b):
        assert kit.main(["portable", "--output", str(root)]) == 0
    assert files(a) == files(b)
    names = kit.load_catalog()["portable"]
    assert "build-guide" in names
    assert sorted(names) == sorted(p.name for p in (a / ".agents/skills").iterdir())
    catalog = kit.render_catalog()
    for name in names:
        plugin = f"plugins/sekond-code/skills/{name}/SKILL.md"
        local = f".agents/skills/{name}/SKILL.md"
        assert plugin in catalog and local in catalog
        assert (a / plugin).read_text(encoding="utf-8") == (kit.KIT / plugin).read_text(encoding="utf-8")
        source = (kit.KIT / "portable" / name / "SKILL.md").read_text(encoding="utf-8")
        common, rules, _ = kit.split_frontmatter(source)
        for path in (plugin, local):
            output = (a / path).read_bytes()
            assert b"\r" not in output
            fm, body, error = kit.split_frontmatter(output.decode())
            assert not error and body.count(rules) == 1
            assert fm["name"] == name and fm["description"] == common["description"]
            if path == local:
                assert fm == common
                assert "$ARGUMENTS" not in body and "${CLAUDE_SKILL_DIR}" not in body
            elif name == "build-guide":
                assert fm["disable-model-invocation"] is True
    assert all(f"| `{s.name}` |" in catalog for s in kit.all_skills())


def test_portable_never_overwrites_an_unmanaged_skill(tmp_path):
    write_skill(tmp_path / ".agents/skills", "build-guide", "description: My own guide\n")
    before = files(tmp_path)
    assert kit.main(["portable", "--output", str(tmp_path)]) == 1
    assert files(tmp_path) == before


def test_portable_codex_install_keeps_unrelated_files_and_refuses_existing_skills(tmp_path):
    root = tmp_path / ".agents/skills"
    write_skill(root, "unrelated", "description: My own guide\n")
    (tmp_path / "AGENTS.md").write_text("User owned")
    before = files(tmp_path)
    args = ["portable", "--codex-repo", str(tmp_path)]
    assert kit.main(args) == 0
    expected = before.copy()
    for name in kit.load_catalog()["portable"]:
        expected[f".agents/skills/{name}/SKILL.md"] = kit.render_portable(name)[1].encode()
    for helper in ("client.py", "build_status.py"):
        expected[f".agents/skills/build-client/{helper}"] = (
            kit.PLUGIN_SKILLS / "build-client" / helper).read_text(encoding="utf-8").encode()
    assert files(tmp_path) == expected
    assert kit.main(args) == 1
    assert files(tmp_path) == expected


@pytest.mark.parametrize("folder", ["build-guide", "some-other-name"])
def test_portable_codex_install_checks_folder_and_declared_name(tmp_path, folder):
    write_skill(tmp_path / ".agents/skills", folder, "name: build-guide\ndescription: Already mine\n")
    before = files(tmp_path)
    assert kit.main(["portable", "--codex-repo", str(tmp_path)]) == 1
    assert files(tmp_path) == before


def test_portable_codex_install_does_not_follow_symlinks(tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    try:
        (tmp_path / ".agents").symlink_to(other, target_is_directory=True)
    except OSError:
        pytest.skip("directory symlinks unavailable")
    assert kit.main(["portable", "--codex-repo", str(tmp_path)]) == 1
    assert not list(other.iterdir())


@pytest.fixture
def shared(tmp_path, monkeypatch):
    root = tmp_path / "kit"
    for folder in ("plugins", "portable"):
        shutil.copytree(kit.KIT / folder, root / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for file in ("catalog.yml", "catalog.md", "VERSION"):
        shutil.copy(kit.KIT / file, root)
    monkeypatch.setattr(kit, "KIT", root)
    monkeypatch.setattr(kit, "UNIVERSAL", root / "plugins/sekond/skills")
    monkeypatch.setattr(kit, "PLUGIN_SKILLS", root / "plugins/sekond-code/skills")
    monkeypatch.setattr(kit, "CATALOG_YML", root / "catalog.yml")
    monkeypatch.setattr(kit, "CATALOG_MD", root / "catalog.md")
    assert kit.cmd_catalog(check=True) == 0
    return root / "portable/build-guide"


@pytest.mark.parametrize("file", ["SKILL.md", "codex.md", "claude.md"])
def test_portable_catalog_catches_same_line_count_drift(shared, file):
    path = shared / file
    path.write_text(path.read_text(encoding="utf-8").rstrip() + " Changed.\n", encoding="utf-8")
    assert kit.cmd_catalog(check=True) == 1


@pytest.mark.parametrize("file", ["SKILL.md", "codex.md", "claude.md"])
def test_portable_requires_all_sources(shared, file, tmp_path):
    (shared / file).unlink()
    assert kit.cmd_lint(False) == 1
    assert kit.main(["portable", "--output", str(tmp_path / "out")]) == 1
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("file,change", [
    ("SKILL.md", "allowed-tools: Bash\n"), ("SKILL.md", "hooks: {}\n"),
    ("SKILL.md", "name: duplicate\n"), ("claude.md", "new-flag: true\n"),
    ("claude.md", "name: build-guide\n"), ("codex.md", "---\nmodel: secret\n---\n"),
    ("codex.md", "Use the AskUserQuestion tool."), ("SKILL.md", "Run !`echo hidden`."),
    ("SKILL.md", "Use ${CLAUDE_SKILL_DIR}."), ("SKILL.md", "Use the Bash tool."),
])
def test_portable_rejects_mixed_client_conventions(shared, file, change, tmp_path):
    path = shared / file
    text = path.read_text(encoding="utf-8")
    if file == "codex.md":
        text = change + text
    elif change.endswith("\n"):
        text = text.replace("---\n", "---\n" + change, 1)
    else:
        text += change
    path.write_text(text, encoding="utf-8")
    assert kit.main(["portable", "--output", str(tmp_path / "out")]) == 1


@pytest.mark.parametrize("file", ["SKILL.md", "codex.md"])
@pytest.mark.parametrize("instruction", [
    "Use the `Monitor` tool.", "Use the `Agent` tool.", "Use **Read** tool.",
    "Call __Grep__(pattern).", "Invoke `Edit`.", "Run TaskUpdate(...).",
    "Use the [Monitor](tools.md) tool.", "Use the [Agent][tools] tool.",
    "Call TaskGet(1).", "Use TaskList().", "Run TaskStop(...).",
])
def test_portable_rejects_claude_tools_in_plain_or_formatted_text(tmp_path, monkeypatch, file, instruction):
    source = tmp_path / "portable/build-guide"
    shutil.copytree(kit.KIT / "portable/build-guide", source)
    monkeypatch.setattr(kit, "KIT", tmp_path)
    with (source / file).open("a", encoding="utf-8") as f:
        f.write(instruction + "\n")
    with pytest.raises(ValueError, match="Claude tools"):
        kit.render_portable("build-guide")


@pytest.mark.parametrize("name", ["build-guide", "build", "ship", "../escape"])
def test_portable_rejects_duplicate_reserved_and_unsafe_names(shared, name, tmp_path):
    text = kit.CATALOG_YML.read_text(encoding="utf-8")
    kit.CATALOG_YML.write_text(text.replace("portable:\n", f"portable:\n  - {name}\n"), encoding="utf-8")
    assert kit.cmd_lint(False) == 1
    assert kit.main(["portable", "--output", str(tmp_path / "out")]) == 1


def test_portable_rejects_conflicting_plugin_and_changed_generated_file(shared):
    plugin = kit.PLUGIN_SKILLS / "build-guide/SKILL.md"
    plugin.write_text(plugin.read_text(encoding="utf-8") + "Edited.\n", encoding="utf-8")
    assert kit.cmd_lint(False) == 1
    assert kit.cmd_catalog(check=True) == 1
    write_skill(kit.UNIVERSAL, "build-guide", "description: A duplicate.\n")
    assert kit.main(["portable", "--output", str(shared.parent.parent / "out")]) == 1


@pytest.mark.parametrize("helper", ["client.py", "build_status.py"])
def test_portable_client_helper_drift_blocks_install(shared, helper, tmp_path):
    path = kit.PLUGIN_SKILLS / "build-client" / helper
    with path.open("a", encoding="utf-8") as f:
        f.write("# changed\n")
    assert kit.main(["portable", "--codex-repo", str(tmp_path)]) == 1
    assert not (tmp_path / ".agents").exists()
