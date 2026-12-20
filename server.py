#!/usr/bin/env python3
"""Home Lab Command Center - server.

Serves the dashboard page at / and live collector data at /api/status.
Standard library only (http.server).

Port: command line argument wins, then "port" in config.json, then 8791.
Usage: python3 server.py [port]
"""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import collector

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "dashboard.html"), "rb") as f:
    PAGE = f.read()

CONFIG = collector.load_config()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)
        elif self.path == "/api/status":
            try:
                payload = json.dumps(collector.collect_all(CONFIG)).encode("utf-8")
                code = 200
            except Exception as e:  # noqa: BLE001 - report, never crash the server
                payload = json.dumps({"error": str(e)}).encode("utf-8")
                code = 500
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else CONFIG["port"]
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print("Command Center listening on 0.0.0.0:%d" % port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
