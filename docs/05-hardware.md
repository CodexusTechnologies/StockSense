# Hardware design, revision B

![Node board](../media/board-3d.png)

Files: `hardware/pcb` (KiCad project, Gerbers, drill, placement), `hardware/BOM.csv`, `hardware/enclosure` (OpenSCAD source and STL), `hardware/simulation` (ngspice).

**Status: designed, routed, rule-checked and simulated. Not yet manufactured.** Order one batch of five, follow the bring-up in [the hardware test plan](10-hardware-test-plan.md), and only then order more.

## Why revision A was replaced

Revision A was a schematic only. Checking it before layout showed faults that would have stopped the board from working:

| # | Fault in revision A | Effect | Revision B |
|---|---|---|---|
| 1 | The 5 V converter was fed from `12V_PROT`, not from the battery-backed rail `12V_IN` | The battery could never power the node | One system rail, fed by mains or battery |
| 2 | The reverse-polarity MOSFET was turned round: source to the input | With the supply reversed, its body diode passes about -4.4 V to the whole board (simulated) | Drain to the input. Simulated leakage is under 1 µV across the load |
| 3 | `RST` of the RFID reader was not connected | Reader stays in reset or behaves at random | GPIO4 |
| 4 | Both LEDs were wired straight to GPIO pins | Overcurrent, damaged pins | 1 kΩ in series |
| 5 | The charger was listed as a TP5100 for three cells | That chip charges one or two cells, and 12.6 V cannot be made from a 12 V input by stepping down | One cell, TP4056 |
| 6 | 12 V input and a 3-cell pack | Contradicted the brief and the requirements: 5 V input, single-cell Li-ion | 5 V by USB-C |
| 7 | No battery measurement | Battery level in the telemetry could not be real | Divider on GPIO35 |
| 8 | 100 µF sat on the sensed input | Power-cut detection more than a second late | Bulk capacitance moved behind the switch |
| 9 | Zener symbol with two pins on a three-pin package | Would not match the part | Part removed, not needed at 5 V |
| 10 | The parts list left out load cells, battery, charger and housing | Cost per node looked like LKR 5,251 | Full list below |

## Blocks

| Block | Design |
|---|---|
| Input | USB-C (5.1 kΩ on both CC lines) or screw terminal, 1.5 A resettable fuse, SMAJ5.0A clamp, AO3401A reverse-polarity switch |
| Charger | TP4056, 600 mA. The NTC in the pack stops charging below about 0 °C and above about 45 °C |
| Load sharing | Schottky diode from the input, AO3401A from the battery. The MOSFET's body diode carries the load until it switches on |
| 5.1 V | MT3608 boost converter, works from 2 V upwards |
| Controller | ESP32-DevKitC, 38 pin, on sockets. Easy to replace, no fine-pitch soldering |
| Weighing | Three HX711 on the board, one shared clock, selectable 10 or 80 samples per second, 100 Ω and 100 nF input filter, ferrite-filtered supply |
| Plug-in | RC522 reader, OLED, SHT30, and an 8-pin expansion header with a serial port for GSM or a barcode scanner |

### Pin map

| GPIO | Use | GPIO | Use |
|---|---|---|---|
| 16, 14, 27 | HX711 data 1, 2, 3 | 21, 22 | I²C data, clock |
| 17 | HX711 clock | 26 | Buzzer |
| 25 | HX711 speed | 13, 33 | Green, red LED |
| 5, 18, 19, 23 | SPI to RFID | 32 | Button |
| 4 | RFID reset | 34, 35 | Input and battery voltage |
| 2, 15 | Spare, on J7 | 39 | Charging |

`hardware/pcb/check_design.py` proves that the schematic, the board and `firmware/src/board.h` agree on every pin.

## Simulations

| Question | Result |
|---|---|
| Does the node restart when mains fails? | No. With a 3.6 V battery and a 2.5 W load the system rail dips to 2.78 V. The boost converter needs 2.0 V |
| Is a reversed supply blocked? | Yes, in revision B. In revision A the load sees -4.39 V |
| Load-cell filter | -3 dB at 1.3 kHz, -51 dB at 500 kHz, no effect on the weight signal |
| Battery life | About 27 h in normal use and 15 h worst case, calculated for two 2,600 mAh cells in parallel |

![Power switch-over](../hardware/simulation/power_path.png)

## Board

100 x 100 mm, 2 layers, 1.6 mm, smallest track 0.25 mm, smallest gap 0.2 mm, smallest hole 0.3 mm. Ground planes on both sides, no copper under the antenna. KiCad's rule check reports no errors and no unconnected pads. Its single warning is the larger holes we set under the charger on purpose.

Before ordering, have an engineer look at these points:

- The board was routed by an autorouter. The boost converter's switch node is about 16 mm long and passes two vias. It should work at this power, but shortening it by hand will reduce radio noise.
- The ESP32 module's antenna is at the board edge. Keep metal shelving at least 15 mm away from it.
- KiCad 7 has no command-line electrical rule check, so our own checks were used. Open the schematic in KiCad 8 or later and run its ERC once.

## Cost

Carried-over parts use the prices of the first parts list. The rest are our estimates for small quantities in Sri Lanka. **Get quotations before you set a selling price.**

| | LKR |
|---|---|
| Parts on the board | 3,980 |
| Load cell, reader, climate probe, display, battery, supply, PCB, housing | 7,070 |
| **One node with one weighing channel** | **11,050** |

This is inside the LKR 8,000 to 12,000 target. Each extra channel adds a load cell and platform.

## Housing

![Exploded view](../media/exploded-view.png)

Four printed parts: controller base and lid, platform base and top. PETG, 0.2 mm layers, 4 walls. About 350 g in total at 25 % infill (estimate).

- The platform top lands on four stops before the load cell bends too far. Set the 1.2 mm gap with washers.
- A skirt covers the load cell. The lid has a groove for 2 mm silicone cord.
- The reader sits behind a 1.2 mm thin window in the lid.
- Fit checks in software show no collision between the board, the base and the lid.

For humid stores, coat the assembled board with conformal coating. Keep it off the connectors and the SHT30.
