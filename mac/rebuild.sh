#!/bin/bash
# Developer machine only. Field operation does not use this script or an internet connection.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p work/{downloads,bin,remoteocd-main}
export ARDUINO_DIRECTORIES_DATA="$PWD/work/data"
export ARDUINO_DIRECTORIES_DOWNLOADS="$PWD/work/downloads"
export ARDUINO_DIRECTORIES_USER="$PWD/work/user"
export PATH="$PWD/work/bin:$PATH"
if ! [ -x work/bin/arduino-cli ]; then
  (
    cd work/downloads
    url=https://github.com/arduino/arduino-cli/releases/download/v1.6.1
    file=arduino-cli_1.6.1_macOS_ARM64.tar.gz
    curl -fsSLO "$url/$file"
    curl -fsSL "$url/1.6.1-checksums.txt" | grep "$file" | shasum -c -
    tar xzf "$file" -C ../bin arduino-cli
  )
fi
arduino-cli core update-index
arduino-cli core install arduino:zephyr@1.1.0
arduino-cli lib install Arduino_Modulino@0.10.0 Arduino_RouterBridge@0.4.4 Arduino_RPClite@0.4.0
arduino-cli compile -b arduino:zephyr:unoq --build-path "$PWD/work/build" firmware/Zona30
python3 -m pip install --target=work/vendor --no-compile --upgrade dbus-next==0.2.3 msgpack==1.1.2
curl -fsSL https://raw.githubusercontent.com/arduino/remoteocd/0.1.1/LICENSE -o work/remoteocd-main/LICENSE
bash mac/build.sh
bash mac/pack.sh
bash tests/run.sh
