#!/usr/bin/env bash
# server-audit: CIS Docker Benchmark via docker/docker-bench-security (audit only, changes nothing).
# Usage: docker-bench.sh <outdir>
# The Docker Hub image is from 2019, so the image is built from the upstream repo at a pinned release tag.
# The container needs host namespaces and read-only views of /etc, /var/lib and the docker socket to inspect the
# daemon: that is root-equivalent, which is why the source is pinned. Never run the repo's remediation advice blindly.
set -uo pipefail

out=${1:?usage: docker-bench.sh <outdir>}
mkdir -p "$out"
TAG=v1.6.1   # 2023-12-20, latest release; CIS Docker Benchmark 1.6.0
IMG=server-audit/docker-bench:$TAG

if ! docker image inspect "$IMG" >/dev/null 2>&1; then
  docker build -q -t "$IMG" "https://github.com/docker/docker-bench-security.git#$TAG" >/dev/null || {
    echo "docker-bench: build failed"; exit 1; }
fi

# --mount (unlike -v) fails on a missing source instead of creating it as a root-owned directory on the host.
mounts=()
for p in /etc /lib/systemd/system /usr/lib/systemd /var/lib /usr/bin/containerd /usr/bin/runc /usr/sbin/runc; do
  [[ -e $p ]] && mounts+=(--mount "type=bind,source=$p,target=$p,readonly")
done
# The socket mount is not read-only in any useful sense: whoever holds it has the full Docker API.
mounts+=(--mount type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock)

docker run --rm --net host --pid host --userns host --cap-add audit_control \
  -e DOCKER_CONTENT_TRUST="${DOCKER_CONTENT_TRUST:-0}" "${mounts[@]}" \
  --label server-audit=docker-bench "$IMG" -b 2>&1 | sed 's/\x1b\[[0-9;]*m//g' > "$out/docker-bench.txt"

grep -E '^\[(WARN|PASS|NOTE)\] [0-9]' "$out/docker-bench.txt" | awk '{print $1}' | sort | uniq -c
echo "checks with warnings (affected containers in docker-bench.txt):"
grep -E '^\[WARN\] [0-9]+\.[0-9]+ ' "$out/docker-bench.txt" | sed -E 's/^\[WARN\] ([0-9.]+) +- (.{0,80}).*/  \1 \2/' | sort -uV
