#!/usr/bin/env python3
"""skill-kit: lint, catalogue and check the skills that belong to me.

Layout (one marketplace, two plugins; the claude.ai account syncs both to every surface):
    plugins/sekond/skills/<name>/SKILL.md       skills for everywhere: chat, mobile, Cowork, Claude Code
    plugins/sekond-code/skills/<name>/SKILL.md  skills that need Claude Code features
    portable/<name>/                           shared instructions and client wrappers
    catalog.yml                                 portable names and external inventory

Usage:
    python3 kit.py lint [--strict]      validate every skill; exit 1 on errors
    python3 kit.py catalog [--check]    regenerate catalog.md (or exit 1 if it is stale)
    python3 kit.py portable --output DIR  stage both clients in a new directory
    python3 kit.py portable --codex-repo DIR  add missing Codex skills to one project
    python3 kit.py status [--no-fetch]  is this machine on the current skill-kit? changes nothing

Requires PyYAML.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import subprocess
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

KIT = Path(__file__).resolve().parent
EVERYWHERE = KIT / "plugins" / "sekond"            # skills that must work on every surface
UNIVERSAL = EVERYWHERE / "skills"
PLUGIN = KIT / "plugins" / "sekond-code"           # skills that need Claude Code
PLUGIN_SKILLS = PLUGIN / "skills"
KIT_PLUGINS = ("sekond", "sekond-code")
TIER_PLUGIN = {"universal": "sekond", "plugin": "sekond-code"}   # a skill's tier and the plugin that carries it
CATALOG_YML = KIT / "catalog.yml"
CATALOG_MD = KIT / "catalog.md"
SYNCED_DEFAULT = Path.home() / ".claude" / "skills" / "synced"

# The Agent Skills spec: what every surface understands, chat and mobile included.
SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
# Claude Code accepts these on top; allowed only in plugins/sekond-code.
CODE_KEYS = {
    "when_to_use", "argument-hint", "arguments", "disable-model-invocation", "user-invocable",
    "disallowed-tools", "model", "effort", "context", "agent", "background", "hooks", "paths",
    "shell",
}
RESERVED_NAMES = {"synced", "anthropic-skills"}
REPOSITORY_SKILLS = {"build", "issue", "review", "ship", "status", "triage"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
INJECT_INLINE = re.compile(r"(^|\s)!`")
INJECT_BLOCK = re.compile(r"^```!\s*$", re.M)
MAX_BODY_LINES = 500
DESC_SOFT_MAX = 600       # keeps the skill listing budget healthy
DESC_HARD_MAX = 1536      # Claude Code truncates here


class UniqueLoader(yaml.SafeLoader):
    """A later YAML key must not silently replace an earlier declaration."""

    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep)
        if len(mapping) != len(node.value):
            raise yaml.YAMLError("duplicate YAML key")
        return mapping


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
        fm = yaml.load(raw, Loader=UniqueLoader) or {}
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
    if s.name in REPOSITORY_SKILLS:
        errors.append(f"'{s.name}' belongs to repository instructions rendered by ship-kit")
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
        errors.append(f"unknown frontmatter keys: {', '.join(sorted(map(str, unknown)))}")
    if s.tier == "universal":
        extra = (keys & CODE_KEYS)
        if extra:
            errors.append(
                "only Claude Code understands: " + ", ".join(sorted(extra)) +
                " (move the skill to plugins/sekond-code or drop the keys)")
        if INJECT_INLINE.search(s.body) or INJECT_BLOCK.search(s.body):
            errors.append("uses !`command` injection, which runs only in Claude Code (move it to plugins/sekond-code)")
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
            errors.append("name exists in both plugins")
        for e in errors:
            print(f"ERROR   {TIER_PLUGIN[s.tier]}/{s.name}: {e}")
        for w in warnings:
            print(f"warning {TIER_PLUGIN[s.tier]}/{s.name}: {w}")
        if errors or (strict and warnings):
            bad += 1
    try:
        portable_outputs(load_catalog())
    except (ValueError, OSError, yaml.YAMLError) as e:
        print(f"ERROR   portable: {e}")
        return 1
    print(f"{len(skills)} skills, {bad} with problems")
    return 1 if bad else 0


# ------------------------------------------------------------------- account folders

def live_account(root: Path, candidates: list[Path]) -> Path | None:
    """The account folder Claude Code syncs into now: the one an empty `.bucket-<folder name>` marker beside the
    folders names (Claude Code writes one), else the only candidate. None when that does not settle it, also when
    the marker names a folder that is not among the candidates."""
    markers = [m.name[len(".bucket-"):] for m in root.glob(".bucket-*") if m.is_file()]
    if len(markers) == 1:
        return next((p for p in candidates if p.name == markers[0]), None)
    if len(markers) > 1:
        marked = [p for p in candidates if p.name in markers]
        return marked[0] if len(marked) == 1 else None
    return candidates[0] if len(candidates) == 1 else None


def account_dir(synced: Path) -> Path | None:
    """Newer Claude Code versions nest the skills one level down, in a folder per account
    (<account>_<org>/ with a manifest.json). Use the live one (see live_account)."""
    nested = [p for p in sorted(synced.iterdir()) if p.is_dir() and (p / "manifest.json").is_file()]
    if not nested:
        return synced
    return live_account(synced, nested)


# -------------------------------------------------------------------------- catalog

def load_catalog() -> dict:
    if not CATALOG_YML.exists():
        return {}
    cat = yaml.load(CATALOG_YML.read_text(encoding="utf-8"), Loader=UniqueLoader)
    if not isinstance(cat, dict):
        raise ValueError("catalog.yml must contain a mapping")
    return cat


# ------------------------------------------------------------------------- portable

GENERATED = "<!-- Generated by kit.py portable from portable/"
CLAUDE_ONLY = re.compile(
    r"!`|^`{3}!|\$\{?(?:CLAUDE_|ARGUMENTS\b|\d+)|mcp__claude|"
    r"(?<![A-Za-z0-9])(?:Bash|AskUserQuestion|TodoWrite|WebFetch|WebSearch|ToolSearch|"
    r"Task(?:Create|Get|List|Output|Stop|Update|Delete)|Cron(?:Create|List|Delete)|"
    r"EnterPlanMode|ExitPlanMode|MultiEdit|NotebookEdit)(?![A-Za-z0-9])|"
    # Ordinary verbs such as Read are fine in prose, but reject formatted tool names and calls.
    r"(?<![A-Za-z0-9])(?:Read|Write|Edit|Glob|Grep|Skill|Agent|Task|Monitor)"
    r"(?:\](?:\(|\[)|[`*_~]+(?![A-Za-z0-9])|\s*(?:\(|tool\b))", re.M)


def portable_helpers(name: str) -> dict[str, str]:
    """Only explicit, reviewed helpers ship. Never copy an entire source directory."""
    if name != "build-client":
        return {}
    return {
        "client.py": (KIT / "portable/build-client/client.py").read_text(encoding="utf-8"),
        "build_status.py": (PLUGIN_SKILLS / "build-status/build_status.py").read_text(encoding="utf-8"),
    }


def render_portable(name: str) -> tuple[str, str]:
    """One canonical rule body. Only the Claude wrapper may add frontmatter."""
    root = KIT / "portable" / name
    fm, rules, error = split_frontmatter((root / "SKILL.md").read_text(encoding="utf-8"))
    if error or set(fm) != {"name", "description"} or fm["name"] != name:
        raise ValueError(f"{name}/SKILL.md: {error or 'expected matching name and description only'}")
    desc = fm["description"]
    if not isinstance(desc, str) or not desc.strip() or len(desc) > 1024 or not rules.strip():
        raise ValueError(f"{name}: require a description of 1–1024 characters and nonempty rules")
    extra, claude, error = split_frontmatter((root / "claude.md").read_text(encoding="utf-8"))
    if (error or not claude.strip() or extra.keys() - {"argument-hint", "disable-model-invocation", "allowed-tools"}
            or not isinstance(extra.get("argument-hint", ""), str)
            or not isinstance(extra.get("disable-model-invocation", False), bool)):
        raise ValueError(f"{name}/claude.md: {error or 'invalid Claude wrapper or unsupported key'}")
    tools = extra.get("allowed-tools", [])
    if not isinstance(tools, list) or not all(isinstance(t, str) and t.strip() for t in tools):
        raise ValueError(f"{name}/claude.md: expected a list of tools")
    codex = (root / "codex.md").read_text(encoding="utf-8")
    if not codex.strip() or codex.lstrip().startswith("---") or CLAUDE_ONLY.search(f"{desc}\n{rules}\n{codex}"):
        raise ValueError(f"{name}: expected plain instructions without Claude tools or placeholders")

    def output(metadata: dict, wrapper: str) -> str:
        header = yaml.safe_dump(metadata, allow_unicode=True, sort_keys=False, width=1024)
        return f"---\n{header}---\n\n{GENERATED}{name}/ -->\n\n{wrapper.strip()}\n\n{rules.rstrip()}\n"

    return output({**fm, **extra}, claude), output(fm, codex)


def portable_outputs(cat: dict, *, check_plugins: bool = True) -> dict[str, tuple[str, str]]:
    names = cat.get("portable", [])
    if not isinstance(names, list) or any(not isinstance(n, str) or len(n) > 64 or not NAME_RE.fullmatch(n)
                                         or n.endswith("-") or "--" in n for n in names):
        raise ValueError("portable must list valid skill names")
    if len(set(names)) != len(names):
        raise ValueError("duplicate portable name")
    source = KIT / "portable"
    if set(names) != {p.name for p in source.glob("*") if p.is_dir()}:
        raise ValueError("portable/ source directories differ from catalog.yml")
    for path in PLUGIN_SKILLS.glob("*/SKILL.md"):
        if path.parent.name not in names and GENERATED in path.read_text(encoding="utf-8"):
            raise ValueError(f"unlisted generated skill: {path}")
    result = {}
    for name in sorted(names):
        if name in RESERVED_NAMES | REPOSITORY_SKILLS or (UNIVERSAL / name).exists():
            raise ValueError(f"conflicting or reserved skill: {name}")
        claude, codex = render_portable(name)
        path = PLUGIN_SKILLS / name / "SKILL.md"
        current = path.read_text(encoding="utf-8") if path.is_file() else ""
        if path.exists() and GENERATED not in current:
            raise ValueError(f"unmanaged plugin skill: {path}")
        if check_plugins and current != claude:
            raise ValueError(f"{path} missing or stale, regenerate with kit.py portable")
        for filename, text in portable_helpers(name).items():
            helper = path.with_name(filename)
            if not text.strip() or check_plugins and helper.read_text(encoding="utf-8") != text:
                raise ValueError(f"{helper} missing or stale, regenerate with kit.py portable")
        result[name] = claude, codex
    return result


def portable_paths(name: str) -> tuple[str, str]:
    return f"plugins/sekond-code/skills/{name}/SKILL.md", f".agents/skills/{name}/SKILL.md"


def check_codex_destination(repo: Path, names: set[str]) -> None:
    """Preflight every name before creating the first skill. Never replace an install."""
    if not repo.is_dir():
        raise ValueError(f"project directory missing: {repo}")
    base = repo / ".agents" / "skills"
    for path in (repo, base.parent, base):
        if path.is_symlink() or path.is_junction():
            raise ValueError(f"linked destination: {path}")
        if path.exists() and not path.is_dir():
            raise ValueError(f"expected a directory: {path}")
    if not base.exists():
        return
    for entry in base.iterdir():
        if entry.is_symlink() or entry.is_junction() or entry.name.casefold() in names:
            raise ValueError(f"existing or linked skill: {entry}")
        md = entry / "SKILL.md"
        if md.is_symlink():
            raise ValueError(f"linked skill: {md}")
        if md.is_file():
            meta, _, error = split_frontmatter(md.read_text(encoding="utf-8"))
            name = meta.get("name", entry.name)
            if error or not isinstance(name, str) or name.casefold() in names:
                raise ValueError(f"conflicting or unreadable skill: {md}")


def cmd_portable(output: Path, *, codex_only: bool) -> int:
    try:
        skills = portable_outputs(load_catalog(), check_plugins=codex_only)
        if codex_only:
            if cmd_catalog(check=True):
                return 1
            check_codex_destination(output, set(skills))
        else:
            output.mkdir(parents=True, exist_ok=False)
        for name, pair in skills.items():
            start = 1 if codex_only else 0
            for rel, text in zip(portable_paths(name)[start:], pair[start:]):
                path = output / rel
                path.parent.mkdir(parents=True)
                for filename, content in {"SKILL.md": text, **portable_helpers(name)}.items():
                    with path.with_name(filename).open("x", encoding="utf-8", newline="\n") as f:
                        f.write(content)
    except (ValueError, OSError, yaml.YAMLError) as e:
        print(f"ERROR   portable: {e}")
        return 1
    clients = "Codex" if codex_only else "both clients"
    print(f"Wrote {len(skills)} shared skills for {clients} under {output}")
    return 0


def _cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def render_catalog() -> str:
    cat = load_catalog()
    version = (KIT / "VERSION").read_text().strip()
    lines = [f"# Skill catalog", "",
             f"Generated by `kit.py catalog` from the tree and `catalog.yml`. Kit version {version}.",
             "Edit `catalog.yml` or the skills, not this file.", ""]

    for tier, root, title, reach in (
        ("universal", UNIVERSAL, "Skills for everywhere (plugin `sekond`)",
         "chat on the web, desktop and mobile, Cowork, Claude Code terminals and cloud sessions, through the "
         "account's `skill-kit` marketplace"),
        ("plugin", PLUGIN_SKILLS, "Claude Code skills (plugin `sekond-code`)",
         "the Claude account channel. Shared entries below also support local Codex installation"),
    ):
        skills = load_skills(root, tier)
        lines += [f"## {title}", "", f"Reach: {reach}.", ""]
        if not skills:
            lines += ["_None yet._", ""]
            continue
        lines += ["| Skill | Description | Lines | Files |", "|---|---|---:|---:|"]
        for s in skills:
            files = sum(1 for p in s.path.rglob("*") if p.is_file() and "__pycache__" not in p.parts
                        and not p.name.startswith("."))
            lines.append(f"| `{s.name}` | {_cell(s.description[:160])} | {s.body_lines} | {files} |")
        lines.append("")

    shared = portable_outputs(cat)
    if shared:
        lines += ["## Shared instructions", "",
                  "Both clients use the same rules. See [local setup](README.md#portable-skills).", "",
                  "| Skill | Claude Code | Codex | SHA-256 of both outputs |", "|---|---|---|---|"]
        for name, pair in shared.items():
            claude, codex = portable_paths(name)
            digest = hashlib.sha256("\0".join((*pair, *portable_helpers(name).values())).encode()).hexdigest()
            lines.append(f"| `{name}` | `{claude}` | `{codex}` | `{digest}` |")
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
    try:
        text = render_catalog()
    except (ValueError, OSError, yaml.YAMLError) as e:
        print(f"ERROR   catalog: {e}")
        return 1
    if check:
        current = CATALOG_MD.read_text(encoding="utf-8") if CATALOG_MD.exists() else ""
        if current != text:
            print("catalog.md is stale; run `python3 kit.py catalog`")
            return 1
        print("catalog.md is current")
        return 0
    CATALOG_MD.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote   {CATALOG_MD.relative_to(KIT)}")
    return 0


# --------------------------------------------------------------------------- status

PLUGINS_DEFAULT = Path.home() / ".claude" / "plugins"
SKILLS_DEFAULT = Path.home() / ".claude" / "skills"
# Skills from outside this kit that a ship-kit /build or its reviewer uses, and how to tell they are here.
BUILD_SKILLS = {"to-spec": "plugin mattpocock-skills, used while /build plans",
                "impeccable": "skill or plugin impeccable, used by the reviewer",
                "humanizer": "claude.ai account plugin humanizer, used by workers and the reviewer"}
ACCOUNT_MARKETPLACE = "skill-kit"                  # the name claude.ai gives the marketplace added from this repo
ON_CLAUDE_AI = "on claude.ai: Customize, Plugins, marketplace skill-kit"


def git_out(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=KIT, capture_output=True, text=True)


def installed_plugins(plugins: Path) -> dict[str, str]:
    """Plugin id -> version of what this terminal installed itself (`claude plugin install`), from Claude Code's
    own record; the user-scope install first. Malformed entries are skipped."""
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


def active_synced(name: str) -> Path | None:
    """Ask the installed client which synced generation is enabled."""
    try:
        rows = json.loads(subprocess.check_output(
            [str(Path.home() / ".local/bin/claude"), "plugin", "list", "--json"],
            cwd=Path.home(), stderr=subprocess.DEVNULL, timeout=15))
        chosen, = [Path(row["installPath"]) for row in rows
                   if row.get("id") == name + "@synced" and row.get("enabled") is True]
        return chosen
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        return None


def account_plugins(plugins: Path) -> tuple[dict[str, Path], set[str]] | None:
    """(name -> folder, names of unknown origin) of the plugins the claude.ai account syncs to this machine
    (plugins/synced/<account>/<id>/, with <id>.meta.json naming the marketplace). A kit plugin counts only from
    the marketplace `skill-kit`, so a same-named plugin from elsewhere is not taken for ours; one without a
    readable meta file is of unknown origin. None when no live account folder can be told (see live_account):
    then this terminal syncs no account plugins, or it is unclear which account is meant."""
    accounts = [p for p in sorted((plugins / "synced").glob("*")) if p.is_dir() and not p.name.startswith(".")]
    account = live_account(plugins / "synced", accounts)
    if account is None:
        return None
    found, unknown, candidates, copies = {}, set(), {}, {}
    for manifest in sorted(account.glob("*/.claude-plugin/plugin.json")):
        folder = manifest.parent.parent
        try:
            name = json.loads(manifest.read_text()).get("name")
        except (OSError, ValueError, AttributeError):
            continue
        if not isinstance(name, str) or not name:
            continue
        copies[name] = copies.get(name, 0) + 1
        try:
            meta = json.loads((folder.parent / f"{folder.name}.meta.json").read_text())
            origin = meta.get("marketplace_name") if isinstance(meta, dict) else None
        except (OSError, ValueError):
            origin = None
        if name in KIT_PLUGINS and origin is None:
            unknown.add(name)
        elif name not in KIT_PLUGINS or origin == ACCOUNT_MARKETPLACE:
            candidates.setdefault(name, []).append(folder)
    for name, folders in candidates.items():
        if copies[name] == 1:
            found[name] = folders[0]
        else:
            current = active_synced(name)
            if current in folders:
                found[name] = current
            else:
                unknown.add(name)
    return found, unknown - set(found)


def same_skill_file(rel: str, ours: bytes, theirs: bytes) -> bool:
    """claude.ai writes a SKILL.md's frontmatter out again in its own YAML layout, so those compare by meaning:
    the parsed frontmatter, and the body without trailing blanks. Every other file compares as bytes, with line
    endings made the same."""
    if not rel.endswith("SKILL.md"):
        return ours.replace(b"\r\n", b"\n") == theirs.replace(b"\r\n", b"\n")
    a, b = (split_frontmatter(x.replace(b"\r\n", b"\n").decode("utf-8", errors="replace")) for x in (ours, theirs))
    body = lambda t: [line.rstrip() for line in t.strip().splitlines()]
    return a[0] == b[0] and body(a[1]) == body(b[1])


def differs_from(ref: str, plugin: str, synced: Path) -> list[str] | None:
    """Skill files of `plugin` that differ between the synced copy and `ref` in the kit, or None when `ref`
    cannot be read."""
    tree = git_out("ls-tree", "-r", "-z", "--name-only", ref, f"plugins/{plugin}/skills/")
    if tree.returncode:
        return None
    want = {path.split(f"plugins/{plugin}/", 1)[1]: path for path in tree.stdout.split("\0") if path}
    have = {f.relative_to(synced).as_posix(): f for f in (synced / "skills").rglob("*")
            if f.is_file() and "__pycache__" not in f.parts}
    out = sorted(set(want) ^ set(have))
    for rel in sorted(set(want) & set(have)):
        ours = subprocess.run(["git", "show", f"{ref}:{want[rel]}"], cwd=KIT, capture_output=True).stdout
        if not same_skill_file(rel, ours, have[rel].read_bytes()):
            out.append(rel)
    return out


def status_lines(fetch: bool, plugins: Path, skills: Path, synced: Path) -> tuple[list[str], int]:
    """This machine's skill-kit state, one line each, and the exit code: 0 current, 1 something to do, 2 cannot
    tell. The account's `skill-kit` marketplace is the one channel: what it synced here is what chat, mobile,
    Cowork and cloud sessions get too. Nothing here blocks a build; /dev shows the lines (sekond/ship-kit#283)."""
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
    synced_here, own = account_plugins(plugins), installed_plugins(plugins)
    from_account, unknown = synced_here if synced_here is not None else (None, set())
    if from_account is None:
        lines.append(f"account plugins: none synced to this machine, or several account folders under "
                     f"{plugins / 'synced'} and no `.bucket-<folder>` marker naming one; this terminal must be signed "
                     "in with the claude.ai account (not a token) on a current Claude Code, then start a new session")
        code = max(code, 2)
    for name in KIT_PLUGINS if from_account is not None else ():
        twice = sorted(k for k in own if k.split("@")[0] == name)
        keep = f"; this terminal's own copy ({', '.join(twice)}) stays until the account's has arrived" if twice else ""
        if name in unknown:
            lines.append(f"plugin {name}: a synced copy is here, but its meta file does not say which marketplace "
                         f"it came from, so it cannot be compared{keep}")
            code = max(code, 2)
            continue
        if name not in from_account:
            lines.append(f"plugin {name}: not synced from the account to this machine; fix: {ON_CLAUDE_AI}, install "
                         f"{name}; it arrives with the next new session{keep}")
            code = max(code, 1)
            continue
        if twice:                                 # only now: the account's copy is here to take over
            lines.append(f"plugin {name}: also installed by this terminal ({', '.join(twice)}), which takes "
                         "precedence: the account's copy is not loaded here and its updates do not arrive; "
                         f"fix: {' && '.join('claude plugin uninstall ' + k for k in twice)}")
            code = max(code, 1)
        diff = differs_from(ref, name, from_account[name])
        if diff is None:
            lines.append(f"plugin {name}: synced from the account, but {ref} could not be read to compare")
            code = max(code, 2)
        elif diff:
            lines.append(f"plugin {name}: {len(diff)} file(s) differ from {ref} ({', '.join(diff[:3])}"
                         f"{', …' if len(diff) > 3 else ''}); fix: {ON_CLAUDE_AI}, Check for updates (or turn on "
                         "Sync automatically), then start a new session")
            code = max(code, 1)
        else:
            lines.append(f"plugin {name}: synced from the account and identical to {ref}")
    account = account_dir(synced) if synced.exists() else None
    if synced.exists() and account is None:
        lines.append(f"uploaded skills: not checked, {synced} holds several account folders and no marker names one")
        code = max(code, 2)
    ours = {s.name for s in all_skills()}
    uploads = sorted(p.name for p in account.iterdir() if p.is_dir() and p.name in ours) if account else []
    if uploads:
        lines.append(f"uploaded skills: {len(uploads)} still on the account beside the plugin ({', '.join(uploads)}); "
                     "fix: delete them on claude.ai (Customize, Skills) once the plugin's skills show up in a chat")
        code = max(code, 1)
    present = {
        "to-spec": any(k.startswith("mattpocock-skills@") for k in own),
        "impeccable": (skills / "impeccable" / "SKILL.md").is_file() or any(k.startswith("impeccable@") for k in own),
        "humanizer": "humanizer" in (from_account or {}) or any(k.startswith("humanizer@") for k in own),
    }
    unsure = from_account is None and not present["humanizer"]
    if unsure:
        del present["humanizer"]                  # an account plugin: unknown without the account's sync
    missing = [f"{n} ({BUILD_SKILLS[n]})" for n, ok in present.items() if not ok]
    if missing:
        lines.append(f"build skills: missing {'; '.join(missing)}. A build goes on without them: /build writes the "
                     "PRD by hand, the reviewer writes `design: not checked` or `copy: not checked`")
        code = max(code, 1)
    else:
        lines.append(f"build skills: {', '.join(present)} present" + ("; humanizer not checked" if unsure else ""))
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
    p = sub.add_parser("catalog"); p.add_argument("--check", action="store_true")
    portable = sub.add_parser("portable").add_mutually_exclusive_group(required=True)
    portable.add_argument("--output", type=Path, help="new staging directory")
    portable.add_argument("--codex-repo", type=Path, help="install Codex skills in an existing project")
    p = sub.add_parser("status"); p.add_argument("--no-fetch", action="store_true")
    p.add_argument("--plugins", type=Path, default=PLUGINS_DEFAULT)
    p.add_argument("--skills", type=Path, default=SKILLS_DEFAULT)
    p.add_argument("--synced", type=Path, default=SYNCED_DEFAULT)
    a = ap.parse_args(argv)
    if a.cmd == "lint":
        return cmd_lint(a.strict)
    if a.cmd == "catalog":
        return cmd_catalog(a.check)
    if a.cmd == "portable":
        return cmd_portable(a.output or a.codex_repo, codex_only=a.codex_repo is not None)
    if a.cmd == "status":
        return cmd_status(not a.no_fetch, a.plugins, a.skills, a.synced)
    return 2


if __name__ == "__main__":
    sys.exit(main())
