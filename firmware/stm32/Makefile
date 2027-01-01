# STM32F401 proof of concept. Needs gcc-arm-none-eabi; `make qemu` also needs qemu-system-arm.
CORE := ../lib/stocksense_core/src
SRC := main.cpp $(CORE)/filter.cpp $(CORE)/bin_channel.cpp $(CORE)/flash_queue.cpp $(CORE)/node_logic.cpp
FLAGS := -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard -Os -std=c++17 -Wall -Wextra \
  -ffunction-sections -fdata-sections -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-use-cxa-atexit -DSTOCKSENSE_BAREMETAL -I$(CORE) \
  -T stm32f401.ld -nostartfiles --specs=nano.specs --specs=nosys.specs -Wl,--gc-sections $(if $(SELFTEST),-DSELFTEST)
OUT := ../build/stm32$(if $(SELFTEST),-selftest).elf

all: $(SRC)
	@mkdir -p ../build
	arm-none-eabi-g++ $(FLAGS) -o $(OUT) $(SRC) -lm
	arm-none-eabi-size $(OUT)
# QEMU has no F401 board. The netduinoplus2 (STM32F405) shares the peripherals used here.
qemu:
	$(MAKE) SELFTEST=1 all
	(timeout 10 qemu-system-arm -M netduinoplus2 -nographic -monitor none -serial null -serial stdio -kernel ../build/stm32-selftest.elf; true) | tee ../build/stm32.log
	grep -q 'SELFTEST PASS' ../build/stm32.log
.PHONY: all qemu
