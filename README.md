# Home Lab Command Center

A small dashboard for a home lab or a spare Linux machine. It collects the
machine's live status (system health, Docker containers, an n8n health
check, devices on the local network, Tailscale nodes) and serves it as one
plain web page that refreshes itself every 30 seconds. It is written in
Python using **only the standard library**: nothing to pip install, no
build step, no external assets.

![Demo dashboard with sample data](demo.png)

The screenshot above uses invented sample data. You can also open
`demo.html` from this repo in a browser to see the same sample dashboard
without running anything.

## Quick start

With Docker (one command):

```sh
git clone https://github.com/hunterj1125/home-lab-command-center.git
cd home-lab-command-center
docker compose up -d
```

Then open `http://localhost:8791/` in a browser. Raw data is at
`http://localhost:8791/api/status`.

Without Docker, on any Linux machine with Python 3:

```sh
python3 server.py
```

That is the whole install. With no configuration at all, the System and
Docker panels are on and the rest are off.

## Configuration

Everything is optional. To change the port, turn panels on or off, or
point a panel at your setup, copy the example and edit it:

```sh
cp config.example.json config.json
```

```json
{
  "port": 8791,
  "panels": {
    "system": true,
    "docker": true,
    "n8n": true,
    "lan": true,
    "tailscale": true
  },
  "lan_network": "192.168.1.0/24",
  "n8n_url": "http://localhost:5678/healthz"
}
```

- `port` - the port the dashboard listens on (default 8791). A port given
  on the command line (`python3 server.py 9000`) wins over the config.
- `panels` - which panels to show. A panel that is off does not appear on
  the page at all.
- `lan_network` - optional. When set, the LAN panel only lists devices
  inside this network (CIDR, for example `192.168.1.0/24`). Leave it empty
  to list everything the machine has seen.
- `n8n_url` - the health endpoint the n8n panel checks.

A missing or broken config file never stops the dashboard: it falls back
to the defaults above. In Docker, mount your config into the container
(there is a commented example in `docker-compose.yml`).

## What each panel shows, and what it needs

| Panel | Shows | Needs |
|---|---|---|
| System | Hostname, uptime, CPU load, memory, disk for `/` | Nothing extra. Linux `/proc`. |
| Docker | Containers with image, status, ports | The `docker` CLI, or read access to `/var/run/docker.sock` (the app talks to the Docker API over the socket directly). On a host where Docker needs sudo, the panel says so instead of failing. |
| n8n | Up/down and HTTP status of the health URL | The `n8n_url` from config. Off by default. |
| LAN Devices | IP, MAC, and state from the machine's neighbor table | The `ip` command or a readable `/proc/net/arp`. This is the neighbor table (devices this machine has talked to), not an active scan of your network. |
| Tailscale | Nodes with Tailscale IPs and online state | The `tailscale` CLI on the machine running the app. Mostly useful for direct (non-Docker) installs. |

Every panel degrades honestly. If a source is unavailable, that panel
shows `unavailable: <reason>` and the rest of the dashboard keeps working.
Nothing is ever filled in or guessed.

## Docker notes and trade-offs

The default `docker-compose.yml` is the simple, safe setup: the app in a
container, port 8791 published, nothing else. Two optional extras are
included in the compose file as comments, with the trade-off stated:

- **Docker panel**: mount `/var/run/docker.sock` read-only and the app
  lists the host's containers through the socket. Anything that can open
  the dashboard can then see your container names, images, and ports.
- **LAN panel**: the neighbor table belongs to the host's network, so the
  container needs `network_mode: host` to see it. Host networking also
  means the app listens directly on the host's port.

One more Docker fact: in a container, the System panel describes the
container's view of things (its filesystem for disk, the kernel's memory
figures), not a full picture of the host. If you want the host's real
numbers, run it directly on the host with `python3 server.py`.

## Privacy

There are no dependencies to phone home, no telemetry, no accounts, and
no external requests except the n8n health URL you configure (a machine
on your own network, by default). All data stays on the machine running
the app and is served only to whoever can open the dashboard page.

## Honest limits

- **No login or password.** Anyone who can reach the port can see the
  dashboard, including device addresses from the LAN and Tailscale
  panels. Run it on your own network or behind your own access controls;
  do not publish it to the internet as-is.
- The server is Python's built-in `http.server`: fine for a home lab,
  not a public web server.
- The LAN panel shows the neighbor table, so a device appears only after
  the machine has exchanged traffic with it. It is not a network scanner.
- The app reads Linux `/proc` files, so the System panel is Linux-only.

## Files

- `collector.py` - one function per source, plus the config loader
- `server.py` - the web server (`/` page, `/api/status` JSON)
- `dashboard.html` - the single page, all inline
- `demo.html` / `demo.png` - the dashboard with invented sample data
- `config.example.json` - every setting, with sample values
- `Dockerfile`, `docker-compose.yml` - the one-command Docker install
- `start.sh` - start in the background without Docker
- `TEST_RESULTS.md` - how the packaged version was tested, and what passed

## Author

Built by Joshua Wehunt (Tidepost Networks) as a working home lab tool
first and a portfolio piece second.
