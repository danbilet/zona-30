#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
dest=field/kit
platform=work/data/packages/arduino/hardware/zephyr/1.1.0
tools=work/data/packages/arduino/tools
mkdir -p "$dest/board/vendor" "$dest/notices"
cp "$platform"/firmwares/zephyr-arduino_uno_q_stm32u585xx.elf "$dest/loader.elf"
cp "$platform"/variants/arduino_uno_q_stm32u585xx/flash_sketch.cfg "$dest/"
cp work/build/Zona30.ino.elf-zsk.bin "$dest/"
cp "$tools"/adb/32.0.0/adb "$tools"/remoteocd/0.1.1/remoteocd "$dest/"
cp "$tools"/adb/32.0.0/NOTICE.txt "$dest/notices/adb.txt"
cp "$platform"/LICENSE "$dest/notices/arduino-zephyr.txt"
cp work/remoteocd-main/LICENSE "$dest/notices/remoteocd.txt"
cp work/vendor/dbus_next-*.dist-info/LICENSE "$dest/notices/dbus-next.txt"
cp work/vendor/msgpack-*.dist-info/licenses/COPYING "$dest/notices/msgpack.txt"
for path in work/user/libraries/*; do
  for license in "$path"/LICENSE*; do
    if [ -f "$license" ]; then cp "$license" "$dest/notices/$(basename "$path").txt"; fi
  done
done
cp board/*.{py,sh,service} "$dest/board/"
python3 - <<'PY'
from pathlib import Path
import shutil
for pkg in ['dbus_next','msgpack']:
    for src in (Path('work/vendor')/pkg).rglob('*.py'):
        dst=Path('field/kit/board/vendor')/src.relative_to('work/vendor')
        dst.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src,dst)
PY
cp mac/*.command field/
chmod +x field/*.command "$dest/remoteocd" "$dest/adb"
(cd "$dest" && find . -type f ! -name '.DS_Store' ! -name 'SHA256SUMS' ! -name '*.pyc' | LC_ALL=C sort | while read -r f; do shasum -a 256 "$f"; done >SHA256SUMS)
field/START.command --check

python3 mac/edition.py
