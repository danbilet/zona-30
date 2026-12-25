#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
dest=field/Receiver.app/Contents
mkdir -p "$dest/MacOS" "$dest/Resources" work/Receiver.iconset
swift mac/Icon.swift work/Receiver.iconset
iconutil -c icns work/Receiver.iconset -o "$dest/Resources/Receiver.icns"
cat > "$dest/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIconFile</key><string>Receiver.icns</string>
<key>CFBundleName</key><string>Receiver</string>
<key>CFBundleIdentifier</key><string>ua.zona30.receiver</string>
<key>CFBundleExecutable</key><string>Receiver</string>
<key>CFBundleVersion</key><string>130</string>
<key>CFBundleShortVersionString</key><string>1.3.0</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>NSBluetoothAlwaysUsageDescription</key><string>Знайти ігровий маячок 30 / 26 за силою його сигналу.</string>
<key>NSBluetoothPeripheralUsageDescription</key><string>Виміряти силу сигналу маячка.</string>
</dict></plist>
PLIST
swiftc -target arm64-apple-macosx13.0 -O mac/Receiver.swift mac/main.swift -o "$dest/MacOS/Receiver"
if [[ -n "${DEVELOPER_ID_APPLICATION:-}" ]]; then
  codesign --force --timestamp --options runtime --sign "$DEVELOPER_ID_APPLICATION" field/Receiver.app
else
  codesign --force --sign - field/Receiver.app
fi
codesign --verify field/Receiver.app
