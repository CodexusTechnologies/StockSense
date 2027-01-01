// Signed over-the-air update. Returns an empty string on success.
#pragma once
#include <Arduino.h>
namespace ota {
String install(const char* url, const char* sha256_hex, const char* signature_b64);
void confirmIfPending();   // call once the new firmware has reached the cloud
}
