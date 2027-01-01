#include "net.h"

#include <ArduinoJson.h>
#include <DNSServer.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_crt_bundle.h>
#include <esp_http_client.h>
#include <esp_task_wdt.h>
#include <mqtt_client.h>

#include "app.h"
#include "flash_store.h"
#include "ota.h"
#include "settings.h"

using namespace stocksense;

namespace {

esp_mqtt_client_handle_t mqtt = nullptr;
volatile bool online = false;
String base;                       // stocksense/{tenant}/{site}/{device}
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

// Records sent but not yet confirmed by the broker.
struct Flight { int msg_id; uint32_t slot; uint32_t sent_ms; bool used, done; };
constexpr int kWindow = 12;
Flight flight[kWindow];
int early_ack[8]; uint8_t early_i = 0;   // PUBACK that overtook our bookkeeping

QueueHandle_t commands;                  // char* payloads, freed by the worker

String topic(const char* leaf) { return base + "/" + leaf; }

void onMqtt(void*, esp_event_base_t, int32_t id, void* data) {
  auto* e = (esp_mqtt_event_handle_t)data;
  static char* part = nullptr;
  switch ((esp_mqtt_event_id_t)id) {
    case MQTT_EVENT_CONNECTED: {
      online = true;
      app::link = app::Link::Online;
      esp_mqtt_client_subscribe(mqtt, topic("cmd").c_str(), 1);
      JsonDocument d;
      d["device_id"] = settings.device_id; d["status"] = "online"; d["firmware_version"] = FW_VERSION;
      d["ip"] = WiFi.localIP().toString(); d["rssi_dbm"] = WiFi.RSSI(); d["queue_capacity"] = store::capacity();
      String s; serializeJson(d, s);
      esp_mqtt_client_enqueue(mqtt, topic("status").c_str(), s.c_str(), 0, 1, 1, true);
      ota::confirmIfPending();
      break;
    }
    case MQTT_EVENT_DISCONNECTED:
      online = false;
      if (app::link == app::Link::Online) app::link = app::Link::Wifi;
      break;
    case MQTT_EVENT_PUBLISHED: {
      portENTER_CRITICAL(&mux);
      bool hit = false;
      for (auto& f : flight) if (f.used && f.msg_id == e->msg_id) { f.done = true; hit = true; }
      if (!hit) { early_ack[early_i] = e->msg_id; early_i = (early_i + 1) % 8; }
      portEXIT_CRITICAL(&mux);
      break;
    }
    case MQTT_EVENT_DATA:
      if (e->total_data_len > 6144) break;                       // refuse oversized commands
      if (e->current_data_offset == 0) { free(part); part = (char*)calloc(1, e->total_data_len + 1); }
      if (!part) break;
      memcpy(part + e->current_data_offset, e->data, e->data_len);
      if (e->current_data_offset + e->data_len == e->total_data_len) {
        if (xQueueSend(commands, &part, 0) != pdTRUE) free(part);
        part = nullptr;
      }
      break;
    default: break;
  }
}

void startMqtt() {
  base = "stocksense/" + settings.tenant + "/" + settings.site + "/" + settings.device_id;
  static String uri, will_topic, will;
  const bool tls = settings.mqtt_port != 1883;
  uri = String(tls ? "mqtts://" : "mqtt://") + settings.mqtt_host + ":" + settings.mqtt_port;
  will_topic = topic("status");
  will = "{\"device_id\":\"" + settings.device_id + "\",\"status\":\"offline\",\"reason\":\"CONNECTION_LOST\"}";
  esp_mqtt_client_config_t c = {};
  c.broker.address.uri = uri.c_str();
  if (tls) {
    if (settings.ca_pem.length()) c.broker.verification.certificate = settings.ca_pem.c_str();
    else c.broker.verification.crt_bundle_attach = esp_crt_bundle_attach;
  }
  c.credentials.client_id = settings.device_id.c_str();
  if (settings.mqtt_user.length()) {
    c.credentials.username = settings.mqtt_user.c_str();
    c.credentials.authentication.password = settings.mqtt_pass.c_str();
  }
  c.session.last_will.topic = will_topic.c_str();
  c.session.last_will.msg = will.c_str();
  c.session.last_will.qos = 1;
  c.session.last_will.retain = 1;
  c.session.keepalive = 20;
  c.network.reconnect_timeout_ms = 3000;
  c.buffer.size = 2048;
  c.buffer.out_size = 2048;
  mqtt = esp_mqtt_client_init(&c);
  esp_mqtt_client_register_event(mqtt, (esp_mqtt_event_id_t)ESP_EVENT_ANY_ID, onMqtt, nullptr);
  esp_mqtt_client_start(mqtt);
}

// Move records from flash to the broker. A record is only marked as sent after
// the broker's PUBACK, so a lost connection never loses data. The server drops
// duplicates by (device, seq).
void deliver() {
  const uint32_t now = millis();
  for (auto& f : flight) {
    portENTER_CRITICAL(&mux);
    if (f.used && !f.done) for (int& a : early_ack) if (a && a == f.msg_id) { f.done = true; a = 0; }
    const bool done = f.used && f.done;
    const bool stale = f.used && !f.done && (!online || now - f.sent_ms > 20000);
    portEXIT_CRITICAL(&mux);
    if (done) { store::ack(f.slot); f.used = false; }
    else if (stale) f.used = false;
  }
  if (!online) return;
  uint32_t i = 0;
  for (auto& f : flight) {
    if (f.used) continue;
    Record r; uint32_t slot;
    for (;; i++) {
      if (!store::peek(i, r, slot)) return;
      bool busy = false;
      for (auto& g : flight) busy |= g.used && g.slot == slot;
      if (!busy) break;
    }
    static char json[1024];
    const int n = recordToJson(r, settings.device_id.c_str(), FW_VERSION, nullptr, store::pending(), WiFi.RSSI(), json, sizeof json);
    if (!n) { store::ack(slot); continue; }
    const int id = esp_mqtt_client_publish(mqtt, topic(recordTopicSuffix(r)).c_str(), json, n, 1, 0);
    if (id < 0) return;
    portENTER_CRITICAL(&mux);
    f = {id, slot, now, true, false};
    portEXIT_CRITICAL(&mux);
    i++;
  }
}

bool parseUid(const char* hex, Uid& u) {
  const size_t n = hex ? strlen(hex) : 0;
  if (n < 8 || n > 14 || n % 2) return false;
  u.len = n / 2;
  for (int i = 0; i < u.len; i++) { char b[3] = {hex[2 * i], hex[2 * i + 1], 0}; u.b[i] = (uint8_t)strtoul(b, nullptr, 16); }
  return true;
}

void respond(const char* cmd_id, bool ok, const String& detail) {
  JsonDocument d;
  d["command_id"] = cmd_id; d["device_id"] = settings.device_id;
  d["status"] = ok ? "ok" : "error"; d["detail"] = detail;
  String s; serializeJson(d, s);
  esp_mqtt_client_publish(mqtt, topic("cmd/response").c_str(), s.c_str(), 0, 1, 0);
}

void handle(char* payload) {
  JsonDocument d;
  if (deserializeJson(d, payload)) return;
  const char* id = d["command_id"] | "";
  const String action = d["action"] | "";
  JsonVariant p = d["parameters"];
  const int ch = (p["channel"] | 1) - 1;
  const bool ch_ok = ch >= 0 && ch < kChannels;

  if (action == "TARE_SCALE" || action == "CALIBRATE") {
    bool ok = false;
    if (ch_ok) {
      app::Lock l;
      ok = action == "TARE_SCALE" ? app::node.channel(ch).tare() : app::node.channel(ch).calibrate(p["known_reference_weight_g"] | 0.0f);
      if (ok) { settings.ch[ch] = app::node.channel(ch).config(); settings.saveChannels(); }
    }
    respond(id, ok, ok ? "scale updated" : "needs a steady load, and a reference mass for calibration");
  } else if (action == "SET_CONFIG") {
    for (JsonVariant c : p["channels"].as<JsonArray>()) {
      const int i = (c["channel"] | 0) - 1;
      if (i < 0 || i >= kChannels) continue;
      ChannelConfig& k = settings.ch[i];
      settings.ch_on[i] = c["enabled"] | settings.ch_on[i];
      k.unit_weight_g = c["unit_weight_g"] | k.unit_weight_g;
      k.capacity_g = c["capacity_g"] | k.capacity_g;
      k.min_qty = c["min_qty"] | k.min_qty;
      k.bulk_qty = c["bulk_qty"] | k.bulk_qty;
      k.temp_coeff_g_per_c = c["temp_coeff_g_per_c"] | k.temp_coeff_g_per_c;
    }
    NodeConfig& n = settings.node;
    n.telemetry_interval_s = constrain(p["telemetry_interval_s"] | n.telemetry_interval_s, 5u, 3600u);
    n.auth_window_s = constrain(p["auth_window_s"] | n.auth_window_s, 5u, 600u);
    n.temp_max_c = p["temp_max_c"] | n.temp_max_c;
    n.hum_max_pct = p["hum_max_pct"] | n.hum_max_pct;
    n.open_hour = p["open_hour"] | n.open_hour;
    n.close_hour = p["close_hour"] | n.close_hour;
    n.tz_offset_min = p["tz_offset_min"] | n.tz_offset_min;
    n.require_badge = p["require_badge"] | n.require_badge;
    if (p["badges"].is<JsonArray>()) {
      settings.nbadges = 0;
      for (JsonVariant b : p["badges"].as<JsonArray>())
        if (settings.nbadges < kMaxBadges && parseUid(b.as<const char*>(), settings.badges[settings.nbadges])) settings.nbadges++;
    }
    settings.saveChannels(); settings.saveNode();
    app::applySettings();
    respond(id, true, "configuration saved");
  } else if (action == "IDENTIFY") {
    app::identify_until = millis() + 10000;
    respond(id, true, "blinking for 10 s");
  } else if (action == "REBOOT") {
    respond(id, true, "restarting");
    vTaskDelay(pdMS_TO_TICKS(1000));
    ESP.restart();
  } else if (action == "OTA_UPDATE") {
    respond(id, true, "downloading " + String(p["version"] | ""));
    const String err = ota::install(p["url"], p["sha256"], p["signature"]);
    respond(id, !err.length(), err.length() ? err : "installed, restarting");
    if (!err.length()) { vTaskDelay(pdMS_TO_TICKS(1500)); ESP.restart(); }
  } else {
    respond(id, false, "unknown action");
  }
}

// First contact: trade the one-time claim code for this node's own credentials.
// The server certificate is always verified, with the CA pasted in the setup
// page for private servers or the built-in public CA bundle otherwise.
bool provision() {
  if (!settings.server.length() || !settings.claim.length()) return false;
  esp_http_client_config_t cfg = {};
  const String url = settings.server + "/api/v1/provision";
  if (!url.startsWith("https://")) return false;
  cfg.url = url.c_str();
  cfg.method = HTTP_METHOD_POST;
  cfg.timeout_ms = 10000;
  if (settings.ca_pem.length()) cfg.cert_pem = settings.ca_pem.c_str();
  else cfg.crt_bundle_attach = esp_crt_bundle_attach;
  esp_http_client_handle_t h = esp_http_client_init(&cfg);
  if (!h) return false;
  JsonDocument q;
  q["device_id"] = settings.device_id; q["claim_code"] = settings.claim; q["firmware_version"] = FW_VERSION;
  String body; serializeJson(q, body);
  esp_http_client_set_header(h, "Content-Type", "application/json");
  String reply;
  bool ok = esp_http_client_open(h, body.length()) == ESP_OK && esp_http_client_write(h, body.c_str(), body.length()) == (int)body.length();
  if (ok) {
    esp_http_client_fetch_headers(h);
    ok = esp_http_client_get_status_code(h) == 200;
    char b[513]; int n;
    while (ok && reply.length() < 8192 && (n = esp_http_client_read(h, b, 512)) > 0) { b[n] = 0; reply += b; }
  }
  esp_http_client_cleanup(h);
  JsonDocument d;
  if (!ok || deserializeJson(d, reply)) return false;
  settings.tenant = d["tenant"].as<const char*>(); settings.site = d["site"].as<const char*>();
  settings.mqtt_host = d["mqtt"]["host"].as<const char*>(); settings.mqtt_port = d["mqtt"]["port"] | 8883;
  settings.mqtt_user = d["mqtt"]["username"].as<const char*>(); settings.mqtt_pass = d["mqtt"]["password"].as<const char*>();
  if (d["ca_pem"].is<const char*>()) settings.ca_pem = d["ca_pem"].as<const char*>();
  if (d["ota_public_key"].is<const char*>()) settings.ota_pubkey_pem = d["ota_public_key"].as<const char*>();
  settings.claim = "";          // single use
  settings.saveNetwork();
  return true;
}

// ------------------------------------------------------------------ setup page
WebServer* web = nullptr;
DNSServer* dns = nullptr;
volatile bool want_portal = false;

const char PAGE[] PROGMEM = R"HTML(<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>StockSense setup</title><style>body{font:16px system-ui;margin:0;background:#eef2f4;color:#14273a}main{max-width:26rem;margin:0 auto;padding:1.5rem}
h1{font-size:1.5rem;margin:.2rem 0 1rem}label{display:block;margin:1rem 0 .3rem;font-weight:600}input,select,textarea{width:100%;box-sizing:border-box;padding:.7rem;font:inherit;border:1px solid #8ea2b3;border-radius:6px;background:#fff}
button{margin-top:1.4rem;width:100%;padding:.9rem;font:600 1rem system-ui;color:#fff;background:#0b6b72;border:0;border-radius:6px}small{color:#4a6072}</style>
<main><h1>Connect this StockSense node</h1><small>Node ID: %ID%</small><form method="post" action="/save">
<label for="s">Wi-Fi network</label><input id="s" name="ssid" list="n" required maxlength="32"><datalist id="n">%NETS%</datalist>
<label for="p">Wi-Fi password</label><input id="p" name="pass" type="password" maxlength="63">
<label for="u">Server address</label><input id="u" name="server" type="url" placeholder="https://stock.example.lk" pattern="https://.*" value="%SERVER%" required>
<label for="c">Claim code</label><input id="c" name="claim" autocomplete="off" placeholder="From Settings, Add node" required>
<label for="a">Server certificate</label><textarea id="a" name="ca" rows="3" placeholder="Only for a private server: paste its CA certificate"></textarea>
<button>Save and connect</button></form></main></html>)HTML";

String escapeHtml(String s) { s.replace("&", "&amp;"); s.replace("<", "&lt;"); s.replace("\"", "&quot;"); return s; }

void openPortal() {
  if (web) return;
  app::link = app::Link::Setup;
  if (mqtt) { esp_mqtt_client_stop(mqtt); online = false; }
  WiFi.mode(WIFI_AP_STA);
  const String ssid = "StockSense-" + settings.device_id.substring(settings.device_id.length() - 4);
  // WPA2 key printed on the node label: last eight characters of the node ID
  WiFi.softAP(ssid.c_str(), settings.device_id.substring(settings.device_id.length() - 8).c_str());
  String nets;
  const int n = WiFi.scanNetworks();
  for (int i = 0; i < n && i < 20; i++) nets += "<option value=\"" + escapeHtml(WiFi.SSID(i)) + "\">";
  dns = new DNSServer; dns->start(53, "*", WiFi.softAPIP());
  web = new WebServer(80);
  web->on("/save", HTTP_POST, [] {
    settings.wifi_ssid = web->arg("ssid"); settings.wifi_pass = web->arg("pass");
    settings.server = web->arg("server"); settings.claim = web->arg("claim");
    while (settings.server.endsWith("/")) settings.server.remove(settings.server.length() - 1);
    settings.claim.trim();
    settings.ca_pem = web->arg("ca");
    settings.mqtt_host = ""; settings.mqtt_user = "";
    settings.saveNetwork();
    web->send(200, "text/html", "<meta name=viewport content='width=device-width'><h1>Saved</h1><p>The node is restarting and will connect to your server.</p>");
    delay(800); ESP.restart();
  });
  web->onNotFound([nets] {
    String s = FPSTR(PAGE);
    s.replace("%ID%", settings.device_id); s.replace("%NETS%", nets); s.replace("%SERVER%", escapeHtml(settings.server));
    web->send(200, "text/html; charset=utf-8", s);
  });
  web->begin();
}

void task(void*) {
  esp_task_wdt_add(nullptr);
  WiFi.persistent(false);
  WiFi.setAutoReconnect(true);
  if (!settings.hasWifi()) openPortal();
  else { WiFi.mode(WIFI_STA); WiFi.setHostname(settings.device_id.c_str()); WiFi.begin(settings.wifi_ssid.c_str(), settings.wifi_pass.c_str()); }
  bool sntp = false;
  uint32_t last_try = 0;
  for (;;) {
    esp_task_wdt_reset();
    if (want_portal) { want_portal = false; openPortal(); }
    if (web) { dns->processNextRequest(); web->handleClient(); vTaskDelay(pdMS_TO_TICKS(5)); continue; }
    const bool up = WiFi.status() == WL_CONNECTED;
    if (!up) { if (app::link != app::Link::Offline) app::link = app::Link::Offline; }
    else {
      if (app::link == app::Link::Offline) app::link = app::Link::Wifi;
      if (!sntp) { configTime(0, 0, "lk.pool.ntp.org", "pool.ntp.org", "time.google.com"); sntp = true; }
      bool est; app::epoch(est);
      // TLS needs a real clock to check certificate dates
      if (!mqtt && (!est || settings.mqtt_port == 1883) && (!last_try || millis() - last_try > 15000)) {
        last_try = millis();
        if (settings.provisioned() || provision()) startMqtt();
      }
    }
    if (mqtt) deliver();
    char* cmd;
    while (xQueueReceive(commands, &cmd, 0) == pdTRUE) { handle(cmd); free(cmd); }
    vTaskDelay(pdMS_TO_TICKS(online && store::pending() > 1 ? 10 : 50));
  }
}

}  // namespace

namespace net {
void startSetupPortal() { want_portal = true; }
void begin() {
  commands = xQueueCreate(4, sizeof(char*));
#ifdef STOCKSENSE_WOKWI
  settings.wifi_ssid = "Wokwi-GUEST"; settings.wifi_pass = "";
  settings.tenant = "wokwi"; settings.site = "demo";
  settings.mqtt_host = "test.mosquitto.org"; settings.mqtt_port = 1883; settings.mqtt_user = "";
  settings.tenant += String((uint32_t)esp_random(), HEX);   // unguessable topic on a public broker
  Serial.printf("topic: stocksense/%s/demo/%s/#\n", settings.tenant.c_str(), settings.device_id.c_str());
#endif
  xTaskCreatePinnedToCore(task, "net", 12288, nullptr, 2, nullptr, 0);
}
}  // namespace net
