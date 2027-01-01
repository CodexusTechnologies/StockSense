// Everything the node has to remember, kept in NVS.
#pragma once
#include <Arduino.h>
#include <node_logic.h>

struct Settings {
  String device_id, tenant, site;
  String wifi_ssid, wifi_pass;
  String server;                       // https://host of the StockSense API
  String claim;                        // one-time claim code, erased after use
  String mqtt_host, mqtt_user, mqtt_pass, ca_pem, ota_pubkey_pem;
  uint16_t mqtt_port = 8883;
  stocksense::ChannelConfig ch[stocksense::kChannels];
  bool ch_on[stocksense::kChannels] = {true, false, false};
  stocksense::NodeConfig node;
  stocksense::Uid badges[stocksense::kMaxBadges];
  uint8_t nbadges = 0;

  bool hasWifi() const { return wifi_ssid.length(); }
  bool provisioned() const { return mqtt_host.length() && (mqtt_user.length() || mqtt_port == 1883); }
  void load();
  void saveNetwork();
  void saveChannels();
  void saveNode();
  void factoryReset();
  // Last known wall clock, used until SNTP answers after an offline reboot.
  static uint32_t lastEpoch();
  static void storeEpoch(uint32_t t);
};
extern Settings settings;
