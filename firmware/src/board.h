// Pin map of the StockSense node PCB, revision B. Keep in step with
// hardware/pcb/netlist.py, which is checked against this file by CI.
#pragma once
#include <stdint.h>

namespace pin {
constexpr int HX_SCK = 17;       // shared by all three HX711
constexpr int HX_DT1 = 16;
constexpr int HX_DT2 = 14;
constexpr int HX_DT3 = 27;
constexpr int HX_RATE = 25;      // low = 10 SPS, high = 80 SPS
constexpr int RFID_SS = 5;
constexpr int RFID_RST = 4;
constexpr int SPI_SCK = 18;
constexpr int SPI_MISO = 19;
constexpr int SPI_MOSI = 23;
constexpr int I2C_SDA = 21;
constexpr int I2C_SCL = 22;
constexpr int BUZZER = 26;
constexpr int LED_GREEN = 13;
constexpr int LED_RED = 33;
constexpr int BUTTON = 32;       // short press: tare, hold 5 s: Wi-Fi setup
constexpr int MAINS_SENSE = 34;  // 5 V input through 10k/10k
constexpr int BATT_SENSE = 35;   // cell voltage through 100k/100k
constexpr int CHARGE_STAT = 39;  // TP4056 CHRG, low while charging
}  // namespace pin

constexpr float MAINS_DIVIDER = 2.0f;
constexpr float BATT_DIVIDER = 2.0f;
