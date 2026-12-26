# Host build of the device logic: unit tests and the simulator.
#   make test   build and run the unit tests
#   make sim    build the simulator that talks to the real server
CXX ?= g++
CXXFLAGS ?= -std=c++17 -O1 -g -Wall -Wextra -Wpedantic
CORE := $(wildcard lib/aquazone_core/src/*.cpp)
INCLUDES := -Ilib/aquazone_core/src -Itest
BUILD := build

all: test sim

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/core_tests: $(CORE) test/test_core.cpp test/minitest.h | $(BUILD)
	$(CXX) $(CXXFLAGS) $(INCLUDES) $(CORE) test/test_core.cpp -o $@

$(BUILD)/aquazone-sim: $(CORE) $(wildcard host/*.cpp host/*.h) | $(BUILD)
	$(CXX) $(CXXFLAGS) $(INCLUDES) -Ihost $(CORE) $(wildcard host/*.cpp) -o $@

test: $(BUILD)/core_tests
	./$(BUILD)/core_tests

sim: $(BUILD)/aquazone-sim

clean:
	rm -rf $(BUILD)

.PHONY: all test sim clean
