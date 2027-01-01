<p align="center"><img src="web/public/icon.svg" width="72" alt=""></p>
<h1 align="center">StockSense</h1>
<p align="center"><b>Every bin knows what it holds.</b><br>Smart shelf and bin system that weighs, counts, warns and forecasts.<br>Made by CT Electronics, a division of Codexus Technologies, Sri Lanka.</p>

![Overview](media/screens/02-overview.png)

Each storage bin stands on a small weighing platform. A node turns weight into an exact count, notes who took what, and keeps working through power and internet cuts. The server shows every shelf live, warns by e-mail, SMS or WhatsApp, and says when to order and how much.

**[Watch the film](media/stocksense-film.mp4)** · [User manual](docs/user-manual.md) · [Install](docs/deployment.md) · [Datasheet](docs/pdf/StockSense-datasheet.pdf) · [Test report](docs/09-test-report.md)

## Where the project stands

| Part | State |
|---|---|
| Server, dashboard, forecasting, alerts | Complete and tested end to end |
| Node firmware (ESP32), STM32 proof of concept | Complete. Compiled and run in emulators |
| Board revision B, housing, parts list | Designed, checked and simulated. Ready for a first batch of five |
| Physical prototype, calibration, pilot | **Next step.** See the [hardware test plan](docs/10-hardware-test-plan.md) |

## Main features

- Live count for every bin, with fill level, across many sites
- Movement log with staff card, time, quantity and value
- Alarms for removal without a card, large or after-hours removal, low stock, expiry, heat, humidity, power cut and sensor faults
- 11,200 records stored on the node while offline, sent in order afterwards, never counted twice
- Run-out date with a range, reorder point and order quantity
- Loss and usage reports in PDF, Excel and CSV
- English, Sinhala and Tamil, light and dark, phone and desktop
- Signed updates over the air, calibration from the dashboard, QR labels

| | |
|---|---|
| ![Bin](media/screens/05-bin-detail.png) | ![Reorder](media/screens/09-reorder.png) |
| ![Sinhala](media/screens/03-overview-sinhala.png) | ![Reports](media/screens/10-reports.png) |
| ![Node](media/node-3d.png) | ![Board](media/board-3d.png) |

More in [`media/screens`](media/screens).

## Try it

Needs Docker.

```sh
./deploy/setup.sh localhost
docker compose --profile demo up -d --build
docker compose logs demo-data        # shows the sign-in
```

Open https://localhost:8443. Your browser warns about the private certificate, which is expected here.

## Folders

| Folder | Content |
|---|---|
| `firmware/` | Node firmware, portable core, STM32 port, tests |
| `hardware/` | KiCad project, Gerbers, parts list, housing, simulations |
| `backend/` | API, MQTT intake, forecasting, alerts, tests |
| `web/` | Dashboard |
| `simulator/` | Simulated nodes that run the real firmware core |
| `deploy/` | Certificates, broker and proxy settings, backup |
| `docs/` | [Market](docs/01-market-study.md), [requirements](docs/02-requirements.md), [architecture](docs/03-architecture.md), [MQTT](docs/04-mqtt.md), [hardware](docs/05-hardware.md), [firmware](docs/06-firmware.md), [analytics](docs/07-analytics.md), [risks](docs/08-risks.md), [test report](docs/09-test-report.md), [hardware test plan](docs/10-hardware-test-plan.md) |

## Test

```sh
make -C firmware test sanitize lib                   # firmware core
make -C firmware/stm32 qemu                          # STM32 image
(cd backend && python -m pytest)                     # server, needs PostgreSQL and mosquitto
(cd backend && python tests/kpi_report.py)           # measures the targets
(cd hardware/pcb && python3 check_design.py)         # schematic = board = firmware, needs KiCad
```

## Licence

MIT. See [LICENSE](LICENSE).
