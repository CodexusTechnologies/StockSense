#!/bin/sh
# Backs up the database, the firmware signing key and the broker logins.
# Usage: ./deploy/backup.sh <folder>      Run it every night from cron.
set -e
D=${1:?usage: backup.sh <folder>}/$(date +%Y-%m-%d); cd "$(dirname "$0")/.."
umask 077; mkdir -p "$D"
docker compose exec -T db pg_dump -U stocksense -Fc stocksense > "$D/database.dump"
docker compose cp api:/data "$D/data"
docker compose cp broker:/mosquitto/data/dynamic-security.json "$D/"
cp .env "$D/env"; cp -r deploy/certs "$D/certs"
echo "backup written to $D"
