#!/bin/sh
# Boot the compiled self-test image in Espressif's QEMU and check its verdict.
# Usage: tests/run_qemu.sh path/to/qemu-system-xtensa
set -e
cd "$(dirname "$0")/.."
B=.pio/build/selftest; F=build/flash.bin; mkdir -p build
BOOT0=$(find "${PLATFORMIO_CORE_DIR:-$HOME/.platformio}/packages/framework-arduinoespressif32/tools/partitions" -name boot_app0.bin | head -1)
dd if=/dev/zero bs=1M count=4 2>/dev/null | tr '\000' '\377' > $F
put() { dd if="$1" of=$F bs=4096 seek=$(($2 / 4096)) conv=notrunc 2>/dev/null; }
put $B/bootloader.bin 4096; put $B/partitions.bin 32768; put "$BOOT0" 57344; put $B/firmware.bin 65536
# QEMU emulates both cores on a busy host, and ESP-IDF's start-up cache check
# occasionally trips before setup() is reached, so allow a few boots.
for TRY in 1 2 3 4; do
  timeout 100 "$1" -nographic -machine esp32 -drive file=$F,if=mtd,format=raw > build/qemu.log 2>&1 &
  P=$!
  for _ in $(seq 95); do grep -q 'SELFTEST' build/qemu.log && break; kill -0 $P 2>/dev/null || break; sleep 1; done
  kill $P 2>/dev/null || true; wait $P 2>/dev/null || true
  grep -q SELFTEST build/qemu.log && break
  echo "boot $TRY did not reach the self-test, retrying"
done
sed -n '/StockSense node/,$p' build/qemu.log | grep -v nvs_open
grep -q 'SELFTEST.*PASS' build/qemu.log
