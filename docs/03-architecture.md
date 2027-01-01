# Architecture

```mermaid
flowchart TB
  subgraph Node["Node, one for up to three bins"]
    LC[Load cells] --> HX[HX711 x3] --> C1[Core 1<br/>filter, count, detect]
    RF[RFID reader] --> C1
    TH[SHT30] --> C1
    C1 --> Q[(Flash queue<br/>11,200 records)]
    C1 --> UI[Display, lights, buzzer]
    Q --> C0[Core 0<br/>Wi-Fi, TLS, MQTT]
  end
  C0 -- "MQTT over TLS, 8883" --> B[Mosquitto]
  subgraph Server["Server, Docker on one small VPS"]
    B --> A[FastAPI service]
    A --> D[(PostgreSQL<br/>TimescaleDB)]
    A --> F[Forecasting]
    A --> N[E-mail, SMS, WhatsApp]
  end
  A -- "HTTPS and WebSocket" --> W[React dashboard]
```

## The five layers

| Layer | What it is | Where |
|---|---|---|
| Sense | Load cells, HX711, RC522, SHT30 | `hardware/` |
| Edge | Portable C++ core, used unchanged by ESP32, STM32 and the simulator | `firmware/lib/stocksense_core` |
| Connect | MQTT 3.1.1, TLS 1.2 or later, quality of service 1 | `firmware/src/net.cpp`, `deploy/` |
| Cloud | One API process, PostgreSQL, Mosquitto, Caddy | `backend/` |
| Insight | Dashboard, forecasts, alerts, reports | `web/`, `backend/app/analytics` |

## Decisions that matter

**Everything goes through the flash queue.** The sensing task never talks to the network. It writes a 64-byte record to flash, and the network task sends it. A record is only marked as sent after the broker confirms it. This gives the same behaviour online and offline, and there is no separate "sync" code to get wrong.

**No message is counted twice.** Quality of service 1 can deliver a message again. Every record has a sequence number, and the server stores each pair of node and number once.

**Nothing is lost when the server stops.** The server confirms a message to the broker only after the database has stored it.

**The simulator runs the real core.** It replaces the load cell and the radio, and nothing else. A bug in filtering or event detection shows up in the demo and in the tests.

**One API process.** Live updates and sign-in limits are kept in memory, which keeps a single-VPS installation simple. To run several processes, move these two to Redis.

## What happens when somebody takes stock

```mermaid
sequenceDiagram
  participant P as Person
  participant N as Node
  participant B as Broker
  participant S as Server
  participant D as Dashboard
  P->>N: takes 20 boxes, no card
  N->>N: buzzer, about 50 ms after the weight drops
  N->>N: weight settles, record written to flash
  N->>B: event, QoS 1
  B-->>N: confirmed, record marked as sent
  B->>S: event
  S->>S: movement and alert stored
  S->>D: live update
  S->>P: e-mail, SMS or WhatsApp to the manager
```

## Security

| Part | Protection |
|---|---|
| Node to server | TLS with certificate check. Private or public certificate authority |
| Node identity | One-time claim code, then a random login for that node only. The broker lets it use only its own topics |
| Updates | ECDSA P-256 signature checked before download, SHA-256 after. A new version that cannot reach the cloud is rolled back |
| People | Argon2 passwords, sign-in limit, three roles, sessions end when the password changes |
| Companies | Every query is limited to the signed-in company. Tested with a second company |
| Traces | Every change by a person is in the audit log |

Not switched on in this release: ESP32 secure boot and flash encryption. Both burn one-way fuses, so turn them on during production, not on development boards. Until then, someone who opens a node can read its Wi-Fi password and broker login from flash.
