#!/usr/bin/env bash
# drs-downloader — installer
#
# From repo root:   bash drs-downloader/install.sh
# From service dir: bash install.sh
#
# Asks for the recordings folder, for who may open the page and for a Windows
# share to copy to, and keeps the answers in .env (the login in share/login). Run it again to change them. Non-interactive installs can set
# DRS_FOLDER, DRS_ALLOW, DRS_PORT and DRS_SHARE instead. A login for the share is
# then taken from DRS_SHARE_USER, DRS_SHARE_PASSWORD and DRS_SHARE_DOMAIN.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== drs-downloader — install ==="

# ── Prerequisites ──────────────────────────────────────────────────────────────
source ./common.sh

# ── Configuration: recordings folder ───────────────────────────────────────────
# Default: DRS_FOLDER env var > existing .env value > ~/drs-recordings
FOLDER="${DRS_FOLDER:-$(saved_setting DRS_FOLDER)}"
FOLDER="${FOLDER:-$HOME/drs-recordings}"
if [[ -t 0 ]]; then
    read -r -p "Folder for the recordings [$FOLDER]: " answer
    FOLDER="${answer:-$FOLDER}"
else
    echo "No TTY — using folder $FOLDER (override with DRS_FOLDER=...)."
fi
[[ "$FOLDER" == "~" || "$FOLDER" == "~/"* ]] && FOLDER="$HOME${FOLDER:1}"
if [[ "$FOLDER" != /* || "$FOLDER" == *[\$\#\'\"\\]* ]]; then
    echo "ERROR: '$FOLDER' must be a full path, without \$ # \\ or quotes." >&2
    exit 1
fi

# ── Configuration: who may open the page ───────────────────────────────────────
# Default: DRS_ALLOW env var > existing .env value > this LAN + this host's Docker networks
ALLOW="${DRS_ALLOW:-$(saved_setting DRS_ALLOW)}"
if [[ -z "$ALLOW" ]]; then
    DEFAULT_IF="$(ip route show default 2>/dev/null | awk '{for (i=1;i<NF;i++) if ($i=="dev") {print $(i+1); exit}}' || true)"
    LAN="$(ip -o -f inet route show dev "${DEFAULT_IF:-eth0}" scope link 2>/dev/null | awk '{print $1; exit}' || true)"
    if [[ -z "$LAN" ]]; then    # no "ip" command here: take the network around this host's own address
        LAN="$( (hostname -I || ipconfig getifaddr en0) 2>/dev/null | awk '{split($1, a, "."); print a[1] "." a[2] "." a[3] ".0/24"; exit}' || true)"
        [[ "$LAN" =~ ^(10|172|192\.168)\. ]] || LAN=""
    fi
    ALLOW="${LAN:+$LAN,}172.16.0.0/12"
    [[ -n "$LAN" ]] || echo "NOTE: this machine's home network was not found; add it to the list, like 192.168.1.0/24."
    # Docker Desktop shows every visitor to the container as an address in this range
    [[ "$(uname)" == "Darwin" ]] && ALLOW="$ALLOW,192.168.65.0/24"
fi
if [[ -t 0 ]]; then
    echo ""
    echo "The page has no login of its own. Only these addresses may open it (comma-separated):"
    echo "  172.16.0.0/12 is this machine and its containers; add 100.64.0.0/10 for Tailscale."
    read -r -p "Allowed addresses [$ALLOW]: " answer
    ALLOW="${answer:-$ALLOW}"
else
    echo "No TTY — allowing $ALLOW (override with DRS_ALLOW=...)."
fi
ALLOW="${ALLOW// /}"
if [[ ! "$ALLOW" =~ ^[0-9./,]+$ ]]; then
    echo "ERROR: '$ALLOW' is not a list of addresses like 192.168.1.20 or 192.168.1.0/24." >&2
    exit 1
fi
if [[ "$(uname)" == "Darwin" ]]; then
    echo "NOTE: Docker Desktop hides who is calling, so on a Mac this list can't tell computers apart:"
    echo "      everyone in the network who reaches this Mac's port can open the page."
fi

# ── Configuration: Windows share ───────────────────────────────────────────────
# Default: DRS_SHARE env var > existing .env value > no share
SHARE="${DRS_SHARE-$(saved_setting DRS_SHARE)}"
SHARE_USER="${DRS_SHARE_USER:-}"; SHARE_PASSWORD="${DRS_SHARE_PASSWORD:-}"; SHARE_DOMAIN="${DRS_SHARE_DOMAIN:-}"
if [[ -t 0 ]]; then
    echo ""
    echo "Finished MP3s can also be copied to a Windows share, like //192.168.1.5/DRSdownloads (- for none)."
    read -r -p "Windows share [${SHARE:--}]: " answer
    SHARE="${answer:-$SHARE}"
fi
[[ "$SHARE" == "-" ]] && SHARE=""
SHARE="${SHARE//\\//}"
if [[ -n "$SHARE" ]]; then
    if [[ ! "$SHARE" =~ ^//[A-Za-z0-9._-]+(/[A-Za-z0-9._\ -]+)+/?$ ]]; then
        echo "ERROR: '$SHARE' is not a share like //192.168.1.5/DRSdownloads." >&2
        exit 1
    fi
    if [[ -t 0 && -z "$SHARE_USER" ]]; then
        KEEP=""; [[ -f share/login ]] && KEEP=" [keep the saved login]"
        read -r -p "User name for the share$KEEP: " SHARE_USER
        if [[ -n "$SHARE_USER" ]]; then
            read -r -p "Windows domain: " SHARE_DOMAIN
            read -r -s -p "Password (not shown): " SHARE_PASSWORD; echo
        fi
    fi
    if [[ -z "$SHARE_USER" && ! -f share/login ]]; then
        echo "ERROR: the share needs a user name and password." >&2
        exit 1
    fi
fi

PORT="${DRS_PORT:-$(saved_setting DRS_PORT)}"
PORT="${PORT:-8020}"

# Something else on this port, for example the downloader running without Docker?
if ! is_running && (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
    echo "ERROR: port $PORT is already in use. If that is the downloader without Docker, quit it first;" >&2
    echo "       otherwise choose another port: DRS_PORT=8021 bash install.sh" >&2
    exit 1
fi

# The saved files belong to whoever runs this script, also with sudo
OWNER="${SUDO_UID:-$(id -u)}"; GROUP="${SUDO_GID:-$(id -g)}"
if [[ ! -d "$FOLDER" ]]; then
    mkdir -p "$FOLDER"
    [[ "$(id -u)" == "$OWNER" ]] || chown "$OWNER:$GROUP" "$FOLDER"
fi

# ── Build ──────────────────────────────────────────────────────────────────────
SHA="$(remote_sha)"
echo ""
echo "Building drs-downloader (program version: ${SHA:-unknown}) ..."
# Without an answer from GitHub the time stands in, so that no old build is reused
DRS_FOLDER="$FOLDER" docker compose build --build-arg DRS_SHA="${SHA:-$(date +%s)}"

# ── Start ──────────────────────────────────────────────────────────────────────
docker run --rm -e DRS_ALLOW="$ALLOW" drs-downloader:latest python /app/entrypoint.py --check || exit 1
if [[ -n "$SHARE" ]]; then
    if [[ -n "$SHARE_USER" ]]; then
        (umask 077; printf 'username=%s\npassword=%s\ndomain=%s\n' "$SHARE_USER" "$SHARE_PASSWORD" "$SHARE_DOMAIN" > share/login.new)
        mv -f share/login.new share/login
        [[ "$(id -u)" == "$OWNER" ]] || chown "$OWNER:$GROUP" share/login
    fi
    echo "Trying to write to $SHARE ..."
    if ! docker run --rm --user "$OWNER:$GROUP" -v "$SCRIPT_DIR/share:/share:ro" -e DRS_SHARE="$SHARE" -e DRS_SHARE_LOGIN=/share/login \
            drs-downloader:latest python /app/drs_downloader.py --check-share; then
        echo "WARNING: the share does not work yet (see above). Shows are saved here and copied once it does." >&2
        echo "         To change the address or the login, run install.sh again." >&2
    fi
fi
may_stop || exit 1
{
    echo "DRS_FOLDER=$FOLDER"
    echo "DRS_ALLOW=$ALLOW"
    echo "DRS_PORT=$PORT"
    echo "DRS_SHARE=$SHARE"
    echo "PUID=$OWNER"
    echo "PGID=$GROUP"
} > .env
unset DRS_FOLDER DRS_ALLOW DRS_PORT DRS_SHARE PUID PGID   # from here on, .env counts
echo "Starting drs-downloader ..."
type dcud &>/dev/null 2>&1 || dcud() { docker compose up -d; }
dcud
wait_ready

IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
echo ""
echo "Done. Page: http://${IP:-localhost}:$PORT"
echo "Recordings: $FOLDER"
[[ -z "$SHARE" ]] || echo "Copied to:  $SHARE"
echo "Update:     bash $SCRIPT_DIR/update.sh"
echo "Remove:     bash $SCRIPT_DIR/remove.sh"
