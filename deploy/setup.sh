#!/bin/sh
# First-time set-up: makes certificates and a .env file with random secrets.
# Usage: ./deploy/setup.sh <host name or IP address that nodes and browsers will use>
set -e
cd "$(dirname "$0")/.."
HOST=${1:?usage: deploy/setup.sh <host name or IP>}
[ -f .env ] && { echo ".env already exists, nothing changed"; exit 0; }
./deploy/make_certs.sh deploy/certs "$HOST" localhost broker
rnd() { openssl rand -hex "$1"; }
umask 077
DB=$(rnd 16); ADMIN=$(rnd 8); DEMO=$(rnd 8)
cat > .env <<EOF
DB_PASSWORD=$DB
SS_DATABASE_URL=postgresql+psycopg://stocksense:$DB@db/stocksense
SS_JWT_SECRET=$(rnd 32)
SS_PUBLIC_URL=https://$HOST:8443
SS_MQTT_HOST=broker
SS_MQTT_PUBLIC_HOST=$HOST
SS_MQTT_USERNAME=backend
SS_MQTT_PASSWORD=$(rnd 16)
SS_MQTT_CA=/certs/ca.crt
SS_ADMIN_EMAIL=admin@$(case $HOST in *.*) echo "$HOST";; *) echo "$HOST.local";; esac)
SS_ADMIN_PASSWORD=$ADMIN
SS_COMPANY_NAME=My company
SS_DEMO_PASSWORD=$DEMO
# Alerts: fill in what you use, then run: docker compose up -d
SS_SMTP_HOST=
SS_SMTP_USER=
SS_SMTP_PASSWORD=
SS_SMTP_FROM=StockSense <alerts@example.lk>
SS_SMS_USER_ID=
SS_SMS_API_KEY=
SS_WHATSAPP_PHONE_ID=
SS_WHATSAPP_TOKEN=
EOF
echo "Ready. Sign in at https://$HOST:8443 with the SS_ADMIN_EMAIL and SS_ADMIN_PASSWORD in .env"
