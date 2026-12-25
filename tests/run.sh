#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p work/shim
for name in Arduino_LED_Matrix Arduino_Modulino Arduino_RouterBridge; do touch "work/shim/$name.h"; done
clang++ -std=c++17 -Iwork/shim -Wall -Wextra tests/Panel.cpp -o work/test-panel
work/test-panel
work/test-panel --no-modules
swiftc mac/Receiver.swift tests/SwiftTest.swift -o work/test-swift
work/test-swift
python3 tests/test_receiver.py
python3 tests/installer.py
if [ -x work/dbus-1.14.10/bus/dbus-daemon ]; then
  python3 tests/bus_integration.py work/dbus-1.14.10/bus/dbus-daemon
elif command -v dbus-daemon >/dev/null; then
  python3 tests/bus_integration.py
else
  echo 'SKIP optional private D-Bus test (dbus-daemon not installed)'
fi
