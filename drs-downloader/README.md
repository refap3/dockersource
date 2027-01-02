# drs-downloader

Pick or follow Ö1 shows in the browser and save them as MP3; shows without a download are recorded live.

The program lives in its own repo: [refap3/drsrepo, branch `downloader`](https://github.com/refap3/drsrepo/tree/downloader). The Docker image clones that branch at **build time**, so nothing is vendored into this folder. What the page can do is described in the README there.

## Install

```bash
bash install.sh
```

Asks three things, builds the image and starts the container. Run it again to change an answer.

| Question | Default | Without a prompt |
|---|---|---|
| Folder for the recordings | `~/drs-recordings` | `DRS_FOLDER=<path>` |
| Who may open the page | this machine, its containers and its home network | `DRS_ALLOW=<address or range,...>` |
| Windows share to copy to | none | `DRS_SHARE=//server/share`, `DRS_SHARE_USER`, `DRS_SHARE_PASSWORD`, `DRS_SHARE_DOMAIN` |

The page is at `http://<host-ip>:8020` (another port: `DRS_PORT=8021 bash install.sh`).

## Copy to a Windows share

Every finished download or recording can also be copied to a Windows server. The file on this machine stays.

1. On the server, run [`windows-share.ps1`](windows-share.ps1) in PowerShell **as administrator**:

   ```
   powershell -ExecutionPolicy Bypass -File windows-share.ps1 -NewAccount drsshare
   ```

   It creates `T:\tempWMrecordaRECORDINGS\DRS-Test`, lets Everyone write there and shares it as `DRSdownloads`. "Everyone" still means everyone *with an account*, so `-NewAccount` creates an ordinary domain account for the downloader; leave it out to use one you have.
2. Here, run `install.sh` and enter what the script printed. It tries the share right away.

**After the test phase**, run the script once more with the final folder. Nothing changes here, because the share keeps its name. Files that were already copied are not moved:

```
powershell -ExecutionPolicy Bypass -File windows-share.ps1 -Folder T:\tempWMrecordaRECORDINGS
```

Good to know: nothing on the share is overwritten; if the server is off, files wait and are copied later; "Saved" on the page shows what is not there yet and why. The login is kept unencrypted in `share/login`, readable only by its owner.

## Update

```bash
bash update.sh
```

Compares the newest commit of the `downloader` branch with the one inside the container and rebuilds **only if it changed**. The container does not update itself.

## Remove

```bash
bash remove.sh
```

Removes the container, its network and its image. The recordings, the followed shows and `.env` stay, so `install.sh` brings everything back.

All three scripts ask before they stop unfinished downloads or recordings. Without a terminal they leave them running, unless `FORCE=1` is set.

## Who may open the page

- The page has **no login of its own**. Keep the list short and do not port-forward 8020.
- The list comes from `.env`, not from the page: "Settings" there only works outside Docker.
- Only addresses of home networks are accepted. For Tailscale add the phone's own Tailscale address, or `100.64.0.0/10` for all your devices.
- With a range in the list, open the page by IP address. A host name such as `http://raspberrypi:8020` is refused; only a visitor listed with a single address may use one.
- **Cloudflare Tunnel:** point the public name at `http://<host-ip>:8020`, set *HTTP Host Header* to `127.0.0.1:8020`, and put Cloudflare Access in front.
- **Docker Desktop (Mac, Windows)** hides who is calling, so the list can't tell computers apart there: everyone who reaches the port gets in.

## Moving from the downloader without Docker

Quit the old one first, or both save the same shows. Then give `install.sh` its folder (or a copy), for example `~/Music/DRS-Test`: it holds the recordings, the followed shows and the exclude list.

## Good to know

- The host must be on and awake while a live show airs.
- If the recordings folder is missing at the start, for example because a disk is not mounted, Docker refuses to start the container instead of saving to an empty folder.
- Messages: `docker logs drs-downloader`

## Files

| File | Purpose |
|---|---|
| `Dockerfile` | Two-stage build: `git clone` of the branch → program files into `python:3.13-slim` |
| `docker-compose.yml` | Service definition, port 8020, recordings folder, health check |
| `entrypoint.py` | Turns `DRS_ALLOW` into the program's network setting, then starts it |
| `busy.py` | Health check, and counts unfinished downloads and recordings for the scripts |
| `windows-share.ps1` | Run on the Windows server: prepares and shares the folder for the copies |
| `install.sh`, `update.sh`, `remove.sh` | See above; `common.sh` holds what they share |
