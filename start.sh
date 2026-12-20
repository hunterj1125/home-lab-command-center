#!/bin/sh
# Start the Home Lab Command Center in the background on port 8791.
cd "$(dirname "$0")"
nohup python3 server.py 8791 > server.log 2>&1 &
echo "Command Center started (pid $!) on port 8791. Log: server.log"
