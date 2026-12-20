#!/usr/bin/env python3
"""Home Lab Command Center - collectors.

Each function returns a dict. Every collector degrades honestly: on any
failure it returns {"available": False, "reason": "..."} instead of raising.
Standard library only.

Settings come from config.json next to this file (see config.example.json).
With no config file at all, the defaults below apply: System and Docker
panels on, the rest off, port 8791. The config path can be overridden with
the COMMAND_CENTER_CONFIG environment variable.
"""

import http.client
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import urllib.request
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULT_CONFIG = {
    "port": 8791,
    "panels": {
        "system": True,
        "docker": True,
        "n8n": False,
        "lan": False,
        "tailscale": False,
    },
    "lan_network": "",
    "n8n_url": "http://localhost:5678/healthz",
}


def load_config():
    """Defaults merged with config.json. A missing or broken config file
    falls back to the defaults rather than crashing the dashboard."""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    path = os.environ.get("COMMAND_CENTER_CONFIG") or os.path.join(HERE, "config.json")
    try:
        with open(path) as f:
            user = json.load(f)
    except FileNotFoundError:
        return cfg
    except Exception:
        return cfg
    if not isinstance(user, dict):
        return cfg
    if isinstance(user.get("port"), int):
        cfg["port"] = user["port"]
    if isinstance(user.get("panels"), dict):
        for key in cfg["panels"]:
            if isinstance(user["panels"].get(key), bool):
                cfg["panels"][key] = user["panels"][key]
    if isinstance(user.get("lan_network"), str):
        cfg["lan_network"] = user["lan_network"]
    if isinstance(user.get("n8n_url"), str) and user["n8n_url"]:
        cfg["n8n_url"] = user["n8n_url"]
    return cfg


def _run(cmd, timeout=8):
    """Run a command, return (returncode, stdout, stderr). Never raises."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return None, "", "command not found: %s" % cmd[0]
    except subprocess.TimeoutExpired:
        return None, "", "timed out after %ss" % timeout
    except Exception as e:  # noqa: BLE001 - degrade, never crash
        return None, "", str(e)


def system_health():
    try:
        data = {"available": True}
        data["hostname"] = socket.gethostname()

        # Uptime from /proc/uptime (Linux); fall back to None.
        try:
            with open("/proc/uptime") as f:
                up_secs = float(f.read().split()[0])
            days, rem = divmod(int(up_secs), 86400)
            hours, rem = divmod(rem, 3600)
            mins = rem // 60
            data["uptime_seconds"] = int(up_secs)
            data["uptime_human"] = "%dd %dh %dm" % (days, hours, mins)
        except Exception:
            data["uptime_seconds"] = None
            data["uptime_human"] = "unknown"

        try:
            load1, load5, load15 = os.getloadavg()
            data["load"] = [round(load1, 2), round(load5, 2), round(load15, 2)]
        except Exception:
            data["load"] = None
        data["cpu_count"] = os.cpu_count()

        # Memory from /proc/meminfo.
        try:
            mem = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 2:
                        mem[parts[0].rstrip(":")] = int(parts[1])  # kB
            total = mem.get("MemTotal", 0) * 1024
            avail = mem.get("MemAvailable", 0) * 1024
            data["memory_total_bytes"] = total
            data["memory_used_bytes"] = total - avail
            data["memory_used_pct"] = (
                round(100.0 * (total - avail) / total, 1) if total else None
            )
        except Exception:
            data["memory_total_bytes"] = None
            data["memory_used_bytes"] = None
            data["memory_used_pct"] = None

        try:
            du = shutil.disk_usage("/")
            data["disk_total_bytes"] = du.total
            data["disk_used_bytes"] = du.used
            data["disk_used_pct"] = round(100.0 * du.used / du.total, 1) if du.total else None
        except Exception:
            data["disk_total_bytes"] = None
            data["disk_used_bytes"] = None
            data["disk_used_pct"] = None

        return data
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": str(e)}


def _docker_via_cli():
    rc, out, err = _run(
        ["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"]
    )
    if rc is None:
        return {"available": False, "reason": err or "docker command failed"}
    if rc != 0:
        reason = (err or "").strip().splitlines()
        reason = reason[0] if reason else "docker exited with code %s" % rc
        if "permission denied" in (err or "").lower():
            reason = "permission denied (docker needs sudo or docker group on this machine)"
        return {"available": False, "reason": reason}
    containers = []
    for line in out.strip().splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        while len(parts) < 4:
            parts.append("")
        containers.append(
            {"name": parts[0], "image": parts[1], "status": parts[2], "ports": parts[3]}
        )
    return {"available": True, "containers": containers, "count": len(containers)}


class _UnixHTTPConnection(http.client.HTTPConnection):
    """Minimal HTTP-over-unix-socket connection, standard library only.
    Used to talk to the Docker API when only the socket is available
    (for example inside a container with the socket mounted)."""

    def __init__(self, socket_path, timeout=8):
        super().__init__("localhost", timeout=timeout)
        self._socket_path = socket_path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._socket_path)
        self.sock = s


def _docker_via_socket(path="/var/run/docker.sock"):
    if not os.path.exists(path):
        return {
            "available": False,
            "reason": "docker CLI not installed and no Docker socket at %s" % path,
        }
    try:
        conn = _UnixHTTPConnection(path, timeout=8)
        conn.request("GET", "/containers/json?all=1")
        resp = conn.getresponse()
        body = resp.read().decode("utf-8", "replace")
        conn.close()
        if resp.status != 200:
            return {"available": False, "reason": "Docker API returned HTTP %s" % resp.status}
        items = json.loads(body)
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": "could not read Docker socket: %s" % e}
    containers = []
    for item in items:
        names = item.get("Names") or [""]
        ports = []
        for p in item.get("Ports") or []:
            private = p.get("PrivatePort")
            public = p.get("PublicPort")
            ptype = p.get("Type", "tcp")
            if public:
                ports.append("%s:%s->%s/%s" % (p.get("IP", ""), public, private, ptype))
            elif private:
                ports.append("%s/%s" % (private, ptype))
        containers.append(
            {
                "name": names[0].lstrip("/"),
                "image": item.get("Image", ""),
                "status": item.get("Status", ""),
                "ports": ", ".join(ports),
            }
        )
    return {"available": True, "containers": containers, "count": len(containers)}


def docker_containers():
    if shutil.which("docker"):
        return _docker_via_cli()
    return _docker_via_socket()


def n8n_health(url="http://localhost:5678/healthz", timeout=4):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "command-center"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return {
                "available": True,
                "url": url,
                "http_status": resp.status,
                "body": body.strip()[:200],
                "up": resp.status == 200,
            }
    except urllib.error.HTTPError as e:
        return {
            "available": True,
            "url": url,
            "http_status": e.code,
            "body": "",
            "up": False,
        }
    except Exception as e:  # noqa: BLE001
        return {"available": False, "url": url, "up": False, "reason": str(e)}


def _filter_network(devices, network):
    """Keep only devices inside the configured network (for example
    192.168.1.0/24). An empty network keeps everything."""
    if not network:
        return devices, None
    try:
        net = ipaddress.ip_network(network, strict=False)
    except ValueError:
        return None, "lan_network in config is not a valid network: %s" % network
    kept = []
    for d in devices:
        try:
            if ipaddress.ip_address(d["ip"]) in net:
                kept.append(d)
        except ValueError:
            continue
    return kept, None


def lan_devices(network=""):
    rc, out, err = _run(["ip", "neigh", "show"])
    devices = []
    source_error = ""
    if rc == 0 and out.strip():
        for line in out.strip().splitlines():
            parts = line.split()
            if len(parts) < 4:
                continue
            ip = parts[0]
            mac = ""
            state = parts[-1]
            if "lladdr" in parts:
                mac = parts[parts.index("lladdr") + 1]
            dev = ""
            if "dev" in parts:
                dev = parts[parts.index("dev") + 1]
            devices.append({"ip": ip, "mac": mac, "state": state, "interface": dev})
    else:
        # Fallback: /proc/net/arp
        try:
            with open("/proc/net/arp") as f:
                lines = f.read().strip().splitlines()[1:]
            for line in lines:
                parts = line.split()
                if len(parts) >= 6:
                    devices.append(
                        {
                            "ip": parts[0],
                            "mac": parts[3],
                            "state": "arp",
                            "interface": parts[5],
                        }
                    )
        except Exception as e:  # noqa: BLE001
            source_error = "ip neigh failed (%s); /proc/net/arp unreadable (%s)" % (
                (err or "").strip(),
                e,
            )
    if not devices:
        return {
            "available": False,
            "reason": source_error or "neighbor table is empty (no devices seen yet)",
        }
    devices, filter_error = _filter_network(devices, network)
    if filter_error:
        return {"available": False, "reason": filter_error}
    result = {"available": True, "devices": devices, "count": len(devices)}
    if network:
        result["network"] = network
    return result


def tailscale_status():
    if shutil.which("tailscale") is None:
        return {"available": False, "reason": "tailscale CLI not found on this machine"}
    rc, out, err = _run(["tailscale", "status", "--json"], timeout=10)
    if rc is None or rc != 0:
        reason = (err or "").strip().splitlines()
        reason = reason[0] if reason else "tailscale status failed"
        return {"available": False, "reason": reason}
    try:
        data = json.loads(out)
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": "could not parse tailscale JSON: %s" % e}
    nodes = []
    self_node = data.get("Self") or {}
    if self_node:
        nodes.append(
            {
                "name": self_node.get("HostName", ""),
                "dns": self_node.get("DNSName", "").rstrip("."),
                "ips": self_node.get("TailscaleIPs", []),
                "online": bool(self_node.get("Online")),
                "self": True,
            }
        )
    peers = data.get("Peer") or {}
    for _, peer in peers.items():
        nodes.append(
            {
                "name": peer.get("HostName", ""),
                "dns": peer.get("DNSName", "").rstrip("."),
                "ips": peer.get("TailscaleIPs", []),
                "online": bool(peer.get("Online")),
                "self": False,
            }
        )
    return {
        "available": True,
        "backend_state": data.get("BackendState", ""),
        "nodes": nodes,
        "count": len(nodes),
    }


def collect_all(cfg=None):
    """Collect only the panels the config enables. Disabled panels are
    simply absent from the result, and the dashboard hides them."""
    if cfg is None:
        cfg = load_config()
    panels = cfg["panels"]
    out = {}
    if panels.get("system"):
        out["system"] = system_health()
    if panels.get("docker"):
        out["docker"] = docker_containers()
    if panels.get("n8n"):
        out["n8n"] = n8n_health(cfg["n8n_url"])
    if panels.get("lan"):
        out["lan"] = lan_devices(cfg["lan_network"])
    if panels.get("tailscale"):
        out["tailscale"] = tailscale_status()
    return out


if __name__ == "__main__":
    print(json.dumps(collect_all(), indent=2))
