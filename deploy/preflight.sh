#!/usr/bin/env bash
# Read-only resource check; does not print environment values or credentials.
set -eu
uname -s
free -m
df -h /
docker version --format '{{.Server.Version}}'
docker compose version
docker ps --format '{{.Names}} {{.Ports}}'
ss -lnt '( sport = :80 or sport = :443 or sport = :8088 )'
python3 --version
