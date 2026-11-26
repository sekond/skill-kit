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
# account's updates would never arrive here: it goes once the account's copy of that plugin is on this
# machine, and the terminal's sekond-skills marketplace goes once no plugin of it is left. "The
# account's copy" is what kit.py status counts too: in the live account folder (the one the
# .bucket-<folder> marker names, else the only one), a plugin.json of that name whose
# <folder>.meta.json names the marketplace skill-kit.
live_account() {   # kit.py's live_account: with markers, the one existing folder they name; without, the only folder
  local root="$HOME/.claude/plugins/synced" d m found=() markers=() marked=()
  for d in "$root"/*/; do [[ -d "$d" ]] && found+=("${d%/}"); done
  for m in "$root"/.bucket-*; do [[ -f "$m" ]] && markers+=("${m##*/.bucket-}"); done
  if (( ${#markers[@]} == 0 )); then
    (( ${#found[@]} == 1 )) && echo "${found[0]}"
    return 0
  fi
  for d in "${found[@]}"; do for m in "${markers[@]}"; do [[ "${d##*/}" == "$m" ]] && marked+=("$d"); done; done
  (( ${#marked[@]} == 1 )) && echo "${marked[0]}"
  return 0
}
account_copy() {
  local acct m
  acct="$(live_account)"
  [[ -n "$acct" ]] || return 1
  for m in "$acct"/*/.claude-plugin/plugin.json; do
    [[ -f "$m" ]] && grep -qsE '"name"[[:space:]]*:[[:space:]]*"'"$1"'"' "$m" || continue
    grep -qsE '"marketplace_name"[[:space:]]*:[[:space:]]*"skill-kit"' "$(dirname "$(dirname "$m")").meta.json" && return 0
  done
  return 1
}
listed() { claude plugin list 2>/dev/null || true; }
for plugin in sekond sekond-code; do
  if ! grep -qF -- "$plugin@sekond-skills" <<<"$(listed)"; then
    ok "no terminal-installed copy of $plugin"
  elif account_copy "$plugin"; then
    run "claude plugin uninstall $plugin@sekond-skills || true"
  else
    warn "the account has not synced $plugin to this machine, so the terminal-installed copy stays (sign in with the claude.ai account, start a session, run setup.sh again)"
  fi
done
# Read whole, then search (a pipe into grep -q under pipefail can read false), and only from a plugin list that
# worked: a failing list would look like no plugin left.
if plugins="$(claude plugin list 2>/dev/null)" && grep -qF "sekond-skills" <<<"$(claude plugin marketplace list 2>/dev/null || true)" \
   && ! grep -qF "@sekond-skills" <<<"$plugins"; then
  run "claude plugin marketplace remove sekond-skills || true"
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
