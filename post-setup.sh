#!/usr/bin/env bash
# Shell equivalent of the two manual steps setup.sh prints at the end:
#   /plugin → Marketplaces → sekond-skills → Enable auto-update
#   /skills → confirm the universal skills appear under "claude.ai sync"
# Usage: bash post-setup.sh [--dry-run]
set -euo pipefail

MARKETPLACE="sekond-skills"
SETTINGS="$HOME/.claude/settings.json"
SYNCED="$HOME/.claude/skills/synced"
DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1

command -v jq >/dev/null || { echo "jq is required"; exit 1; }
[[ -f "$SETTINGS" ]] || { echo "$SETTINGS not found"; exit 1; }
jq -e --arg m "$MARKETPLACE" '.extraKnownMarketplaces[$m]' "$SETTINGS" >/dev/null \
  || { echo "$MARKETPLACE is not in $SETTINGS; run setup.sh first"; exit 1; }

echo "==> Auto-update for $MARKETPLACE"
current=$(jq -r --arg m "$MARKETPLACE" '.extraKnownMarketplaces[$m].autoUpdate // false' "$SETTINGS")
if [[ "$current" == "true" ]]; then
  echo "    already on"
elif (( DRY )); then
  echo "    [dry] set extraKnownMarketplaces.$MARKETPLACE.autoUpdate = true in $SETTINGS"
else
  cp "$SETTINGS" "$SETTINGS.bak-$(date +%Y%m%d-%H%M%S)"
  tmp=$(mktemp)
  jq --arg m "$MARKETPLACE" '.extraKnownMarketplaces[$m].autoUpdate = true' "$SETTINGS" > "$tmp" && mv "$tmp" "$SETTINGS"
  echo "    on (previous file backed up next to settings.json)"
fi

echo "==> Skills synced from claude.ai (what /skills shows under \"claude.ai sync\")"
dir=$(find "$SYNCED" -mindepth 1 -maxdepth 1 -type d ! -name '.*' 2>/dev/null | head -1)
if [[ -n "$dir" && -f "$dir/manifest.json" ]]; then base="$dir"; else base="$SYNCED"; fi
find "$base" -mindepth 1 -maxdepth 1 -type d ! -name '.*' -printf '    %f\n' | sort

echo "==> Kit plugin"
claude plugin list 2>/dev/null | grep -A3 "sekond-code@" | sed 's/^/    /'
