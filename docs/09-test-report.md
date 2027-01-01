# Test report, release 1.0.0

Date: 1 January 2027. All results below were produced by running the software in this repository.

**What was not tested: physical hardware.** No board has been built yet, so weighing accuracy, battery life, radio range and the pilot are still open. [The hardware test plan](10-hardware-test-plan.md) covers them.

## Result against the targets

| Target | Goal | Result | How it was obtained |
|---|---|---|---|
| Accuracy after calibration | within 1 % | 0.31 % worst of 180 points | Simulated load cell with noise. Shows that the signal chain is good enough, not that a real cell is |
| Event to dashboard | under 5 s, goal 2 s | 0.8 s, worst of 20 also 0.8 s | Real core, real broker with TLS, real server, on one machine. Your Wi-Fi and internet add to this |
| Local alarm | 100 ms | 48 ms | Core test at 80 samples per second |
| Offline store | 10,000 records | 11,200 | Core test on simulated flash |
| Data delivery | 99 % | 100 % of 10,001 records | Backlog collected offline, then sent |
| Backlog speed | 50 per second | 807 per second | Simulated node on a PC. An ESP32 will be slower: measure it |
| Run-out forecast | under 15 % error | 7.6 % average | 90 simulated items, see [Analytics](07-analytics.md) |
| Dashboard load | 1.5 s | 0.3 s | Chrome, no cache, test machine |
| Firmware size | 70 % of the slot, limit 85 % | 78 % | Real build. Goal missed, limit met |
| Battery | 8 h | 27 h typical, 15 h worst case | Calculated |
| Switch to battery without restart | none | rail stays above 2.78 V | ngspice simulation |
| Cost per node | LKR 12,000 | LKR 11,050 | Estimate |

## What ran

| Suite | Checks | Result |
|---|---|---|
| Firmware core, with address and undefined-behaviour checkers | 35,606 | all passed |
| ESP32 image in Espressif's QEMU | start, flash queue, self-test | passed |
| STM32F401 image in QEMU | start, self-test | passed |
| Server, end to end | 20 scenarios | all passed |
| Analytics | 6 tests | all passed |
| Schematic, board and firmware agree | 279 pins, 60 nets | no difference |
| KiCad design rule check | whole board | 0 errors, 0 unconnected, 1 intended warning |
| Housing | 4 parts | closed solids, no collision |
| Dashboard | 15 views in 3 languages, light, dark and phone | no script errors, no sideways scrolling |

The ESP32 emulator sometimes needs a second start: its flash emulation trips a check in the chip maker's start-up code before our code runs. The test script retries.

### Server scenarios

Removal with and without a card. Low, empty and refilled. Bulk removal. Network cut. Server restart. Broker restart. Power cut and heat. Broken sensor. Silent node. Zero and calibrate from the dashboard. Repeated, damaged and forged messages. Node trying to read or write another node's data. Claim code used twice. Roles, and two companies kept apart. Too many sign-in attempts. Alerts in three languages by e-mail, SMS and WhatsApp (stand-in gateways). Live updates. Signed firmware. Orders, reports and hand counts. Wrong input.

## Bugs found and fixed while testing

| Found | Fix |
|---|---|
| Every telemetry message was treated as a repeat, so no stock was stored | Duplicate check reads the database's answer instead of a row count |
| The simulator could lock up when a confirmation arrived while sending | Callbacks only queue work |
| Installing more than ten nodes in ten minutes was refused | Only wrong claim codes count towards the limit |
| The boot scan of the queue was slow | Larger flash reads |
| Lid screws and plug opening did not fit the board | Housing corrected, collision check added |

## Not verified

- The Docker images could not be built here, because the image registry was out of reach. The compose file was checked for validity, and every service was run directly, outside Docker.
- TimescaleDB was not available. Tests ran on plain PostgreSQL 16. The server uses TimescaleDB when it finds it.
- Real SMS, WhatsApp and e-mail accounts.
- Wi-Fi set-up, RFID, display and over-the-air update on a real ESP32.
- The Wokwi circuit was written but not opened in Wokwi.
- Sinhala and Tamil texts need a check by native speakers.

Repeat everything with the commands in the [README](../README.md#test).
