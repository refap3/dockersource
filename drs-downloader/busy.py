"""Print how many downloads and recordings are unfinished. Used by the scripts before they stop the container."""
import json
import os
import re
import sys
import urllib.request

address = f"http://127.0.0.1:{os.environ.get('DRS_PORT', '8020')}"
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(address + "/", timeout=5) as answer:
        token = re.search(r'\bTOKEN = "([^"]+)"', answer.read().decode())[1]
    with opener.open(urllib.request.Request(address + "/api/status", headers={"X-DRS-Token": token}), timeout=5) as answer:
        status = json.load(answer)
except (OSError, ValueError, TypeError) as error:
    sys.exit(f"the downloader does not answer: {error}")
if "--healthy" not in sys.argv:
    print(sum(job["state"] in ("waiting", "loading", "recording") for job in status["jobs"].values())
          + (status["test"]["state"] == "running"))
