#!/usr/bin/env python3
"""Home Lab Command Center - collectors.

Each function returns a dict. Every collector degrades honestly: on any
failure it returns {"available": False, "reason": "..."} instead of raising.
Standard library only.
"""

import json
import os
import shutil
import socket
import subprocess
import urllib.request
import urllib.error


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


def docker_containers():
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


def lan_devices():
    rc, out, err = _run(["ip", "neigh", "show"])
    devices = []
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
        return {"available": True, "devices": devices, "count": len(devices)}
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
        if devices:
            return {"available": True, "devices": devices, "count": len(devices)}
        return {"available": False, "reason": "ip neigh returned nothing and ARP table is empty"}
    except Exception as e:  # noqa: BLE001
        return {
            "available": False,
            "reason": "ip neigh failed (%s); /proc/net/arp unreadable (%s)" % (err.strip(), e),
        }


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


def collect_all():
    return {
        "system": system_health(),
        "docker": docker_containers(),
        "n8n": n8n_health(),
        "lan": lan_devices(),
        "tailscale": tailscale_status(),
    }


if __name__ == "__main__":
    print(json.dumps(collect_all(), indent=2))
