#include "sensors.h"

#include <MFRC522.h>
#include <SPI.h>
#include <Wire.h>

#include "board.h"

namespace sensors {

static const int DT[3] = {pin::HX_DT1, pin::HX_DT2, pin::HX_DT3};
static MFRC522 rfid(pin::RFID_SS, pin::RFID_RST);
static bool fast = false, rfid_ok = false;
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static uint32_t last_ready[3] = {0};

void begin() {
  pinMode(pin::HX_SCK, OUTPUT);
  digitalWrite(pin::HX_SCK, LOW);
  pinMode(pin::HX_RATE, OUTPUT);
  setRate80(false);
  for (int p : DT) pinMode(p, INPUT_PULLUP);  // an empty socket reads "not ready"
  analogSetPinAttenuation(pin::MAINS_SENSE, ADC_11db);
  analogSetPinAttenuation(pin::BATT_SENSE, ADC_11db);
  Wire.begin(pin::I2C_SDA, pin::I2C_SCL, 400000);
  Wire.setTimeOut(20);
  SPI.begin(pin::SPI_SCK, pin::SPI_MISO, pin::SPI_MOSI, pin::RFID_SS);
  rfid.PCD_Init();
  const byte v = rfid.PCD_ReadRegister(MFRC522::VersionReg);
  rfid_ok = v != 0x00 && v != 0xFF;
}

void setRate80(bool on) { fast = on; digitalWrite(pin::HX_RATE, on); }
bool rate80() { return fast; }
bool rfidPresent() { return rfid_ok; }

bool readWeights(int32_t raw[3], bool ready[3], const bool enabled[3]) {
  // The converters share one clock, so wait until all working ones are ready.
  // A converter silent for 300 ms no longer holds the others back.
  const uint32_t now = millis();
  bool any = false, wait = false;
  for (int i = 0; i < 3; i++) {
    ready[i] = enabled[i] && digitalRead(DT[i]) == LOW;
    if (ready[i]) { any = true; last_ready[i] = now; }
    else if (enabled[i] && now - last_ready[i] < 300) wait = true;
  }
  if (!any || wait) return false;
  uint32_t v[3] = {0};
  for (int bit = 0; bit < 25; bit++) {     // 24 data bits + 1 = channel A, gain 128
    portENTER_CRITICAL(&mux);              // SCK high for > 60 us powers the chip down
    digitalWrite(pin::HX_SCK, HIGH);
    delayMicroseconds(1);
    if (bit < 24) for (int i = 0; i < 3; i++) v[i] = (v[i] << 1) | (uint32_t)digitalRead(DT[i]);
    digitalWrite(pin::HX_SCK, LOW);
    portEXIT_CRITICAL(&mux);
    delayMicroseconds(1);
  }
  for (int i = 0; i < 3; i++) raw[i] = (int32_t)(v[i] << 8) >> 8;  // sign-extend 24 bits
  return true;
}

static uint8_t crc8(const uint8_t* d, int n) {
  uint8_t c = 0xFF;
  while (n--) { c ^= *d++; for (int i = 0; i < 8; i++) c = c & 0x80 ? (c << 1) ^ 0x31 : c << 1; }
  return c;
}

bool readClimate(float& t, float& h) {
  for (uint8_t addr : {0x44, 0x45}) {
    Wire.beginTransmission(addr);
    Wire.write(0x24); Wire.write(0x00);    // single shot, high repeatability
    if (Wire.endTransmission() != 0) continue;
    vTaskDelay(pdMS_TO_TICKS(20));
    if (Wire.requestFrom((int)addr, 6) != 6) continue;
    uint8_t b[6];
    for (uint8_t& x : b) x = Wire.read();
    if (crc8(b, 2) != b[2] || crc8(b + 3, 2) != b[5]) continue;
    t = -45 + 175 * ((b[0] << 8 | b[1]) / 65535.0f);
    h = 100 * ((b[3] << 8 | b[4]) / 65535.0f);
    return true;
  }
  return false;
}

bool readBadge(stocksense::Uid& uid) {
  if (!rfid_ok || !rfid.PICC_IsNewCardPresent() || !rfid.PICC_ReadCardSerial()) return false;
  uid.len = rfid.uid.size > 7 ? 7 : rfid.uid.size;
  memset(uid.b, 0, sizeof uid.b);
  memcpy(uid.b, rfid.uid.uidByte, uid.len);
  rfid.PICC_HaltA();
  return true;
}

static float volts(int p, float div) {
  uint32_t mv = 0;
  for (int i = 0; i < 8; i++) mv += analogReadMilliVolts(p);
  return mv / 8000.0f * div;
}
float mainsVolts() { return volts(pin::MAINS_SENSE, MAINS_DIVIDER); }
float batteryVolts() { return volts(pin::BATT_SENSE, BATT_DIVIDER); }

}  // namespace sensors
