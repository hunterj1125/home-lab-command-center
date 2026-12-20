#!/bin/sh
# Start the Home Lab Command Center in the background.
# Port comes from config.json ("port"), or 8791 when there is no config.
cd "$(dirname "$0")"
nohup python3 server.py > server.log 2>&1 &
echo "Command Center started (pid $!). Log: server.log"
