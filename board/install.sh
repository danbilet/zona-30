#!/bin/sh
set -eu
test "$(id -u)" = 0
test -f zona30.service
test -f vendor/dbus_next/__init__.py
test -f vendor/msgpack/__init__.py
test -x /opt/openocd/bin/openocd
dest=/opt/zona30
unit=/etc/systemd/system/zona30.service
if [ -e "$dest" ] && [ ! -f "$dest/.zona30" ]; then
    echo 'Existing directory is not managed by Zona 30. Stopping.'
    exit 1
fi
if [ -f "$unit" ] && ! grep -Fq '/opt/zona30/receiver.py' "$unit"; then
    echo 'Another service has the same name.'
    exit 1
fi
if [ -f "$unit" ]; then systemctl stop zona30.service; fi
install -d -m 755 "$dest"
touch "$dest/.zona30"
install -m 644 receiver.py meter.py "$dest/"
cp -R vendor "$dest/"
chown -R root:root "$dest"
chmod -R u=rwX,go=rX "$dest"
install -m 644 zona30.service "$unit"
for group in arduino-router bluetooth; do
    if getent group "$group" >/dev/null; then
        sed -i "/^User=arduino/a SupplementaryGroups=$group" "$unit"
    fi
done
systemctl daemon-reload
systemctl enable --now zona30.service
sync
echo ZONA_INSTALLED
