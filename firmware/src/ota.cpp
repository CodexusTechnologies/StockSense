#include "ota.h"

#include <esp_crt_bundle.h>
#include <esp_http_client.h>
#include <esp_ota_ops.h>
#include <esp_task_wdt.h>
#include <mbedtls/base64.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>

#include "settings.h"

// Keep the bootloader's rollback armed until confirmIfPending() is called.
extern "C" bool verifyRollbackLater() { return true; }

namespace ota {

static bool signatureOk(const uint8_t digest[32], const char* b64) {
  if (!settings.ota_pubkey_pem.length() || !b64) return false;
  uint8_t sig[128];
  size_t n = 0;
  if (mbedtls_base64_decode(sig, sizeof sig, &n, (const uint8_t*)b64, strlen(b64))) return false;
  mbedtls_pk_context pk;
  mbedtls_pk_init(&pk);
  const bool ok =
      !mbedtls_pk_parse_public_key(&pk, (const uint8_t*)settings.ota_pubkey_pem.c_str(), settings.ota_pubkey_pem.length() + 1) &&
      !mbedtls_pk_verify(&pk, MBEDTLS_MD_SHA256, digest, 32, sig, n);
  mbedtls_pk_free(&pk);
  return ok;
}

String install(const char* url, const char* sha_hex, const char* sig) {
  if (!url || strncmp(url, "https://", 8)) return "url must use https";
  if (!sha_hex || strlen(sha_hex) != 64) return "sha256 missing";
  uint8_t want[32];
  for (int i = 0; i < 32; i++) { char b[3] = {sha_hex[2 * i], sha_hex[2 * i + 1], 0}; want[i] = (uint8_t)strtoul(b, nullptr, 16); }
  if (!signatureOk(want, sig)) return "signature rejected";  // refuse before downloading

  const esp_partition_t* part = esp_ota_get_next_update_partition(nullptr);
  if (!part) return "no update slot";
  esp_http_client_config_t cfg = {};
  cfg.url = url;
  cfg.timeout_ms = 15000;
  cfg.buffer_size = 2048;
  if (settings.ca_pem.length()) cfg.cert_pem = settings.ca_pem.c_str();
  else cfg.crt_bundle_attach = esp_crt_bundle_attach;
  esp_http_client_handle_t h = esp_http_client_init(&cfg);
  if (!h) return "http init failed";

  String err;
  esp_ota_handle_t ota = 0;
  bool open = false;
  mbedtls_sha256_context sha;
  mbedtls_sha256_init(&sha);
  mbedtls_sha256_starts(&sha, 0);
  do {
    if (esp_http_client_open(h, 0) != ESP_OK) { err = "download failed"; break; }
    const int64_t len = esp_http_client_fetch_headers(h);
    if (esp_http_client_get_status_code(h) != 200) { err = "server answered " + String(esp_http_client_get_status_code(h)); break; }
    if (len > (int64_t)part->size) { err = "image too large"; break; }
    if (esp_ota_begin(part, OTA_WITH_SEQUENTIAL_WRITES, &ota) != ESP_OK) { err = "flash begin failed"; break; }
    open = true;
    static uint8_t buf[2048];
    int n;
    int64_t got = 0;
    while ((n = esp_http_client_read(h, (char*)buf, sizeof buf)) > 0) {
      mbedtls_sha256_update(&sha, buf, n);
      if (esp_ota_write(ota, buf, n) != ESP_OK) { err = "flash write failed"; break; }
      got += n;
      esp_task_wdt_reset();
    }
    if (!err.length() && (n < 0 || (len > 0 && got != len))) err = "download cut short";
    if (err.length()) break;
    uint8_t digest[32];
    mbedtls_sha256_finish(&sha, digest);
    if (memcmp(digest, want, 32)) { err = "checksum mismatch"; break; }
    open = false;
    if (esp_ota_end(ota) != ESP_OK) { err = "image invalid"; break; }
    if (esp_ota_set_boot_partition(part) != ESP_OK) err = "cannot select new image";
  } while (false);
  if (open) esp_ota_abort(ota);
  mbedtls_sha256_free(&sha);
  esp_http_client_cleanup(h);
  return err;
}

void confirmIfPending() {
  esp_ota_img_states_t st;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &st) == ESP_OK && st == ESP_OTA_IMG_PENDING_VERIFY)
    esp_ota_mark_app_valid_cancel_rollback();
}
}  // namespace ota
