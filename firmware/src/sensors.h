// Drivers: three HX711 on one clock line, SHT3x climate sensor, MFRC522 reader,
// supply monitoring.
#pragma once
#include <Arduino.h>
#include <node_logic.h>

namespace sensors {
void begin();
void setRate80(bool fast);
bool rate80();
// Reads every enabled HX711 in one clock burst. ready[i] tells which answered.
bool readWeights(int32_t raw[3], bool ready[3], const bool enabled[3]);
bool readClimate(float& temp_c, float& hum_pct);
bool readBadge(stocksense::Uid& uid);
bool rfidPresent();
float mainsVolts();
float batteryVolts();
}  // namespace sensors
