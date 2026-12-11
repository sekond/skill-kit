#!/usr/bin/env bash
# server-audit: scan the image of every running container with Trivy (read-only).
# Usage: scan-images.sh <outdir>
# Trivy runs as a pinned container; its vulnerability DB is cached in ~/.cache/trivy.
# Only HIGH and CRITICAL findings that have a fix are reported: the rest is noise for an update decision.
set -uo pipefail

out=${1:?usage: scan-images.sh <outdir>}
mkdir -p "$out/trivy" "$HOME/.cache/trivy"
# 0.76.2, released 2026-11-05. Pinned by digest so a re-pushed tag cannot slip in: the scanner gets the
# docker socket. Bump deliberately, to a release at least two weeks old.
TRIVY=aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb

summary="$out/trivy-summary.tsv"
printf 'image\tcritical\thigh\n' > "$summary"
for img in $(docker ps --format '{{.Image}}' | sort -u); do
  safe=$(tr '/:@' '___' <<<"$img")
  # The socket gives Trivy the full Docker API (":ro" would not limit that); this is why the image is pinned.
  docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$HOME/.cache/trivy:/root/.cache/trivy" \
    "$TRIVY" image --quiet --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed \
    --format json "$img" > "$out/trivy/$safe.json" 2> "$out/trivy/$safe.err"
  python3 -I - "$img" "$out/trivy/$safe.json" >> "$summary" <<'PY'
import json, sys
img, path = sys.argv[1], sys.argv[2]
try:
    data = json.load(open(path))
except Exception:
    print(f"{img}\tscan-failed\tscan-failed"); sys.exit()
c = h = 0
for r in data.get("Results") or []:
    for v in r.get("Vulnerabilities") or []:
        c += v.get("Severity") == "CRITICAL"; h += v.get("Severity") == "HIGH"
print(f"{img}\t{c}\t{h}")
PY
done
column -t -s $'\t' "$summary"
