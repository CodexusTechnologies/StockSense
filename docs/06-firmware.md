# Firmware

| Folder | Content |
|---|---|
| `firmware/lib/stocksense_core` | Filtering, calibration, event detection, flash queue, JSON. No Arduino code |
| `firmware/src` | ESP32 application: drivers, Wi-Fi, MQTT, updates, display |
| `firmware/stm32` | The same core on an STM32F401, without a vendor library |
| `firmware/tests` | 35,606 checks that run on a PC, and the emulator run |
| `firmware/wokwi` | Circuit for the Wokwi online simulator |

## From load cell to event

1. **Median of five samples** removes electrical spikes.
2. **Moving average** smooths the rest and speeds up when the weight really changes.
3. **Settled?** The last half second must stay within 60 % of the step limit.
4. **Step limit** is half of one unit, and never less than 0.02 % of the load cell's range (1 g for 5 kg).
5. **Movement** is reported when the settled weight differs from the last settled weight by more than the step limit.

Slow drift of the load cell is followed, but only up to half a unit. That way, somebody who takes stock very slowly is still noticed.

An early warning drives the buzzer before the weight has settled. At 80 samples per second it reacts in about 50 ms.

Very light items: 1 g is the smallest step a 5 kg cell can be trusted with. Items under about 2 g each are counted correctly in handfuls, but a single piece may go unnoticed.

## Flash queue

64-byte records in a 704 KB flash area: 11,200 records are always available, which is over 3 days of telemetry at one report every 30 s. The first design stored JSON text in a file system. Ten thousand of those would need about 5 MB, more than the whole flash chip.

A record is written, then marked valid, then marked sent, by clearing bits only. The tests cut the power at 429 different moments and lose nothing that was confirmed. When the queue is full, the oldest records are dropped.

The flash is used evenly. At one report every 30 s, each sector is erased about every four days, far below its rated life.

## Build

```sh
pio run -d firmware -e node -t upload     # ESP32
make -C firmware test sanitize            # core tests on a PC
make -C firmware/stm32 all qemu           # STM32 image, and a run in QEMU
pio run -d firmware -e selftest && firmware/tests/run_qemu.sh path/to/qemu-system-xtensa
```

| Image | Flash | RAM |
|---|---|---|
| ESP32 node | 1,283 KB of a 1,638 KB slot (78 %) | 53 KB (16 %) |
| STM32F401, core and one channel | 12 KB of 512 KB | 15 KB of 96 KB |

The flash use meets the 85 % limit and misses the 70 % goal. Most of it is Wi-Fi and TLS.

## Lights and button

| Sign | Meaning |
|---|---|
| Green on | Connected to the server |
| Green slow blink | Wi-Fi only, server not reached |
| Green fast blink | Set-up mode |
| Green off | No Wi-Fi. Counting and storing continue |
| Red on | Alarm, sensor fault, or "find it" |
| Red slow blink | On battery |
| Button, short press | Silence the buzzer. Zero the platforms that have no item yet |
| Button, 5 seconds | Set-up mode |

## Limits of the STM32 port

It is a proof of concept: one channel, no radio, and a queue in RAM. A product needs an external flash chip and a radio module.
