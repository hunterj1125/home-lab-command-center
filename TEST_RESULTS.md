# Test results - packaged v1.0.0

How the packaged version was tested before release, following the same
path a new user would take. The test machine was a clean Linux VM with
Python 3.12. Only the files in this repo were copied into a fresh
directory with a fresh virtual environment; nothing else was installed
(the app needs nothing else).

## What was run

**1. No config at all (the README's no-Docker quick start)**

```sh
python3 server.py
curl http://localhost:8791/            # page
curl http://localhost:8791/api/status  # data
```

Result: page returned HTTP 200. `/api/status` returned HTTP 200 with
exactly two panels, `system` and `docker`, matching the documented
defaults. System was available with real values. Docker reported
`available: false` with the reason "docker CLI not installed and no
Docker socket at /var/run/docker.sock", which was the true state of the
test machine. The dashboard hides the three disabled panels.

**2. Full config (all five panels on)**

`config.json` copied from `config.example.json`, with the port set to
8792 and the n8n URL pointed at a local stub health endpoint that
returns `{"status":"ok"}`.

Result: the server listened on the config port (8792, not the default).
`/api/status` returned all five panels. The n8n panel reported UP with
HTTP 200 and the stub's response body. The Docker panel degraded
honestly as above. The Tailscale panel also degraded honestly on this
machine: the `tailscale` command found there was not the real Tailscale
CLI and rejected the arguments, and the panel showed that error as its
reason instead of crashing. (The Tailscale panel's working path was
verified separately on a machine with the real CLI installed.)

**3. LAN network filter, both directions**

With `lan_network` set to a network the test machine is not on, the LAN
panel was available with a count of 0. With it set to `0.0.0.0/0`, the
panel listed the machine's actual neighbor (count 1). The filter keeps
and drops what it is told to.

**4. Port precedence and broken config**

`python3 server.py 8793` with the config port at 8792: the server
listened on 8793. The command line wins, as documented.

With `config.json` replaced by invalid JSON, the server still started,
on the default port 8791, with the default two panels. A broken config
falls back to defaults instead of stopping the dashboard.

**5. Docker socket API path**

No Docker daemon was available on the test machine, so this path was
tested against a small fake Docker API served over a unix socket
(invented container data). The collector parsed the response and
returned both containers with names, images, status, and formatted
ports, matching what the Docker CLI path returns.

**6. Collectors standalone**

`python3 collector.py` printed the same status JSON with no server
involved.

## What was not tested here

- **The Docker image build itself.** Docker was not installed on the
  test machine, so `docker compose up -d` could not be run end to end.
  The Dockerfile runs the exact entry point tested above
  (`python3 server.py` on the shipped files), the compose file was
  parsed and validated as YAML, and both follow the documented Docker
  patterns. The first `docker compose up -d` on a machine with Docker
  is still the real proof of that one step.
- **The Tailscale panel against the real CLI** on this machine, for the
  reason given in test 2. Its failure mode is proven; its success mode
  was proven on a machine that has the real CLI.

Everything else in the README's quick start and configuration sections
was followed word for word and worked.
