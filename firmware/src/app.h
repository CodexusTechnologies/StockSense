// Shared state between the sensing task (core 1) and the network task (core 0).
#pragma once
#include <Arduino.h>
#include <node_logic.h>

namespace app {
extern stocksense::NodeLogic node;
extern SemaphoreHandle_t node_lock;        // hold while touching `node`
struct Lock { Lock() { xSemaphoreTakeRecursive(node_lock, portMAX_DELAY); } ~Lock() { xSemaphoreGiveRecursive(node_lock); } };

enum class Link : uint8_t { Setup, Offline, Wifi, Online };
extern volatile Link link;
extern volatile uint32_t identify_until;   // blink and beep to help find the node
void applySettings();                      // copy settings into the running node
uint32_t epoch(bool& estimated);
}  // namespace app
