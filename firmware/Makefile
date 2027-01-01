# Host-side build of the portable core: unit tests and the simulator library.
CORE := lib/stocksense_core/src
SRC  := $(wildcard $(CORE)/*.cpp)
CXXFLAGS := -std=c++17 -O2 -Wall -Wextra -Werror -I$(CORE)

.PHONY: test lib sanitize clean
test: build/test_core
	./build/test_core
build/test_core: tests/test_core.cpp $(SRC) $(wildcard $(CORE)/*.h)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) -o $@ tests/test_core.cpp $(SRC)
sanitize:
	@mkdir -p build
	$(CXX) $(CXXFLAGS) -g -fsanitize=address,undefined -fno-sanitize-recover=all -o build/test_san tests/test_core.cpp $(SRC)
	./build/test_san
lib: build/libstocksense_core.so
build/libstocksense_core.so: $(SRC) $(wildcard $(CORE)/*.h)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) -shared -fPIC -o $@ $(SRC)
clean:
	rm -rf build
