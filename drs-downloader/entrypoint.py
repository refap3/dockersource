"""Start the downloader in the container.

Its network access can normally only be switched on in the page's Settings on
the same computer. Nobody is on "the same computer" as a container, so the
setting comes from DRS_ALLOW (.env) and is written anew at every start.
"""
import os
import sys
from pathlib import Path

from drs_downloader import Network, write_json

folder = Path(os.environ.get("DRS_TARGET", "/recordings"))
port = os.environ.get("DRS_PORT", "8020")
try:
    allow = [Network.show(Network.parse(a)) for a in os.environ.get("DRS_ALLOW", "").split(",") if a.strip()]
except ValueError as error:
    sys.exit(f"ERROR: DRS_ALLOW: {error}")
if not allow:
    sys.exit("ERROR: DRS_ALLOW is empty, so nobody could open the page. Run install.sh.")
if "--check" in sys.argv:       # install.sh asks this before it replaces a running container
    sys.exit()
try:
    write_json(folder / "drs-network.json", {"on": True, "allow": allow})
except OSError as error:
    sys.exit(f"ERROR: can't write to the recordings folder as user {os.getuid()}: {error}")
os.execv(sys.executable, [sys.executable, "/app/drs_downloader.py", "--folder", str(folder), "--port", port, "--no-browser"])
