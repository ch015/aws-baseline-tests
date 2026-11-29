#!/bin/sh
# Prove the B1 Checkov baseline runs with no network (review m-11).
#
# Usage: scripts/offline-checkov.sh <path to a Linux uv binary>
#
# Step 1 (network on) installs the locked dependencies with the checkov extra and the
# pinned OPA into the repository's .work/ and .tools/. Step 2 runs the Checkov test and
# the B1 experiment in a container started with `--network none`, after checking that
# an outbound connection really fails there.
set -eu

IMAGE="python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64"
UV_BIN="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
REPO="$(pwd)"

run() {
  docker run --rm "$@" \
    -v "$REPO:/w" -w /w -v "$UV_BIN:/usr/local/bin/uv:ro" \
    -e UV_CACHE_DIR=/w/.work/uv-cache -e UV_PROJECT_ENVIRONMENT=/w/.work/venv-linux \
    -e UV_PYTHON_PREFERENCE=only-system -e UV_PYTHON=/usr/local/bin/python3.12 \
    "$IMAGE" sh -c "$CMD"
}

CMD='uv sync --frozen --extra checkov && uv run abt tools fetch'
run

CMD='
set -e
if uv run --offline python -c "import socket; socket.create_connection((\"1.1.1.1\", 443), timeout=3)" 2>/dev/null; then
  echo "network is reachable; refusing to call this an offline run" >&2; exit 1
fi
echo "no network: outbound connection failed as expected"
uv run --offline pytest -m checkov -q
uv run --offline abt run experiments/v0.1-static.yaml --with-checkov | sed -n "/^## Accuracy on the common/,/^## Accuracy per tool/p"
'
run --network none
