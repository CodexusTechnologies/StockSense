# Install the server

One small Linux server is enough: 2 processors, 2 GB of memory, 20 GB of disk, Docker with the compose plugin.

```sh
git clone https://github.com/CodexusTechnologies/StockSense.git && cd StockSense
./deploy/setup.sh stock.example.lk      # the name or IP address that nodes and browsers use
docker compose up -d --build
```

`setup.sh` makes certificates and a `.env` file with random secrets. The first sign-in is in that file. Change the password under **Settings, My account**.

Open ports **8443** (dashboard and nodes) and **8883** (MQTT) in the firewall. Nothing else.

**Certificates.** By default the server uses its own certificate authority. Import `deploy/certs/ca.crt` into the browsers that use it, or switch to a public domain: see the comment in `deploy/Caddyfile`. The broker keeps using the private authority, and nodes receive it automatically.

Keep `deploy/certs/ca.key` and `.env` off the internet and out of Git. The `.gitignore` already leaves them out.

## Try it with invented data

```sh
docker compose --profile demo up -d --build
docker compose logs demo-data            # shows the demo sign-in
```

Five simulated nodes then run against your server. Use a separate installation for this, not your real one.

## Alerts

Fill in `.env`, then run `docker compose up -d`.

| Service | Settings |
|---|---|
| E-mail | `SS_SMTP_HOST`, `SS_SMTP_USER`, `SS_SMTP_PASSWORD`, `SS_SMTP_FROM` |
| SMS | [Notify.lk](https://www.notify.lk) account: `SS_SMS_USER_ID`, `SS_SMS_API_KEY`, `SS_SMS_SENDER_ID` |
| WhatsApp | Meta WhatsApp Business: `SS_WHATSAPP_PHONE_ID`, `SS_WHATSAPP_TOKEN`, and an approved template `stocksense_alert` with one text field |

## Backup and update

```sh
./deploy/backup.sh /backup               # every night from cron. Copy it to another place
git pull && docker compose up -d --build # update. Back up first
```

The backup holds the key that signs firmware. If it is lost, nodes in the field cannot be updated any more.

There is no automatic database migration yet. Release notes will say when a manual step is needed.

## Firmware updates

1. `pio run -d firmware -e node`
2. **Settings, Updates, Add**: choose `firmware/.pio/build/node/firmware.bin`. The server signs it.
3. **Settings, Nodes**: update one node, check it for a day, then the others.

## Development

```sh
make -C firmware lib
cd backend && pip install -r requirements.txt pytest aiosmtpd websockets
export SS_DATABASE_URL=postgresql+psycopg://... SS_JWT_SECRET=$(openssl rand -hex 32) SS_MQTT_ENABLED=false
uvicorn app.main:app --reload
cd web && npm ci && npm run dev
```

The API describes itself at `/api/docs`.
