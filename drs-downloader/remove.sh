#!/usr/bin/env bash
# drs-downloader — remover
#
# Removes the container, its network and its image. Your recordings and the
# settings in .env stay, so install.sh brings everything back as it was.
#
# From repo root:   bash drs-downloader/remove.sh
# From service dir: bash remove.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== drs-downloader — remove ==="

source ./common.sh

may_stop || exit 1

FOLDER="$(saved_setting DRS_FOLDER)"
# The compose file insists on a folder, which doesn't matter for removing
DRS_FOLDER="${FOLDER:-/unused}" docker compose down --rmi all

echo ""
echo "Done. Container and image are gone."
if [[ -n "$FOLDER" ]]; then
    echo "Kept: your recordings and followed shows in $FOLDER"
    echo "      the settings in $SCRIPT_DIR/.env and the login for the share in $SCRIPT_DIR/share"
    echo "Delete those by hand if you don't need them any more."
fi
