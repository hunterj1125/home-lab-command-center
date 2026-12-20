# Home Lab Command Center

A small Python program (standard library only, no installs) that collects
live status from the machine it runs on and serves one plain dashboard page.

## What it shows

- **System** - hostname, uptime, CPU load, memory used/total, disk used/total for /
- **Docker** - containers with image, status, and ports
- **n8n** - health check of `http://localhost:5678/healthz`
- **LAN Devices** - the machine's neighbor table (`ip neigh`, ARP fallback): IP, MAC, state
- **Tailscale** - nodes from `tailscale status --json` with online/offline state

Every source degrades honestly. If a source is unavailable (for example
Docker needs sudo, or the Tailscale CLI is missing), that panel shows
"unavailable: <reason>" instead of made-up data, and the rest of the
dashboard keeps working.

The page auto-refreshes every 30 seconds from the `/api/status` JSON
endpoint. No external assets; everything is inline.

## Run it

```sh
cd ~/command-center
./start.sh          # background, port 8791, logs to server.log
```

or in the foreground:

```sh
python3 server.py 8791
```

Then open `http://<machine-ip>:8791/` in a browser.
Raw data: `http://<machine-ip>:8791/api/status`
Run the collectors by themselves: `python3 collector.py`

## Files

- `collector.py` - one function per source, each returns a dict
- `server.py` - http.server front end (`/` page, `/api/status` JSON)
- `dashboard.html` - the single page, dark and plain
- `start.sh` - background launcher

## Known limits

- The server does **not** survive a reboot yet. Making it a systemd
  service is a later stage, because installing a service needs sudo.
- On the lab machine, `docker ps` needs sudo, so the Docker panel will show
  "unavailable: permission denied" until Docker access is granted to the
  user account. That is the honest state, shown on purpose.
