#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p work/shim
for name in Arduino_LED_Matrix Arduino_Modulino; do touch "work/shim/$name.h"; done
libs=work/user/libraries
clang++ -std=c++17 -Iwork/shim -Itests/host -Wall -Wextra \
  -isystem "$libs/Arduino_RPClite/src" -isystem "$libs/MsgPack" \
  -isystem "$libs/ArxContainer" -isystem "$libs/ArxTypeTraits" -isystem "$libs/DebugLog" \
  tests/Panel.cpp -o work/test-panel
work/test-panel
work/test-panel --no-modules
swiftc mac/Receiver.swift tests/SwiftTest.swift -o work/test-swift
work/test-swift
python3 tests/test_receiver.py
python3 tests/installer.py
python3 tests/board_shell.py
bus="${DBUS_DAEMON:-$(command -v dbus-daemon || true)}"
if [[ -x work/dbus-1.14.10/bus/dbus-daemon && -z "$bus" ]]; then
  bus=work/dbus-1.14.10/bus/dbus-daemon
fi
router="${ARDUINO_ROUTER_BIN:-$(command -v arduino-router || true)}"
if [[ -x "$bus" ]]; then
  python3 tests/bus_integration.py "$bus"
else
  echo 'SKIP private D-Bus test (set DBUS_DAEMON)'
fi
if [[ -x "$router" ]]; then
  python3 tests/router_integration.py "$router"
  if [[ -x "$bus" ]]; then python3 tests/bus_integration.py "$bus" "$router"; fi
else
  echo 'SKIP actual router (set ARDUINO_ROUTER_BIN)'
fi
