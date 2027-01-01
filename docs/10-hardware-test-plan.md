# Hardware test plan

Fill in this document with the first five boards. Nothing here has been done yet.

## 1. Bring-up, one board at a time

Current-limited supply at 5.0 V, 200 mA. Stop at the first wrong value.

| # | Step | Expected | Board 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|---|
| 1 | Look for solder bridges under a magnifier, U11 to U13 and U2 above all | none | | | | | |
| 2 | Resistance from 5 V, VSYS, +5V and 3V3 to GND, nothing plugged in | over 1 kΩ | | | | | |
| 3 | 5 V on J2, no battery, no ESP32 | below 20 mA | | | | | |
| 4 | Voltage on VIN, VSYS, +5V | 5.0, about 4.7, 5.1 V ± 0.15 | | | | | |
| 5 | Swap the supply wires for 2 seconds | 0 V on VIN, no heat | | | | | |
| 6 | Plug in the ESP32, load the firmware | Start text on the serial port, queue 11,200 | | | | | |
| 7 | Battery connected, 5 V on | Charge current about 600 mA | | | | | |
| 8 | Cell NTC replaced with 4.3 kΩ (hot cell) | Charging stops | | | | | |
| 9 | Remove 5 V, scope on +5V | No restart, no dip under 4.5 V | | | | | |
| 10 | Load cell on each input | Reading follows the hand | | | | | |
| 11 | RFID, display, SHT30, buzzer, lights, button | Work | | | | | |

## 2. Calibration and accuracy

Class M1 weights or better. Warm up for 15 minutes. Zero, calibrate at 2,000 g, then measure each weight rising and falling, three times.

| Weight | Up 1 | Up 2 | Up 3 | Down 1 | Down 2 | Down 3 | Worst error |
|---|---|---|---|---|---|---|---|
| 50 g | | | | | | | |
| 100 g | | | | | | | |
| 200 g | | | | | | | |
| 500 g | | | | | | | |
| 1,000 g | | | | | | | |
| 2,000 g | | | | | | | |
| 4,500 g | | | | | | | |

Pass: within 1 %. Repeat 500 g in the four corners of the platform.

## 3. Reliability

| Test | Method | Pass |
|---|---|---|
| Battery run | Full battery, unplug, one report every 30 s | 8 h or more, outage event received |
| Wi-Fi cut | Router off for 1 h and for 48 h, take stock meanwhile | All movements arrive, none twice |
| Power pulled during writing | 50 times, no battery | Starts each time, no lost confirmed record |
| Drift | 2 kg for 24 h at room temperature, then 10 to 45 °C | Under 0.5 % in 24 h |
| Humidity | 90 % at 40 °C for 48 h | Works, no corrosion |
| Vibration | Next to a running sewing machine for 8 h | No false movement |
| Overload | 150 % of capacity for 1 min | Accuracy unchanged |
| Update | Good image, wrong signature, image that cannot connect | Installed, refused, rolled back |
| Latency | Film hand and dashboard together, 20 removals | Under 5 s |
| Endurance | 14 days | 99.5 % of reports received |

## 4. Pilot, two weeks or longer

One shelf, 6 to 9 bins, a real shop or pharmacy.

1. Count by hand on day 0, set every bin, teach the staff for 15 minutes.
2. Count by hand every second day and enter it with "Enter a hand count".
3. Note every false alarm and every missed movement.
4. After two weeks compare: count error, false alarms per day, run-out date error, stock-outs avoided, minutes saved.
5. Ask the staff what annoyed them.

| Measure | Goal | Result |
|---|---|---|
| Bins with exact count | 95 % | |
| False alarms | under 1 per day and shelf | |
| Missed movements | under 1 % | |
| Run-out date error | under 15 % | |
