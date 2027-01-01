#!/usr/bin/env bash
# drs-downloader — updater
#
# Compares the newest version of the program on GitHub with the one inside the
# running container, and rebuilds + restarts only if it has changed.
#
# From repo root:   bash drs-downloader/update.sh
# From service dir: bash update.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== drs-downloader — update check ==="

source ./common.sh

if [[ ! -f .env ]]; then
    echo "ERROR: not installed yet. Run install.sh first." >&2
    exit 1
fi

SHA="$(remote_sha)"
if [[ -z "$SHA" ]]; then
    echo "ERROR: could not ask GitHub for the newest version (is git installed?)." >&2
    exit 1
fi

if is_running && [[ "$(docker exec "$CONTAINER" cat /app/commit 2>/dev/null || true)" == "$SHA" ]]; then
    echo "Already the newest version — nothing to do."
    exit 0
fi

echo "Building the new version ($SHA) ..."
docker compose build --pull --build-arg DRS_SHA="$SHA"
may_stop || exit 1
docker compose up -d
wait_ready
echo "Update complete."
