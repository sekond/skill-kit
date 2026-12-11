#!/usr/bin/env bash
# server-audit: the checks that need root. The OWNER runs this; Claude cannot sudo.
# Usage: sudo bash root-checks.sh <outdir>
# Read-only apart from installing lynis if it is missing. Output files are handed to the owner (chown).
set -uo pipefail

[[ $EUID -eq 0 ]] || { echo "run with sudo" >&2; exit 1; }
out=${1:?usage: sudo bash root-checks.sh <outdir>}
owner=${SUDO_USER:-root}
mkdir -p "$out"

command -v lynis >/dev/null || apt-get install -y -qq lynis >/dev/null
lynis audit system --quiet --no-colors --logfile "$out/lynis.log" --report-file "$out/lynis-report.dat" >/dev/null 2>&1

{
  echo "== ufw";        ufw status verbose 2>&1
  echo; echo "== sshd -T (effective)"
  sshd -T 2>/dev/null | grep -iE '^(port|listenaddress|permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|allowusers|allowgroups|x11forwarding|maxauthtries) '
  echo; echo "== sudoers NOPASSWD entries (location only)"
  grep -rlE 'NOPASSWD' /etc/sudoers /etc/sudoers.d 2>/dev/null
  echo; echo "== unattended-upgrades log (last run)"
  tail -n 15 /var/log/unattended-upgrades/unattended-upgrades.log 2>/dev/null
  echo; echo "== docker daemon.json"; cat /etc/docker/daemon.json 2>/dev/null || echo "(none)"
} > "$out/root-checks.txt"

chown -R "$owner": "$out"
echo "lynis hardening index: $(grep -m1 '^hardening_index=' "$out/lynis-report.dat" | cut -d= -f2)"
echo "lynis warnings: $(grep -c '^warning\[\]=' "$out/lynis-report.dat")  suggestions: $(grep -c '^suggestion\[\]=' "$out/lynis-report.dat")"
echo "done: $out"
