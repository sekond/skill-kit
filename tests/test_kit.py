import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kit  # noqa: E402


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
    assert any("claude.ai upload rejects" in e for e in errors)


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


def test_package_puts_skill_in_named_folder(tmp_path):
    d = write_skill(tmp_path / "u", "pack-me", "description: x\n")
    (d / "reference.md").write_text("more", encoding="utf-8")
    (d / ".hidden").write_text("no", encoding="utf-8")
    out = kit.package_skill(skill(tmp_path / "u", "pack-me"), tmp_path / "dist")
    with zipfile.ZipFile(out) as z:
        names = sorted(z.namelist())
    assert names == ["pack-me/SKILL.md", "pack-me/reference.md"]


def test_check_reports_missing_drift_and_ok(tmp_path, monkeypatch, capsys):
    uni = tmp_path / "universal"
    write_skill(uni, "same", "description: a\n")
    write_skill(uni, "changed", "description: a\n")
    write_skill(uni, "missing", "description: a\n")
    synced = tmp_path / "synced"
    write_skill(synced, "same", "description: a\n")
    write_skill(synced, "changed", "description: edited\n")
    write_skill(synced, "pdf", "description: anthropic builtin\n")
    (tmp_path / "catalog.yml").write_text("external:\n  pdf: {decision: keep}\n", encoding="utf-8")
    monkeypatch.setattr(kit, "UNIVERSAL", uni)
    monkeypatch.setattr(kit, "CATALOG_YML", tmp_path / "catalog.yml")
    rc = kit.cmd_check(synced)
    out = capsys.readouterr().out
    assert rc == 1
    assert "ok       same" in out and "DRIFT    changed" in out and "MISSING  missing" in out
    assert "unmanaged" not in out  # pdf is declared external


def test_check_reads_the_nested_account_folder(tmp_path, monkeypatch, capsys):
    uni = tmp_path / "universal"
    write_skill(uni, "same", "description: a\n")
    account = tmp_path / "synced" / "acct_org"
    write_skill(account, "same", "description: a\n")
    (account / "manifest.json").write_text("{}", encoding="utf-8")
    (tmp_path / "catalog.yml").write_text("external: {}\n", encoding="utf-8")
    monkeypatch.setattr(kit, "UNIVERSAL", uni)
    monkeypatch.setattr(kit, "CATALOG_YML", tmp_path / "catalog.yml")
    rc = kit.cmd_check(tmp_path / "synced")
    out = capsys.readouterr().out
    assert rc == 0 and "ok       same" in out and "unmanaged" not in out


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
    # The manifest version is the plugin's own counter (bumped when plugins/sekond-code changes),
    # so it is NOT compared with VERSION. It only has to be a valid x.y.z that Claude Code can compare.
    import json
    import re
    market = json.loads((kit.KIT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    root = market.get("metadata", {}).get("pluginRoot", ".")
    assert market["plugins"]
    for entry in market["plugins"]:
        src = (kit.KIT / entry["source"]).resolve()
        manifest = json.loads((src / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert manifest["name"] == entry["name"], root
        assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]), manifest["version"]


def test_no_old_build_process_in_skills():
    root = Path(__file__).resolve().parents[1] / "plugins" / "sekond-code" / "skills"
    banned = ("claude-build-setup", "autostart", "ntfy", "build.py", "monitor chat")
    for f in root.glob("*/SKILL.md"):
        if f.parent.name == "build-monitor":
            continue
        text = f.read_text(encoding="utf-8")
        for word in banned:
            assert word not in text, f"{f.parent.name} mentions {word}"


def test_build_monitor_carries_the_removal_notice():
    f = Path(__file__).resolve().parents[1] / "plugins/sekond-code/skills/build-monitor/SKILL.md"
    assert "old dispatcher and is about to be removed" in f.read_text(encoding="utf-8")
