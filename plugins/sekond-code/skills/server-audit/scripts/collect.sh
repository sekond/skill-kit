#!/usr/bin/env bash
# server-audit: read-only facts about the host, as the owner (no sudo). Changes nothing.
# Usage: collect.sh <outdir>
# Writes one file per section into <outdir>; prints a short summary. Never prints secret values.
set -uo pipefail

out=${1:?usage: collect.sh <outdir>}
mkdir -p "$out"
cd "$out" || exit 1
have() { command -v "$1" >/dev/null 2>&1; }
SERVER_DIR=${SERVER_DIR:-$HOME/server}

# 1. Exposure ---------------------------------------------------------------
{
  echo "# Listening sockets: scope = all (every interface) | tailnet | loopback"
  ss -Hltnu 2>/dev/null | awk '{print $1, $5}' | sort -u | while read -r proto addr; do
    case "$addr" in
      127.*|\[::1\]*|*%lo:*) scope=loopback ;;
      100.*|\[fd7a:115c:a1e0:*|*%tailscale0:*) scope=tailnet ;;
      0.0.0.0:*|\*:*|\[::\]:*) scope=ALL ;;
      *) scope=other ;;
    esac
    printf '%-8s %-5s %s\n' "$scope" "$proto" "$addr"
  done | sort
} > exposure-listeners.txt

docker ps --format '{{.Names}}\t{{.Ports}}' > exposure-docker-ports.tsv 2>&1
{
  echo "## host node"
  if have tailscale; then tailscale serve status 2>&1; else echo "tailscale not installed"; fi
  # Sidecar nodes: containers running their own tailscaled can serve and funnel on their own.
  for c in $(docker ps --format '{{.Names}} {{.Image}}' | awk '$2 ~ /(^|\/)tailscale(:|@|$)/ {print $1}'); do
    echo; echo "## container node: $c"
    docker exec "$c" sh -c 'for s in "${TS_SOCKET:-}" /tmp/tailscaled.sock /var/run/tailscale/tailscaled.sock; do
        [ -S "$s" ] && exec tailscale --socket="$s" serve status; done; echo "no tailscaled socket found"' 2>&1
  done
} > exposure-tailscale.txt

# 2. Containers ---------------------------------------------------------------
{
  printf 'name\timage\tpinned\tprivileged\tnetwork\tpid\tuser\tcap_add\tdocker_sock\tro_rootfs\tno_new_priv\n'
  for id in $(docker ps -q); do
    docker inspect --format '{{.Name}}	{{.Config.Image}}	{{.HostConfig.Privileged}}	{{.HostConfig.NetworkMode}}	{{.HostConfig.PidMode}}	{{.Config.User}}	{{join .HostConfig.CapAdd ","}}	{{range .Mounts}}{{.Source}} {{end}}	{{.HostConfig.ReadonlyRootfs}}	{{json .HostConfig.SecurityOpt}}' "$id" |
    awk -F'\t' 'BEGIN{OFS="\t"} {
      img=$2
      if (img ~ /@sha256:/) pinned = "digest"
      else if (img !~ /[\/:]/) pinned = "local-build"
      else if (img ~ /:(latest|main|stable|release)$/ || img !~ /:[^\/]+$/) pinned = "floating"
      else pinned = "tag"
      sock = ($8 ~ /docker\.sock/) ? "YES" : "-";
      nnp = ($10 ~ /no-new-privileges/) ? "yes" : "-";
      if ($10 ~ /seccomp[=:]unconfined/) nnp = nnp ",SECCOMP-OFF";
      if ($10 ~ /apparmor[=:]unconfined/) nnp = nnp ",APPARMOR-OFF";
      user = ($6 == "") ? "root(default)" : $6;
      sub(/^\//, "", $1);
      print $1, img, pinned, $3, $4, ($5==""?"-":$5), user, ($7==""?"-":$7), sock, $9, nnp }'
  done
} > containers.tsv

# 3. Host updates and reboot -------------------------------------------------------
{
  echo "kernel running: $(uname -r)"
  echo "kernel newest installed: $(ls /boot/vmlinuz-* 2>/dev/null | sed 's#.*/vmlinuz-##' | sort -V | tail -1)"
  if [[ -f /var/run/reboot-required ]]; then
    echo "reboot required: YES ($(tr '\n' ' ' < /var/run/reboot-required.pkgs 2>/dev/null))"
  else
    echo "reboot required: no"
  fi
  echo "upgradable packages: $(apt list --upgradable 2>/dev/null | grep -c upgradable)"
  echo "security upgradable: $(apt list --upgradable 2>/dev/null | grep -c -- '-security')"
  echo
  systemctl list-timers --all --no-pager apt-daily-upgrade.timer homeserver-reboot-if-required.timer 2>&1
  echo
  echo "unattended-upgrades last runs:"
  journalctl -u apt-daily-upgrade.service --since -14d --no-pager -o short-iso 2>/dev/null | grep -E 'Finished|Failed|error' | tail -5
  echo
  echo "failed system units:"; systemctl --failed --no-pager --plain --no-legend 2>&1
  echo "failed user units:";   systemctl --user --failed --no-pager --plain --no-legend 2>&1
} > host-updates.txt

# 4. Accounts and access -----------------------------------------------------------
{
  echo "login shells:"; getent passwd | awk -F: '$7 !~ /(nologin|false|sync)$/ {print "  " $1 " uid=" $3 " shell=" $7}'
  echo "sudo group: $(getent group sudo | cut -d: -f4)"
  echo "admin group: $(getent group admin | cut -d: -f4)"
  echo "docker group (root-equivalent): $(getent group docker | cut -d: -f4)"
  echo
  echo "sshd settings readable without root (sshd -T needs root, see root-checks):"
  grep -hiE '^\s*(PermitRootLogin|PasswordAuthentication|KbdInteractiveAuthentication|PubkeyAuthentication|AllowUsers|AllowGroups|ListenAddress|Port)\b' \
    /etc/ssh/sshd_config /etc/ssh/sshd_config.d/*.conf 2>/dev/null | sed 's/^/  /'
  echo
  echo "~/.ssh:"; stat -c '  %a %n' "$HOME/.ssh" "$HOME"/.ssh/* 2>/dev/null
  echo "  authorized_keys entries: $(grep -cvE '^\s*(#|$)' "$HOME/.ssh/authorized_keys" 2>/dev/null || echo 0)"
} > access.txt

# 5. Secrets hygiene (locations only) ---------------------------------------------------
# Scope: $SERVER_DIR plus the folder of every running compose project that lives elsewhere.
mapfile -t secret_dirs < <({ echo "$SERVER_DIR"
  docker ps --format '{{.Label "com.docker.compose.project.working_dir"}}' 2>/dev/null; } |
  awk -v s="$SERVER_DIR" 'NF && ($0 == s || index($0, s "/") != 1)' | sort -u)
SECRET_RE='(AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{20,}|xox[abp]-|(PASSWORD|SECRET|TOKEN|API_KEY)[A-Z_]*\s*[:=]\s*["'"'"']?[^"'"'"'$ {<]{8,})'
{
  echo "scope: ${secret_dirs[*]}"
  echo
  echo ".env files (mode should be 600):"
  find "${secret_dirs[@]}" -maxdepth 3 -name '.env' -printf '  %m %p\n' 2>/dev/null | sort -u
  echo
  echo "files readable by everyone and named like a secret:"
  find "${secret_dirs[@]}" -maxdepth 3 -type f -perm -o+r \( -iname '*secret*' -o -iname '*token*' -o -iname '*.key' -o -iname '*.pem' -o -iname '*password*' \) \
    -not -path '*/node_modules/*' -printf '  %m %p\n' 2>/dev/null | sort -u
  echo
  echo "tracked files that look like they hold a secret (file:line, value hidden):"
  for top in $(for d in "${secret_dirs[@]}"; do git -C "$d" rev-parse --show-toplevel 2>/dev/null; done | sort -u); do
    git -C "$top" grep -nIE "$SECRET_RE" -- . ':!*.example' ':!*.md' 2>/dev/null |
      grep -vE 'getenv|environ|\$\(|\$\{|<[A-Za-z_]+>|changeme|example' | cut -d: -f1,2 | sed "s#^#  $top/#"
  done
} > secrets.txt

# 6. Build isolation ---------------------------------------------------------------
{
  unit=$(systemctl cat claude-build-serial@.service 2>/dev/null)
  if [[ -z "$unit" ]]; then
    echo "claude-build-serial@.service: not installed"
  else
    for want in 'NoNewPrivileges=yes' 'PrivateTmp=yes' 'PrivatePIDs=yes' \
                'InaccessiblePaths=/run/docker.sock' "InaccessiblePaths=$SERVER_DIR" \
                'InaccessiblePaths=/run/user/' 'InaccessiblePaths=-/home/[^/]*/.ssh'; do
      if grep -qE "^${want}" <<<"$unit"; then echo "ok       $want"; else echo "MISSING  $want"; fi
    done
    echo "active build units: $(systemctl list-units --state=active --no-legend --plain 'claude-build-serial@*' | awk '{print $1}' | tr '\n' ' ')"
  fi
} > build-isolation.txt

# Summary -----------------------------------------------------------------------
echo "collect.sh wrote $(ls | wc -l) files to $out"
echo "  listeners on ALL interfaces: $(grep -c '^ALL' exposure-listeners.txt)"
echo "  public funnels: $(grep '(Funnel on)' exposure-tailscale.txt | sort -u | tr '\n' ' ')"
echo "  containers privileged/host-net/docker.sock: $(awk -F'\t' 'NR>1 && ($4=="true"||$5=="host"||$9=="YES")' containers.tsv | wc -l)"
echo "  $(grep '^reboot required' host-updates.txt)"
echo "  build isolation missing: $(grep -c '^MISSING' build-isolation.txt)"
