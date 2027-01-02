# drs-downloader — shared by install.sh, update.sh and remove.sh (not run directly)
CONTAINER="drs-downloader"
mkdir -p share      # mounted into the container; Docker would create it as root
REPO_URL="https://github.com/refap3/drsrepo.git"
BRANCH="downloader"

if ! command -v docker &>/dev/null; then
    echo "ERROR: docker not found. Install Docker and try again." >&2
    exit 1
fi
if ! docker info &>/dev/null; then
    echo "ERROR: can't talk to Docker. Is it running, and may this user use it?" >&2
    exit 1
fi

# Newest commit of the program, or nothing
remote_sha() {
    git ls-remote "$REPO_URL" "refs/heads/$BRANCH" 2>/dev/null | cut -f1 || true
}

saved_setting() {
    [[ -f .env ]] && sed -n "s/^$1=//p" .env | head -1 || true
}

is_running() {
    docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"
}

# Succeeds if the container may be stopped now. Asks if downloads or recordings are
# unfinished; without a terminal the answer is no, unless FORCE=1 is set.
may_stop() {
    is_running || return 0
    local count
    # A container that doesn't answer can't be recording
    count="$(docker exec "$CONTAINER" python /app/busy.py 2>/dev/null || echo 0)"
    [[ "$count" == "0" || "${FORCE:-}" == "1" ]] && return 0
    echo ""
    echo ">>> $count download(s) or recording(s) are not finished."
    echo "    A live recording would get a gap or end, and shows picked by hand have to be picked again."
    [[ -t 0 ]] || { echo "    Left running. Try again later, or set FORCE=1."; return 1; }
    local answer
    read -r -p "Stop them anyway? [y/N]: " answer
    [[ "$answer" =~ ^[YyJj] ]]
}

# Wait until the page answers
wait_ready() {
    for _ in $(seq 1 30); do
        docker exec "$CONTAINER" python /app/busy.py --healthy &>/dev/null && return 0
        [[ "$(docker inspect -f '{{.RestartCount}}' "$CONTAINER" 2>/dev/null)" == "0" ]] || break   # it crashed
        sleep 1
    done
    echo "ERROR: the downloader did not start. Its last messages:" >&2
    docker logs --tail 15 "$CONTAINER" >&2 || true
    return 1
}
