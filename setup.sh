#!/usr/bin/env bash
# skill-kit setup for one terminal machine (Ubuntu server, PC 1, PC 2).
#
#   bash setup.sh            full setup: clone/update kit, tests, remove a terminal-installed
#                            plugin copy, back up stale personal skills, run kit.py status
#   bash setup.sh --dry-run  show what it would do, change nothing
#
# Safe to re-run. Never deletes: stale skills move to ~/.claude/skills-backup/<date>/.
set -euo pipefail

DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1
KIT_DIR="${SKILL_KIT_DIR:-$HOME/skill-kit}"
REPO="sekond/skill-kit"
SKILLS="$HOME/.claude/skills"
CMDS="$HOME/.claude/commands"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$HOME/.claude/skills-backup/$STAMP"
# Local skills that must stay in ~/.claude/skills: they find their scripts or hooks there.
KEEP_LOCAL=" impeccable video-lens video-lens-gallery "

say()  { printf '\n\033[1;33m==> %s\033[0m\n' "$*"; }
ok()   { printf '    \033[32mok\033[0m  %s\n' "$*"; }
warn() { printf '    \033[31m!!\033[0m  %s\n' "$*"; }
# shellcheck disable=SC2294  # commands are passed as single quoted strings on purpose
run()  { if (( DRY )); then echo "    [dry] $*"; else eval "$@"; fi; }

say "1/7 Prerequisites"
command -v claude >/dev/null || { warn "claude CLI not found. Install: curl -fsSL https://claude.ai/install.sh | bash"; exit 1; }
ver="$(claude --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
python3 - "$ver" <<'PY' || { warn "Claude Code $ver is older than 2.1.273 (no account-skill sync). Run: claude update"; exit 1; }
import sys; v = tuple(map(int, sys.argv[1].split(".")))
sys.exit(0 if v >= (2, 1, 273) else 1)
PY
ok "Claude Code $ver"
for v in ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN; do
  [[ -n "${!v:-}" ]] && warn "$v is set: this terminal uses it instead of your claude.ai login, so account skills will NOT sync. Unset it in your shell profile."
done
python3 -c "import yaml" 2>/dev/null || run "python3 -m pip install --user --break-system-packages -q pyyaml pytest"
ok "python3 + PyYAML"

say "2/7 Kit checkout at $KIT_DIR"
if [[ -d "$KIT_DIR/.git" ]]; then
  run "git -C '$KIT_DIR' pull --ff-only -q"
else
  if git ls-remote "git@github.com:$REPO.git" >/dev/null 2>&1; then url="git@github.com:$REPO.git"
  else url="https://github.com/$REPO.git"; fi
  run "git clone -q '$url' '$KIT_DIR'"
fi
ok "$(git -C "$KIT_DIR" log -1 --format='%h %s' 2>/dev/null || echo 'cloned')"

say "3/7 Tests and lint"
if (( ! DRY )); then
  (cd "$KIT_DIR" && python3 -m pytest -q | tail -1 && python3 kit.py lint | tail -1)
fi

say "4/7 The account delivers the plugins: no terminal install"
# The claude.ai account has the skill-kit marketplace added and syncs both plugins to every signed-in
# terminal. A copy this terminal installed itself takes precedence over the account's, so the
# account's updates would never arrive here: it goes, with the terminal's marketplace registration,
# once the account's copy is on this machine. "The account's copy" means what kit.py status counts:
# a synced plugin.json named sekond-code whose <folder>.meta.json names the marketplace skill-kit.
account_copy() {
  local m dir
  for m in "$HOME"/.claude/plugins/synced/*/*/.claude-plugin/plugin.json; do
    [[ -f "$m" ]] || continue
    grep -qsE '"name"[[:space:]]*:[[:space:]]*"'"$1"'"' "$m" || continue
    dir="$(dirname "$(dirname "$m")")"
    grep -qsE '"marketplace_name"[[:space:]]*:[[:space:]]*"skill-kit"' "$dir.meta.json" && return 0
  done
  return 1
}
if ! claude plugin list 2>/dev/null | grep -q "sekond-code@sekond-skills"; then
  ok "no terminal-installed copy of sekond-code"
elif account_copy sekond-code; then
  run "claude plugin uninstall sekond-code@sekond-skills"
  run "claude plugin marketplace remove sekond-skills"
else
  warn "the account has not synced sekond-code to this machine, so the terminal-installed copy stays (sign in with the claude.ai account, start a session, run setup.sh again)"
fi

say "5/7 Stale personal skills and commands"
# Everything that is not the synced folder or the trash is a local copy that can shadow
# the account version. Move it aside, never delete.
moved=0
if [[ -d "$SKILLS" ]]; then
  for d in "$SKILLS"/*/; do
    [[ -d "$d" ]] || continue
    n="$(basename "$d")"
    [[ "$n" == "synced" || "$n" == .* ]] && continue
    if [[ "$KEEP_LOCAL" == *" $n "* ]]; then ok "skills/$n stays (KEEP_LOCAL)"; continue; fi
    run "mkdir -p '$BACKUP' && mv '${d%/}' '$BACKUP/'"  # no trailing slash: Git Bash refuses to move a junction as 'name/'
    warn "skills/$n → $BACKUP/ (import it into the kit if you still want it)"
    moved=1
  done
fi
if [[ -d "$CMDS" ]] && compgen -G "$CMDS/*.md" >/dev/null; then
  run "mkdir -p '$BACKUP/commands' && mv '$CMDS'/*.md '$BACKUP/commands/'"
  warn "$CMDS/*.md → $BACKUP/commands/"
  moved=1
fi
(( moved )) || ok "no stale local copies"

say "6/7 Trigger the account sync"
if (( ! DRY )); then
  CLAUDE_CODE_SYNC_SKILLS=1 claude -p "Reply with the single word: synced" >/dev/null 2>&1 \
    && ok "sync run finished" || warn "sync run failed; are you logged in? run: claude, then /login"
fi

say "7/7 Is this machine on the current kit?"
if (( ! DRY )); then
  (cd "$KIT_DIR" && python3 kit.py status) && ok "kit, account and this machine agree" \
    || warn "see the lines above: each names its fix"
fi

say "Done. In a Claude Code session on THIS machine:"
cat <<'TXT'
    /skills            → the kit's skills appear as sekond:<name> and sekond-code:<name>
    /plugin → Stats    → skill usage + context cost
TXT
