# System requirements

The state column says how far each requirement is proven today:
**tested** = an automated test covers it, **built** = finished and checked on screen or by simulation, **needs hardware** = can only be proven on a physical unit.

## Sensing

| ID | Requirement | State |
|---|---|---|
| FR-SENS-01 | Continuous weighing with a 24-bit differential converter (HX711) | needs hardware |
| FR-SENS-02 | Filtering on the node: 5-sample median and adaptive moving average | tested |
| FR-SENS-03 | Quantity = net weight / unit weight, rounded to whole units | tested |
| FR-SENS-04 | RFID tag or QR code links a bin to its item | built |
| FR-SENS-05 | Temperature and humidity (SHT30) | built, needs hardware |

## Node

| ID | Requirement | State |
|---|---|---|
| FR-EDGE-01 | Every addition and removal recorded with time, quantity and staff card | tested |
| FR-EDGE-02 | Local alarm for unauthorised, bulk and after-hours removal, heat and humidity | tested |
| FR-EDGE-03 | Records stored in flash while offline | tested |
| FR-EDGE-04 | Automatic delivery, in order, when the network returns | tested |

## Cloud and dashboard

| ID | Requirement | State |
|---|---|---|
| FR-CLD-01 | MQTT over TLS, one login per node, each limited to its own topics | tested |
| FR-CLD-02 | English, Sinhala and Tamil | built. Settings forms are in English |
| FR-CLD-03 | Demand forecast, run-out date, reorder point and quantity | tested |
| FR-CLD-04 | Alerts by e-mail, SMS and WhatsApp | tested against stand-in gateways. Needs your gateway accounts |
| FR-CLD-05 | Live stock, movements, alerts and climate for many sites | tested |
| FR-CLD-06 | Wi-Fi set-up from a phone | built, needs hardware |
| FR-CLD-07 | Signed over-the-air updates with automatic rollback | server side tested, node side needs hardware |

## Targets

| ID | Target | See |
|---|---|---|
| Accuracy | Within 1 % after calibration | [Test report](09-test-report.md) |
| Latency | Alert on screen within 5 s, goal 2 s | [Test report](09-test-report.md) |
| Delivery | At least 99 %, nothing lost in a short outage | [Test report](09-test-report.md) |
| Offline store | 10,000 records | [Test report](09-test-report.md) |
| Battery | 8 hours | [Hardware](05-hardware.md) |
| Forecast | Run-out error under 15 % | [Analytics](07-analytics.md) |
| Cost | Node under LKR 12,000 | [Hardware](05-hardware.md) |

## Power and environment

| ID | Requirement |
|---|---|
| PWR-01 | 5 V input by USB-C or screw terminal, with fuse, surge clamp and reverse-polarity protection |
| PWR-02 | Single-cell Li-ion backup with load sharing and no restart at switch-over |
| PWR-03 | At least 8 hours on battery, and an outage event sent at once |
| PWR-04 | At most 2.5 W peak |
| ENV-01 | 0 to 50 °C. Charging stops by itself above about 45 °C cell temperature |
| ENV-02 | 10 to 90 % relative humidity, non-condensing |
| ENV-03 | Splash and dust resistant housing. IP54 is the aim and needs a laboratory test |
| ENV-04 | Rubber feet and filtering against floor vibration |
