#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$(id -un)" = arduino
python3 -B -c 'import receiver'
test -x /opt/openocd/bin/openocd
test -x /usr/bin/systemctl
if ! sudo -n true 2>/dev/null; then
    state=$(LC_ALL=C passwd -S arduino | awk '{print $2}')
    if [ "$state" = NP ] || [ "$state" = L ] || LC_ALL=C chage -l arduino 2>/dev/null | grep -qi '^Last password change.*password must be changed'; then
        echo 'Перше ввімкнення. Створи окремий пароль користувача arduino на платі.'
        echo 'Введи його двічі. Символи під час введення не відображаються.'
        passwd
    fi
    echo 'Якщо бачиш [sudo], введи пароль плати ще раз. Пароль Mac не потрібен.'
fi
sudo sh ./install.sh
