FROM python:3-slim

# iproute2 provides the `ip` command the LAN panel reads the neighbor
# table with. It is a system tool, not a Python dependency: the app
# itself uses only the Python standard library.
RUN apt-get update \
    && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY collector.py server.py dashboard.html ./

EXPOSE 8791
CMD ["python3", "server.py"]
