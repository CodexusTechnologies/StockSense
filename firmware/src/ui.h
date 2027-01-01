// OLED, status LEDs, buzzer and the push button.
#pragma once
#include <stdint.h>
namespace ui {
void begin();
void update(uint32_t ms);          // call about every 50 ms
enum class Press { None, Short, Long };
Press button(uint32_t ms);
}
