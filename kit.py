#!/usr/bin/env python3
"""skill-kit: lint, package, check and catalogue the skills that belong to me.

Layout:
    universal/<name>/SKILL.md                 plain skills, uploaded to the claude.ai account
    plugins/sekond-code/skills/<name>/SKILL.md Claude Code-only skills, served by the marketplace
    catalog.yml                               decisions about skills the kit does not own

Usage:
    python3 kit.py lint [--strict]      validate every skill; exit 1 on errors
    python3 kit.py package              write dist/<name>.zip for each universal skill
    python3 kit.py check [--synced DIR] diff universal/ against ~/.claude/skills/synced/
    python3 kit.py catalog [--check]    regenerate catalog.md (or exit 1 if it is stale)
    python3 kit.py status [--no-fetch]  is this machine on the current skill-kit? changes nothing

Requires PyYAML.
"""
from __future__ import annotations

import argparse
import contextlib
import filecmp
import io
import json
import subprocess
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KIT = Path(__file__).resolve().parent
UNIVERSAL = KIT / "universal"
PLUGIN = KIT / "plugins" / "sekond-code"
PLUGIN_SKILLS = PLUGIN / "skills"
DIST = KIT / "dist"
CATALOG_YML = KIT / "catalog.yml"
CATALOG_MD = KIT / "catalog.md"
SYNCED_DEFAULT = Path.home() / ".claude" / "skills" / "synced"

# The Agent Skills spec. claude.ai uploads reject any other frontmatter key.
SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
# Claude Code accepts these on top; allowed only in the plugin tier.
CODE_KEYS = {
    "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "disallowed-tools", "model", "effort", "context", "agent", "background", "hooks", "paths",
    "shell",
}
RESERVED_NAMES = {"synced", "anthropic-skills"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
INJECT_INLINE = re.compile(r"(^|\s)!`")
INJECT_BLOCK = re.compile(r"^```!\s*$", re.M)
MAX_BODY_LINES = 500
DESC_SOFT_MAX = 600       # keeps the skill listing budget healthy
DESC_HARD_MAX = 1536      # Claude Code truncates here


@dataclass
class Skill:
    name: str
    tier: str                      # "universal" | "plugin"
    path: Path
    frontmatter: dict = field(default_factory=dict)
    body: str = ""
    fm_error: str | None = None

    @property
    def description(self) -> str:
        return str(self.frontmatter.get("description", "")).strip()

    @property
    def body_lines(self) -> int:
        return len(self.body.splitlines())


def split_frontmatter(text: str) -> tuple[dict, str, str | None]:
    """Return (frontmatter, body, error). Frontmatter counts only if '---' is line 1."""
    if not text.startswith("---\n"):
        return {}, text, "no frontmatter (file must start with '---')"
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text, "frontmatter not closed"
    raw = text[4:end]
    body = text[end + 4:].lstrip("\n")
    try:
        fm = yaml.safe_load(raw) or {}
    except yaml.YAMLError as e:
        return {}, body, f"frontmatter YAML does not parse: {e}"
    if not isinstance(fm, dict):
        return {}, body, "frontmatter is not a mapping"
    return fm, body, None


def load_skills(root: Path, tier: str) -> list[Skill]:
    skills: list[Skill] = []
    if not root.exists():
        return skills
    for d in sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")):
        s = Skill(name=d.name, tier=tier, path=d)
        md = d / "SKILL.md"
        if md.exists():
            s.frontmatter, s.body, s.fm_error = split_frontmatter(md.read_text(encoding="utf-8"))
        else:
            s.fm_error = "SKILL.md missing"
        skills.append(s)
    return skills


def all_skills() -> list[Skill]:
    return load_skills(UNIVERSAL, "universal") + load_skills(PLUGIN_SKILLS, "plugin")


# ----------------------------------------------------------------------------- lint

def lint_skill(s: Skill) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not NAME_RE.match(s.name):
        errors.append("folder name must be lowercase letters, digits and hyphens")
    if s.name in RESERVED_NAMES:
        errors.append(f"'{s.name}' is a reserved name in Claude Code")
    if s.fm_error:
        errors.append(s.fm_error)
        return errors, warnings
    fm_name = s.frontmatter.get("name")
    if fm_name is not None and fm_name != s.name:
        errors.append(f"frontmatter name '{fm_name}' differs from folder name")
    desc = s.description
    if not desc:
        errors.append("description missing (Claude uses it to decide when to load the skill)")
    elif len(desc) > DESC_HARD_MAX:
        errors.append(f"description is {len(desc)} chars; Claude Code truncates at {DESC_HARD_MAX}")
    elif len(desc) > DESC_SOFT_MAX:
        warnings.append(f"description is {len(desc)} chars; aim for under {DESC_SOFT_MAX}")
    keys = set(s.frontmatter)
    unknown = keys - SPEC_KEYS - CODE_KEYS
    if unknown:
        errors.append(f"unknown frontmatter keys: {', '.join(sorted(unknown))}")
    if s.tier == "universal":
        extra = (keys & CODE_KEYS)
        if extra:
            errors.append(
                "claude.ai upload rejects: " + ", ".join(sorted(extra)) +
                " (move the skill to plugins/sekond-code or drop the keys)")
        if INJECT_INLINE.search(s.body) or INJECT_BLOCK.search(s.body):
            errors.append("uses !`command` injection, which does not run in synced skills")
    if s.body_lines > MAX_BODY_LINES:
        warnings.append(f"body is {s.body_lines} lines; keep SKILL.md under {MAX_BODY_LINES}, move detail to files")
    if not s.body.strip():
        errors.append("body is empty")
    return errors, warnings


def cmd_lint(strict: bool) -> int:
    skills = all_skills()
    names: dict[str, list[str]] = {}
    for s in skills:
        names.setdefault(s.name, []).append(s.tier)
    bad = 0
    for s in skills:
        errors, warnings = lint_skill(s)
        if len(names[s.name]) > 1:
            errors.append(f"name also exists in {', '.join(t for t in names[s.name] if t != s.tier)} tier")
        for e in errors:
            print(f"ERROR   {s.tier}/{s.name}: {e}")
        for w in warnings:
            print(f"warning {s.tier}/{s.name}: {w}")
        if errors or (strict and warnings):
            bad += 1
    print(f"{len(skills)} skills, {bad} with problems")
    return 1 if bad else 0


# -------------------------------------------------------------------------- package

def package_skill(s: Skill, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"{s.name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p for p in s.path.rglob("*") if p.is_file()):
            if "__pycache__" in f.parts or f.name.startswith("."):
                continue
            z.write(f, Path(s.name) / f.relative_to(s.path))
    return out


def cmd_package() -> int:
    skills = load_skills(UNIVERSAL, "universal")
    if not skills:
        print("universal/ holds no skills yet")
        return 0
    rc = 0
    for s in skills:
        errors, _ = lint_skill(s)
        if errors:
            print(f"skip    {s.name}: fix lint errors first")
            rc = 1
            continue
        print(f"wrote   {package_skill(s, DIST).relative_to(KIT)}")
    return rc


# ---------------------------------------------------------------------------- check

def diff_dirs(a: Path, b: Path) -> list[str]:
    """Files that differ or exist on one side only, as relative paths."""
    out: list[str] = []
    cmp = filecmp.dircmp(a, b, ignore=[".DS_Store", "__pycache__"])

    def walk(c: filecmp.dircmp, prefix: str) -> None:
        out.extend(f"{prefix}{f} (kit only)" for f in c.left_only)
        out.extend(f"{prefix}{f} (account only)" for f in c.right_only)
        out.extend(f"{prefix}{f} (differs)" for f in c.diff_files)
        for name, sub in c.subdirs.items():
            walk(sub, f"{prefix}{name}/")

    walk(cmp, "")
    return out


def account_dir(synced: Path) -> Path | None:
    """Newer Claude Code versions nest the skills one level down, in a folder per account
    (<account>_<org>/ with a manifest.json). Use that folder when there is exactly one."""
    nested = [p for p in synced.iterdir() if p.is_dir() and (p / "manifest.json").is_file()]
    if not nested:
        return synced
    return nested[0] if len(nested) == 1 else None


def cmd_check(synced: Path) -> int:
    if not synced.exists():
        print(f"{synced} not found. Run this on a terminal signed in with the claude.ai account; "
              "Claude Code downloads the account's skills there.")
        return 2
    resolved = account_dir(synced)
    if resolved is None:
        print(f"{synced} holds more than one account folder; pass one with --synced")
        return 2
    synced = resolved
    kit = {s.name: s for s in load_skills(UNIVERSAL, "universal")}
    external = set((load_catalog().get("external") or {}).keys())
    account = {p.name for p in synced.iterdir() if p.is_dir() and not p.name.startswith(".")}
    rc = 0
    for name, s in sorted(kit.items()):
        if name not in account:
            print(f"MISSING  {name}: in kit, not on the account (upload dist/{name}.zip)")
            rc = 1
            continue
        d = diff_dirs(s.path, synced / name)
        if d:
            rc = 1
            print(f"DRIFT    {name}:")
            for line in d:
                print(f"           {line}")
        else:
            print(f"ok       {name}")
    for name in sorted(account - set(kit) - external):
        print(f"unmanaged {name}: on the account, not in the kit (add to catalog.yml external: or import it)")
    return rc


# -------------------------------------------------------------------------- catalog

def load_catalog() -> dict:
    if not CATALOG_YML.exists():
        return {}
    return yaml.safe_load(CATALOG_YML.read_text(encoding="utf-8")) or {}


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def render_catalog() -> str:
    cat = load_catalog()
    version = (KIT / "VERSION").read_text().strip()
    lines = [f"# Skill catalog", "",
             f"Generated by `kit.py catalog` from the tree and `catalog.yml`. Kit version {version}.",
             "Edit `catalog.yml` or the skills, not this file.", ""]

    for tier, root, title, reach in (
        ("universal", UNIVERSAL, "Universal skills (claude.ai account)",
         "web, phone, Cowork, cloud sessions, every signed-in terminal"),
        ("plugin", PLUGIN_SKILLS, "Claude Code-only skills (plugin `sekond-code`)",
         "terminals that added the marketplace"),
    ):
        skills = load_skills(root, tier)
        lines += [f"## {title}", "", f"Reach: {reach}.", ""]
        if not skills:
            lines += ["_None yet._", ""]
            continue
        lines += ["| Skill | Description | Lines | Files |", "|---|---|---:|---:|"]
        for s in skills:
            files = sum(1 for p in s.path.rglob("*") if p.is_file())
            lines.append(f"| `{s.name}` | {_cell(s.description[:160])} | {s.body_lines} | {files} |")
        lines.append("")

    ext = cat.get("external") or {}
    if ext:
        lines += ["## Skills and plugins the kit does not own", "",
                  f"Inventory as of {cat.get('inventory_date', 'unknown')}. "
                  "Decision legend: **keep** · **merge** (into a kit skill) · **move** (to a repo or tier) · "
                  "**drop** · **review** (decide on /plugin → Stats data; default named in Why).", "",
                  "| Name | Source | Tier today | Decision | Why |", "|---|---|---|---|---|"]
        for name, e in ext.items():
            lines.append(f"| `{name}` | {_cell(e.get('source', ''))} | {_cell(e.get('tier', ''))} | "
                         f"**{_cell(e.get('decision', ''))}** | {_cell(e.get('why', ''))} |")
        lines.append("")
    return "\n".join(lines)


def cmd_catalog(check: bool) -> int:
    text = render_catalog()
    if check:
        current = CATALOG_MD.read_text(encoding="utf-8") if CATALOG_MD.exists() else ""
        if current != text:
            print("catalog.md is stale; run `python3 kit.py catalog`")
            return 1
        print("catalog.md is current")
        return 0
    CATALOG_MD.write_text(text, encoding="utf-8")
    print(f"wrote   {CATALOG_MD.relative_to(KIT)}")
    return 0


# --------------------------------------------------------------------------- status

PLUGIN_ID = "sekond-code@sekond-skills"
PLUGINS_DEFAULT = Path.home() / ".claude" / "plugins"
SKILLS_DEFAULT = Path.home() / ".claude" / "skills"
# Skills from outside this kit that a ship-kit /build or its reviewer uses, and how to tell they are here
# (grill-me is one of this kit's own universal skills: the account-skills line covers it).
BUILD_SKILLS = {"to-spec": "plugin mattpocock-skills, used while /build plans",
                "impeccable": "skill or plugin impeccable, used by the reviewer",
                "humanizer": "claude.ai account plugin humanizer, used by workers and the reviewer"}


def git_out(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=KIT, capture_output=True, text=True)


def installed_plugins(plugins: Path) -> dict[str, str]:
    """Installed plugin id -> version, from Claude Code's own record: the user-scope install, which every
    session loads; a project-scope one only when there is no user-scope install. Malformed entries are skipped."""
    try:
        data = json.loads((plugins / "installed_plugins.json").read_text())
    except (OSError, ValueError):
        return {}
    out, record = {}, data.get("plugins") if isinstance(data, dict) else None
    for key, entries in (record.items() if isinstance(record, dict) else []):
        entries = [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []
        chosen = next((e for e in entries if e.get("scope") == "user"), entries[0] if entries else None)
        if chosen is not None:
            out[key] = str(chosen.get("version") or "?")
    return out


def account_plugins(plugins: Path) -> set[str]:
    """Names of the claude.ai account's plugins, which Claude Code downloads to plugins/synced/<account>/<id>/."""
    names = set()
    for manifest in plugins.glob("synced/*/*/.claude-plugin/plugin.json"):
        try:
            names.add(json.loads(manifest.read_text()).get("name") or "")
        except (OSError, ValueError):
            pass
    return names - {""}


def status_lines(fetch: bool, plugins: Path, skills: Path, synced: Path) -> tuple[list[str], int]:
    """The machine's skill-kit state, one line each, and the exit code: 0 current, 1 something to do, 2 cannot
    tell. Nothing here blocks a build; /dev shows the lines (sekond/ship-kit#283)."""
    lines, code = [], 0
    branch = git_out("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() or "?"
    version = (KIT / "VERSION").read_text().strip()
    where, ref = f"skill-kit {version} at {KIT} (branch {branch})", "HEAD"
    if not fetch:
        lines.append(f"{where}: not compared with origin (--no-fetch)")
    elif (f := git_out("fetch", "-q", "origin", "main")).returncode:
        lines.append(f"{where}: fetching origin failed: {(f.stderr or f.stdout).strip()[-200:]}")
        code = 2
    else:
        count = lambda rng: int(git_out("rev-list", "--count", rng).stdout.strip() or 0)
        behind, ahead = count("HEAD..origin/main"), count("origin/main..HEAD")
        ref = "origin/main"
        if behind or ahead or branch != "main":
            lines.append(f"{where}: {behind} behind and {ahead} ahead of origin/main"
                         f"{'' if branch == 'main' else ', not on main'}; fix: git -C {KIT} switch main && git -C {KIT} pull --ff-only")
            code = max(code, 1)
        else:
            lines.append(f"{where}: current with origin/main")
    shown = git_out("show", f"{ref}:plugins/sekond-code/.claude-plugin/plugin.json")
    try:
        latest = json.loads(shown.stdout).get("version") if not shown.returncode else None
    except ValueError:
        latest = None
    have = installed_plugins(plugins)
    if PLUGIN_ID not in have:
        lines.append(f"plugin sekond-code: not installed; fix: claude plugin install {PLUGIN_ID}")
        code = max(code, 1)
    elif latest and have[PLUGIN_ID] != latest:
        lines.append(f"plugin sekond-code: {have[PLUGIN_ID]} installed, {latest} published; fix: claude plugin "
                     f"marketplace update sekond-skills && claude plugin update {PLUGIN_ID}")
        code = max(code, 1)
    elif not latest:
        lines.append(f"plugin sekond-code: {have[PLUGIN_ID]} installed, the published version could not be read")
        code = max(code, 2)
    else:
        lines.append(f"plugin sekond-code: {have[PLUGIN_ID]} installed")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = cmd_check(synced)
    rows = out.getvalue().splitlines()
    bad = [r.split()[1].rstrip(":") for r in rows if r.startswith(("MISSING", "DRIFT"))]
    if rc == 2:
        lines.append(f"account skills: not checked ({rows[0] if rows else 'no synced folder'})")
        code = max(code, 2)
    elif bad:
        lines.append(f"account skills: {len(bad)} differ from universal/ ({', '.join(bad)}); fix: python3 {KIT}/kit.py "
                     f"package"
                     " and upload the zip on claude.ai (Settings, Skills)")
        code = max(code, 1)
    else:
        lines.append(f"account skills: {sum(r.startswith('ok') for r in rows)} match universal/")
    present = {
        "to-spec": any(k.startswith("mattpocock-skills@") for k in have),
        "impeccable": (skills / "impeccable" / "SKILL.md").is_file() or any(k.startswith("impeccable@") for k in have),
        "humanizer": "humanizer" in account_plugins(plugins) or any(k.startswith("humanizer@") for k in have),
    }
    missing = [f"{n} ({BUILD_SKILLS[n]})" for n, ok in present.items() if not ok]
    if missing:
        lines.append(f"build skills: missing {'; '.join(missing)}. A build goes on without them: /build writes the "
                     "PRD by hand, the reviewer writes `design: not checked` or `copy: not checked`")
        code = max(code, 1)
    else:
        lines.append(f"build skills: {', '.join(present)} present")
    return lines, code


def cmd_status(fetch: bool, plugins: Path, skills: Path, synced: Path) -> int:
    lines, code = status_lines(fetch, plugins, skills, synced)
    print("\n".join(lines))
    return code


# ----------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lint"); p.add_argument("--strict", action="store_true", help="warnings fail too")
    sub.add_parser("package")
    p = sub.add_parser("check"); p.add_argument("--synced", type=Path, default=SYNCED_DEFAULT)
    p = sub.add_parser("catalog"); p.add_argument("--check", action="store_true")
    p = sub.add_parser("status"); p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--plugins", type=Path, default=PLUGINS_DEFAULT)
    p.add_argument("--skills", type=Path, default=SKILLS_DEFAULT)
    p.add_argument("--synced", type=Path, default=SYNCED_DEFAULT)
    a = ap.parse_args(argv)
    if a.cmd == "lint":
        return cmd_lint(a.strict)
    if a.cmd == "package":
        return cmd_package()
    if a.cmd == "check":
        return cmd_check(a.synced)
    if a.cmd == "catalog":
        return cmd_catalog(a.check)
    if a.cmd == "status":
        return cmd_status(not a.no_fetch, a.plugins, a.skills, a.synced)
    return 2


if __name__ == "__main__":
    sys.exit(main())
