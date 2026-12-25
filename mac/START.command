#!/bin/bash
set -eu
cd "$(dirname "$0")"
kit="$PWD/kit"
adb="$kit/adb"
fail() {
  printf '\n⚠ %s\n' "$1"
  printf 'Для пошуку з Mac відкрий Receiver → Приймати сигнал. Допомога є в картці організатора.\n'
  exit 1
}
verify() {
  if ! (cd "$kit" && shasum -c --quiet SHA256SUMS); then fail 'Файли комплекту пошкоджені. Розпакуй початковий ZIP.'; fi
  "$adb" version >/dev/null || fail "Mac не запустив adb. Перевір дозвіл на запуск."
  "$kit/remoteocd" version >/dev/null || fail "Mac не запустив remoteocd. Перевір дозвіл на запуск."
}
printf '\n   З О Н А   /   3 0        КАНАЛ   30 · 26\n\n'
verify
if [ "${1:-}" = --check ]; then echo 'OK · локальний комплект цілий, інструменти працюють.'; exit 0; fi
echo 'Під’єднай UNO Q кабелем даних USB-C. Закрий App Lab та Arduino IDE.'
echo '01 / 04   Чекаю на плату до 2 хвилин…'
"$adb" start-server
t=$SECONDS
serial=''
while (( SECONDS - t < 120 )); do
  devices=$("$adb" devices | awk 'NR>1 && $2=="device" {print $1}')
  if [[ "$devices" == *$'\n'* ]]; then fail 'Виявлено кілька пристроїв ADB. Залиш лише UNO Q.'; fi
  if [ -n "$devices" ]; then
    serial=$devices
    break
  fi
  sleep 2
done
[ -n "$serial" ] || fail 'Плата не відповіла. Заміни кабель, перевір живлення та дозвіл Mac на аксесуари.'
remote(){ "$adb" -s "$serial" shell "$@"; }
identity=$(remote "cat /proc/device-tree/model /proc/device-tree/compatible 2>/dev/null | tr '\\000' ' ' " | tr -d '\r')
if ! printf '%s' "$identity" | grep -Eiq 'arduino(,imola|.{0,12}uno[ _-]*q)([^a-z0-9]|$)' || printf '%s' "$identity" | grep -Eiq 'ventuno'; then
  fail "Це не підтверджена UNO Q ($identity). Нічого не записано."
fi
echo "Знайдено $identity"
if [ "${1:-}" = --halt ]; then
  echo 'Зупинити Linux на UNO Q? Натисни Enter і введи пароль плати. Після зупинки зачекай 15 с.'
  read -r answer
  [ -z "$answer" ] || exit 0
  "$adb" -s "$serial" shell -t 'sudo halt'
  exit 0
fi
if [ "${1:-}" = --remove ]; then
  echo 'Вимкнути автозапуск детектора? Прошивка матриці залишиться. Введи STOP.'
  read -r answer
  [ "$answer" = STOP ] || exit 0
  "$adb" -s "$serial" shell -t 'sudo systemctl disable --now zona30.service && sync'
  exit 0
fi
echo '02 / 04   Запишу скетч UNO Q та встановлю автозапуск приймача в Linux плати.'
echo 'Попередній скетч буде замінено. Щоб продовжити, натисни Enter. Вихід — Ctrl+C.'
read -r answer
[ -z "$answer" ] || exit 0
ok=''
for n in {1..25}; do
  ok=$(remote 'test "$(id -un)" = arduino && test -x /opt/openocd/bin/openocd && test -S /var/run/arduino-router.sock && test -x /usr/bin/python3 && echo ZONA_READY' 2>/dev/null || true)
  [[ "$ok" == *ZONA_READY* ]] && break
  sleep 2
done
[[ "$ok" == *ZONA_READY* ]] || fail 'Не запустились служби Linux плати. Відкрий Receiver на Mac.'
# Mirror App Lab's factory check, including the first-boot helper on new images.
first=$(remote "LC_ALL=C chage -l arduino 2>/dev/null | grep -i '^Last password change' ; command -v arduino-passwd || true" | tr -d '\r')
if [[ "$first" == *"password must be changed"* && "$first" == *"arduino-passwd"* ]]; then
  echo 'Нова плата. Створи окремий пароль arduino та запам’ятай. Символи приховані.'
  while true; do
    read -r -s -p 'Новий пароль плати (від 8 символів): ' pass1; echo
    read -r -s -p 'Ще раз: ' pass2; echo
    if [[ "${#pass1}" -ge 8 && "$pass1" = "$pass2" ]]; then break; fi
    echo 'Паролі різні або надто короткі. Повтори.'
  done
  printf '%s' "$pass1" | "$adb" -s "$serial" shell -T 'sudo -n arduino-passwd' || fail 'Плата не прийняла пароль. Перевір перший запуск із техніком.'
  unset pass1 pass2
fi
stage=$(remote 'mktemp -d /tmp/zona30.XXXXXXXX' | tr -d '\r')
[[ "$stage" =~ ^/tmp/zona30\.[a-zA-Z0-9]+$ ]] || fail 'Не вдалось створити тимчасовий каталог на платі.'
"$adb" -s "$serial" push "$kit/board/." "$stage/" >/dev/null || fail 'Збій передавання через USB.'
echo 'Якщо плата попросить пароль, символи при введенні не з’являються.'
"$adb" -s "$serial" shell -t "cd $stage && sh ./prepare.sh" || fail 'Не завершено встановлення на Linux. Перевір пароль плати.'
remote 'systemctl is-active --quiet zona30.service && echo ZONA_ACTIVE' | grep -q ZONA_ACTIVE || fail 'Служба детектора не запустилась.'
echo '03 / 04   Прошиваю матрицю. Залиш кабель під’єднаним.'
log=$(mktemp -t zona30-flash)
if ! "$kit/remoteocd" upload --adb-path "$adb" -s "$serial" -f "$kit/flash_sketch.cfg" "$kit/loader.elf" "$kit/Zona30.ino.elf-zsk.bin" >"$log" 2>&1; then
  tail -12 "$log"
  fail 'Не вдалося записати скетч. Перевір USB та повтори запуск один раз.'
fi
echo '04 / 04   Перевіряю зв’язок зі скетчем і Bluetooth…'
radio=0; mask=-1; level=14; count=0
for n in {1..35}; do
  state=$(remote 'if [ -r /run/zona30/status ]; then read r m l c t < /run/zona30/status; u=$(cut -d. -f1 /proc/uptime); if [ "$((u-t))" -lt 6 ]; then echo "$r $m $l $c"; fi; fi' | tr -d '\r')
  if [[ "$state" =~ ^[01][[:space:]]-?[0-9]+[[:space:]][0-9]+[[:space:]][0-9]+$ ]]; then
    read -r radio mask level count <<< "$state"
    if (( radio==1 && mask>=0 && mask<=7 )); then break; fi
  fi
  sleep 1
done
if (( radio!=1 || mask<0 || mask>7 )); then
  remote 'journalctl -u zona30.service -n 8 --no-pager' || true
  fail 'Немає підтвердження зв’язку плати з приймачем. Не чекай. Перейди на Receiver.'
fi
echo
echo '   Приймач увімкнено. Пошук мітки 30 · 26.'
(( mask & 1 )) && echo '   ✓ Buttons' || echo '   · Buttons не виявлено'
(( mask & 2 )) && echo '   ✓ Joystick' || echo '   · Joystick не виявлено'
(( mask & 4 )) && echo '   ✓ Movement' || echo '   · Movement не виявлено'
if (( count>0 && level>=1 && level<=13 )); then
  echo "   Є сигнал 30 · 26. Рівень $level із 13."
else
  echo '   Сигналу ще немає. Дочекайся стовпчиків на матриці. Якщо їх немає поблизу мітки, перевір передачу.'
fi
echo '   Більше стовпчиків — тепліше. Менше — холодніше.'
remote sync
echo
echo 'Перед зміною живлення зупини Linux. Можна лишитися на USB.'
echo 'Для переходу на павербанк натисни Enter та введи пароль плати, якщо потрібно.'
echo 'Для роботи від Mac закрий це вікно. Пізніше затисни A + C на 4 с або відкрий HALT.command.'
read -r answer
[ -z "$answer" ] || exit 0
echo 'Після зупинки зачекай 15 с. Потім під’єднай павербанк 5 В / 3 А.'
"$adb" -s "$serial" shell -t 'sudo halt' || echo 'USB може зникнути під час зупинки. Якщо є помилка пароля, повтори через HALT.command.'
