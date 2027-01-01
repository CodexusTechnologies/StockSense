// StockSense core on STM32F401 (Nucleo-F401RE), bare metal, no vendor library.
// Proof of concept for the low-power variant: the same stocksense_core code as
// the ESP32 node weighs one channel and prints JSON records on USART2.
//
//   PB0  HX711 SCK     PB1  HX711 DT     PA2  USART2 TX, 115200 baud
//
// `make SELFTEST=1` replaces the HX711 with synthetic samples so the image can
// run in QEMU.
#include <math.h>
#include <string.h>

#include "node_logic.h"
using namespace stocksense;

#define REG(a) (*(volatile uint32_t*)(a))
namespace rcc { static volatile uint32_t& ahb1 = REG(0x40023830); static volatile uint32_t& apb1 = REG(0x40023840); }
struct Gpio { volatile uint32_t moder, otyper, ospeedr, pupdr, idr, odr, bsrr, lckr, afrl, afrh; };
static Gpio& gpioa = *(Gpio*)0x40020000;
static Gpio& gpiob = *(Gpio*)0x40020400;
struct Usart { volatile uint32_t sr, dr, brr, cr1, cr2, cr3, gtpr; };
static Usart& usart2 = *(Usart*)0x40004400;

static volatile uint32_t ticks = 0;
extern "C" void SysTick_Handler() { ticks = ticks + 1; }

static void putch(char c) { while (!(usart2.sr & 0x80)) {} usart2.dr = (uint8_t)c; }
static void print(const char* s) { while (*s) putch(*s++); }

static void init() {
  rcc::ahb1 = rcc::ahb1 | 0x3;                                  // GPIOA, GPIOB
  rcc::apb1 = rcc::apb1 | (1u << 17);                           // USART2
  gpioa.moder = (gpioa.moder & ~(3u << 4)) | (2u << 4);         // PA2 alternate
  gpioa.afrl = (gpioa.afrl & ~(0xFu << 8)) | (7u << 8);
  usart2.brr = 139;                                             // 16 MHz HSI / 115200
  usart2.cr1 = (1u << 13) | (1u << 3);
  gpiob.moder = (gpiob.moder & ~0xFu) | 1u;                     // PB0 out, PB1 in
  gpiob.pupdr = (gpiob.pupdr & ~0xFu) | (1u << 2);
  REG(0xE000E014) = 16000 - 1;                                  // SysTick 1 ms
  REG(0xE000E018) = 0;
  REG(0xE000E010) = 7;
}

[[maybe_unused]] static bool hx711(int32_t& raw) {
  if (gpiob.idr & 2u) return false;
  uint32_t v = 0;
  for (int i = 0; i < 25; i++) {
    __asm volatile("cpsid i");                                  // keep the pulse under 60 us
    gpiob.bsrr = 1u;
    for (int d = 0; d < 6; d++) __asm volatile("nop");
    if (i < 24) v = (v << 1) | ((gpiob.idr >> 1) & 1u);
    gpiob.bsrr = 1u << 16;
    __asm volatile("cpsie i");
    for (int d = 0; d < 6; d++) __asm volatile("nop");
  }
  raw = (int32_t)(v << 8) >> 8;
  return true;
}

// The F401 has no small flash sectors to spare, so this build queues in RAM.
// A product would put the queue on an external SPI NOR chip.
struct RamQueue : FlashDevice {
  uint8_t m[3 * 4096];
  RamQueue() { memset(m, 0xFF, sizeof m); }
  uint32_t size() const override { return sizeof m; }
  bool read(uint32_t a, void* d, uint32_t l) override { memcpy(d, m + a, l); return true; }
  bool write(uint32_t a, const void* s, uint32_t l) override { for (uint32_t i = 0; i < l; i++) m[a + i] &= ((const uint8_t*)s)[i]; return true; }
  bool eraseSector(uint32_t a) override { memset(m + a, 0xFF, 4096); return true; }
};

int main() {
  init();
  print("\r\nStockSense core on STM32F401\r\n");
  static RamQueue ram;
  static FlashQueue queue(ram);
  static NodeLogic node;
  queue.begin();
  node.begin([](void*, Record& r) { queue.push(r); }, nullptr);
  ChannelConfig k;
  k.tare_counts = 84210; k.unit_weight_g = 65; k.min_qty = 5;
  node.channel(0).configure(k);
  node.setClock(1793025000, false);
  node.onPower(5.0f, 4.1f, 0);

  static char json[900];
  auto drain = [] {
    Record r; uint32_t slot; int n = 0;
    while (queue.peek(0, r, slot)) {
      if (recordToJson(r, "SS-STM32F401", "1.0.0", nullptr, queue.pending(), 0, json, sizeof json)) { print(json); print("\r\n"); n++; }
      queue.ack(slot);
    }
    return n;
  };

#ifdef SELFTEST
  uint32_t ms = 0;
  auto load = [&](float g, int n) { while (n--) { ms += 100; node.onSample(0, 84210 + (int32_t)((g + (float)(n % 3 - 1) * 0.1f) * 859.0f), ms); } };
  load(1950, 40); node.emitTelemetry();
  load(650, 40); node.emitTelemetry();
  const int n = drain();
  print(node.channel(0).quantity() == 10 && n == 3 ? "SELFTEST PASS\r\n" : "SELFTEST FAIL\r\n");
  for (;;) __asm volatile("wfi");
#else
  for (;;) {
    int32_t raw;
    if (hx711(raw)) node.onSample(0, raw, ticks);
    node.tick(ticks);
    drain();
    __asm volatile("wfi");   // sleep until the next millisecond
  }
#endif
}

// ------------------------------------------------------------------- start-up
extern "C" {
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;
extern void (*__init_array_start[])(); extern void (*__init_array_end[])();
void Reset_Handler() {
  REG(0xE000ED88) |= 0xF << 20;                                 // enable the FPU
  __asm volatile("dsb\nisb");
  for (uint32_t *s = &_sidata, *d = &_sdata; d < &_edata;) *d++ = *s++;
  for (uint32_t* d = &_sbss; d < &_ebss;) *d++ = 0;
  for (auto f = __init_array_start; f < __init_array_end; f++) (*f)();
  main();
}
void Default_Handler() { for (;;) {} }
__attribute__((section(".isr_vector"), used)) void (*const vectors[16])() = {
    (void (*)())&_estack, Reset_Handler, Default_Handler, Default_Handler, Default_Handler, Default_Handler, Default_Handler, nullptr,
    nullptr, nullptr, nullptr, Default_Handler, Default_Handler, nullptr, Default_Handler, SysTick_Handler};
}
void operator delete(void*) noexcept {}
void operator delete(void*, unsigned) noexcept {}
