---
name: server-audit
description: Read-only security audit of the Ubuntu Docker homeserver. Claude checks what is reachable (listeners, published ports, Tailscale Serve/Funnel), container risk (privileged, host network, docker.sock, floating tags), host updates and reboots, accounts and SSH, secret hygiene and build-unit isolation; the owner runs Lynis, the Trivy image scan and the CIS Docker Benchmark, which need sudo or the docker socket. Writes a dated report in ~/audits compared with the last one. Use when asked to audit, security-check or harden the server, or to see what is exposed.
allowed-tools: Bash(bash ${CLAUDE_SKILL_DIR}/scripts/collect.sh *)
argument-hint: "[quick]  (quick = owner skips Trivy and docker-bench)"
---

<!-- Docker-benchmark and Trivy steps follow the approach of
     mukul975/Anthropic-Cybersecurity-Skills (performing-docker-bench-security-assessment,
     scanning-docker-images-with-trivy), Apache-2.0; rewritten, remediation steps left out. See NOTICE. -->

# Server audit (read-only)

An audit **reports**. It never changes the server: no `ufw`, `sshd`, `daemon.json`, compose or package
changes, no container restarts, even when a fix looks obvious. Fixes go into the report as owner commands.

Claude cannot use sudo. The root-only checks (Lynis, `ufw status`, effective `sshd -T`) are one command the
owner runs; the rest runs as the owner's user, who is in the `docker` group.

Never print or copy a secret value into the report, a PR or chat: name the file and line only.

## 0. Set up

```bash
D=$HOME/audits/$(date +%F)-server-audit; mkdir -p "$D"
```

Read the newest earlier report, `ls ~/audits/*-server-audit.md`, and `~/audits/server-audit-accepted.md`
if it exists. Accepted findings are listed with the owner's reason and date; report them only if they changed.

## 1. Collect (about 10 s)

```bash
bash ${CLAUDE_SKILL_DIR}/scripts/collect.sh "$D"
```

Writes `exposure-*.txt`, `containers.tsv`, `host-updates.txt`, `access.txt`, `secrets.txt`,
`build-isolation.txt`. `SERVER_DIR` defaults to `~/server`.

## 2. Owner-run scans

Three scans give a container root-level access to the host or need sudo, so the **owner** runs them; Claude's
auto mode refuses to start them itself (correctly: do not work around that). Give the owner this block with
the paths filled in (absolute `${CLAUDE_SKILL_DIR}` and `$D`), then carry on with steps 3–4 and fold the results
in when they arrive. With `quick`, give only the first line.

```
sudo bash <skill dir>/scripts/root-checks.sh <D>     # Lynis, ufw status, sshd -T, sudoers, daemon.json
bash <skill dir>/scripts/scan-images.sh <D>           # Trivy, pinned by digest; gets the docker socket (full API)
bash <skill dir>/scripts/docker-bench.sh <D>          # CIS Docker Benchmark, built from a pinned upstream tag
```

The two scans take several minutes the first time (Trivy DB download, docker-bench image build).
`scan-images.sh` writes `trivy-summary.tsv` and `trivy/*.json` (HIGH/CRITICAL with a fix only; read the JSON
for package names and fixed versions of the worst images). `docker-bench.sh` writes `docker-bench.txt`.
Until a result is there, its report section says "pending", never "passed".

## 3. Sidecar and exposure follow-up

For every public Funnel in `exposure-tailscale.txt`, name what it serves (port → container → project) and
whether it is meant to be public; check memory for end dates of public demos. For every `ALL` listener, name
its process (`ss -ltnup` shows only your own; host-networked containers such as Home Assistant own the rest).

## 4. Judge

Rank each finding **High / Medium / Low / Info**. Judge against this host, not a generic server:

- Exposure is the first question. A service on **ALL** interfaces or behind a **Funnel** is reachable from
  outside the tailnet (Funnel: from the internet). Docker-published ports bypass UFW; a port on `0.0.0.0` is
  only safe if UFW (root checks) or the Hyper-V NAT stops it. Tailnet-only is the intended default.
- `docker.sock` in a container, `privileged`, `network=host` and `pid=host` are root on the host if that
  container is compromised. Weigh them by exposure: host networking for Home Assistant on the tailnet is
  Medium; anything Funnel-reachable with the socket is High.
- Floating tags (`latest`, `main`, `stable`) are Low on their own: they are how updates arrive here. They
  matter when combined with a High CVE count.
- Trivy: CRITICAL with a fix in an exposed service is High; otherwise group by image and say "pull + up -d"
  when a newer image is published.
- docker-bench `[WARN]`s: keep the ones that apply to a single-owner homeserver (`live-restore`, seccomp or
  AppArmor off, host network, root in an exposed container). Accept the multi-tenant items (user namespaces,
  authz plugin, remote logging, content trust, SELinux, resource limits, read-only rootfs) as one Info line.
  Never suggest `no-new-privileges` daemon-wide: it breaks s6-based images (linuxserver.io). Its "Score" is
  PASS minus WARN and means nothing here.
- A browser container (`chromium`, `SECCOMP-OFF` in `containers.tsv`) that visits external sites is judged
  by its browser CVEs, not by its exposure: malicious web content is the attack path.
- A failed Trivy scan (`scan-failed`) is Info with its `.err` reason, never a pass.
- Lynis: report the hardening index and its warnings; summarise suggestions by theme, not one by one.
- Build isolation: any `MISSING` line is High, since autonomous builds rely on it.

Verify a surprising finding before reporting it (look at the compose file or `docker inspect`), and
say when something could not be checked.

## 5. Report

Write `~/audits/<date>-server-audit.md`:

1. **Verdict**: 2–3 sentences: overall state, the one thing to fix first.
2. **Changes since the last audit**: new, fixed, worse. First audit: say so.
3. **Findings** table: severity, area, finding, evidence (file in `$D`), fix.
4. **What is fine**: one line per area checked with nothing to report.
5. **Not checked**: anything skipped or pending (root checks, `quick`).
6. **Owner commands**: numbered, complete commands, who runs each. Fixes that restart services or change
   SSH/firewall say so, and SSH/firewall changes say "keep a second session open".

In chat give the verdict, the High findings and the owner commands; link the report path. Offer to record
findings the owner accepts in `~/audits/server-audit-accepted.md` (finding, reason, date).

Raw outputs stay in `$D`; they can hold hostnames and internal addresses, so they are never committed.
