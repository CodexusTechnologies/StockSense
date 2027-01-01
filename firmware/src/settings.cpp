#include "settings.h"

#include <Preferences.h>
#include <esp_mac.h>

Settings settings;
static constexpr const char* NS = "stocksense";

void Settings::load() {
  uint8_t mac[6];
  esp_read_mac(mac, ESP_MAC_WIFI_STA);
  char id[20];
  snprintf(id, sizeof id, "SS-%02X%02X%02X%02X%02X%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
  Preferences p;
  p.begin(NS, true);
  auto str = [&](const char* k, const char* d = "") { return p.isKey(k) ? p.getString(k) : String(d); };
  device_id = str("id", id);
  tenant = str("tenant"); site = str("site");
  wifi_ssid = str("ssid"); wifi_pass = str("pass");
  server = str("server"); claim = str("claim");
  mqtt_host = str("mhost"); mqtt_user = str("muser"); mqtt_pass = str("mpass");
  ca_pem = str("ca"); ota_pubkey_pem = str("otapub");
  mqtt_port = p.getUShort("mport", 8883);
  // Structures are versioned by size: a layout change falls back to defaults.
  if (p.isKey("ch") && p.getBytesLength("ch") == sizeof ch) p.getBytes("ch", ch, sizeof ch);
  if (p.isKey("chon") && p.getBytesLength("chon") == sizeof ch_on) p.getBytes("chon", ch_on, sizeof ch_on);
  if (p.isKey("node") && p.getBytesLength("node") == sizeof node) p.getBytes("node", &node, sizeof node);
  nbadges = p.getUChar("nb", 0);
  if (nbadges > stocksense::kMaxBadges) nbadges = 0;
  if (nbadges) p.getBytes("badges", badges, nbadges * sizeof badges[0]);
  p.end();
}

void Settings::saveNetwork() {
  Preferences p;
  p.begin(NS, false);
  p.putString("id", device_id); p.putString("tenant", tenant); p.putString("site", site);
  p.putString("ssid", wifi_ssid); p.putString("pass", wifi_pass);
  p.putString("server", server); p.putString("claim", claim);
  p.putString("mhost", mqtt_host); p.putString("muser", mqtt_user); p.putString("mpass", mqtt_pass);
  p.putString("ca", ca_pem); p.putString("otapub", ota_pubkey_pem);
  p.putUShort("mport", mqtt_port);
  p.end();
}

void Settings::saveChannels() {
  Preferences p;
  p.begin(NS, false);
  p.putBytes("ch", ch, sizeof ch);
  p.putBytes("chon", ch_on, sizeof ch_on);
  p.end();
}

void Settings::saveNode() {
  Preferences p;
  p.begin(NS, false);
  p.putBytes("node", &node, sizeof node);
  p.putUChar("nb", nbadges);
  if (nbadges) p.putBytes("badges", badges, nbadges * sizeof badges[0]);
  p.end();
}

void Settings::factoryReset() {
  Preferences p;
  p.begin(NS, false);
  p.clear();
  p.end();
}

uint32_t Settings::lastEpoch() {
  Preferences p;
  p.begin("clock", true);
  const uint32_t t = p.getUInt("t", 1767225600);  // not before 2026-01-01
  p.end();
  return t;
}
void Settings::storeEpoch(uint32_t t) {
  Preferences p;
  p.begin("clock", false);
  p.putUInt("t", t);
  p.end();
}
