#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
kit="$PWD/kit"
adb="$kit/adb"
fail() {
  printf '\n⚠ %s\n' "$1"
  printf 'Для пошуку з Mac відкрий Receiver → Приймати сигнал.\n'
  exit 1
}
verify() {
  if ! (cd "$kit" && shasum -c --quiet SHA256SUMS); then fail 'Файли комплекту пошкоджені. Розпакуй початковий ZIP.'; fi
  "$adb" version >/dev/null || fail "Mac не запустив adb. Перевір дозвіл на запуск."
  if [ "${1:-}" = --check ]; then
    [ "$(uname -m)" = arm64 ] || fail "Комплект розрахований на Mac з Apple Silicon."
    for script in START HALT DISABLE CHECK; do
      test -x "./$script.command" || fail "Файл $script.command відсутній або не виконується."
      /bin/bash -n "./$script.command" || fail "Не вдалося прочитати $script.command."
    done
    codesign --verify --strict --all-architectures "$adb" || fail "Підпис adb пошкоджений. Завантаж комплект повторно."
    codesign --verify --strict --deep ./Receiver.app || fail "Підпис Receiver пошкоджений. Завантаж комплект повторно."
    ./Receiver.app/Contents/MacOS/Receiver --check || fail "Receiver не запустився. Перевір повідомлення macOS у Приватності й безпеці."
  fi
}
printf '\n   З О Н А   /   3 0        КАНАЛ   30 · 26\n\n'
verify "${1:-}"
if [ "${1:-}" = --check ]; then
  echo 'OK · Комплект 1.3.0 перевірено без плати та Bluetooth.'
  echo 'Для перевірки дозволу macOS окремо відкрий Receiver у Finder. Вмикати прийом не потрібно.'
  exit 0
fi
echo 'Під’єднай UNO Q кабелем даних USB-C. Закрий App Lab та Arduino IDE.'
echo '01 / 04   Чекаю на плату до 2 хвилин…'
"$adb" start-server || fail 'Не вдалося запустити ADB. Закрий IDE та повтори запуск.'
t=$SECONDS
serial=''
while (( SECONDS - t < 120 )); do
  devices=$("$adb" devices | awk 'NR>1 && $2=="device" {print $1}') || fail 'Не вдалося прочитати перелік USB-пристроїв.'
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
  "$adb" -s "$serial" shell -t 'sudo halt' || fail 'Не вдалося підтвердити зупинку. Перевір повідомлення плати.'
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
# Detect first boot as App Lab does, including older images without the helper.
first=$(remote "LC_ALL=C chage -l arduino 2>/dev/null | grep -i '^Last password change' ; command -v arduino-passwd || true" | tr -d '\r') || fail 'Не вдалося зчитати стан користувача плати.'
native_passwd() {
  echo 'Створи пароль безпосередньо на платі. Якщо запитано Current password, потрібен чинний пароль arduino.'
  "$adb" -s "$serial" shell -t 'LC_ALL=C passwd' || fail 'Не вдалося встановити пароль плати. Не вгадуй чинний пароль. Для пошуку відкрий Receiver.'
}
if [[ "$first" == *"password must be changed"* ]]; then
  if [[ "$first" == *"arduino-passwd"* ]]; then
    echo 'Нова плата. Створи окремий пароль arduino та запам’ятай. Символи приховані.'
    while true; do
      read -r -s -p 'Новий пароль плати (від 8 символів): ' pass1; echo
      read -r -s -p 'Ще раз: ' pass2; echo
      if [[ "${#pass1}" -ge 8 && "$pass1" = "$pass2" ]]; then break; fi
      echo 'Паролі різні або надто короткі. Повтори.'
    done
    helper_ok=0
    if printf '%s' "$pass1" | "$adb" -s "$serial" shell -T 'sudo -n arduino-passwd'; then helper_ok=1; fi
    unset pass1 pass2
    if [ "$helper_ok" = 0 ]; then native_passwd; fi
  else
    native_passwd
  fi
  after=$(remote "LC_ALL=C chage -l arduino 2>/dev/null | grep -i '^Last password change'" | tr -d '\r') || fail 'Не отримано підтвердження зміни пароля.'
  [[ -n "$after" && "$after" != *"password must be changed"* ]] || fail 'Пароль плати досі потребує зміни. Прошивку не записано.'
fi
stage=$(remote 'mktemp -d /tmp/zona30.XXXXXXXX' | tr -d '\r')
[[ "$stage" =~ ^/tmp/zona30\.[a-zA-Z0-9]+$ ]] || fail 'Не вдалось створити тимчасовий каталог на платі.'
"$adb" -s "$serial" push "$kit/board/." "$stage/" >/dev/null || fail 'Збій передавання через USB.'
echo 'Якщо плата попросить пароль, символи при введенні не з’являються.'
"$adb" -s "$serial" shell -t "cd $stage && sh ./prepare.sh" || fail 'Не завершено встановлення на Linux. Перевір пароль плати.'
remote 'systemctl is-active --quiet zona30.service && echo ZONA_ACTIVE' | grep -q ZONA_ACTIVE || fail 'Служба або Arduino Router не відповідає. Скетч не змінено.'
echo '03 / 04   Записую скетч. Залиш кабель під’єднаним.'
log=$(mktemp -t zona30-flash)
# Use the Arduino Q Boards loader + flash configuration directly with the
# board's own OpenOCD, over the signed adb. No extra Mac flasher is needed.
for part in loader.elf Zona30.ino.elf-zsk.bin flash_sketch.cfg; do
  "$adb" -s "$serial" push "$kit/$part" "$stage/$part" >/dev/null || fail "Не передано $part. Перевір кабель."
done
flash="/opt/openocd/bin/openocd -d2 -s /opt/openocd -s /opt/openocd/share/openocd/scripts -f openocd_gpiod.cfg"
flash+=" -c 'set filename $stage/loader.elf' -c 'set filename0 $stage/loader.elf'"
flash+=" -c 'set filename1 $stage/Zona30.ino.elf-zsk.bin' -f $stage/flash_sketch.cfg"
if ! remote "$flash && echo PD30_FLASH_OK" >"$log" 2>&1 || ! grep -q '^PD30_FLASH_OK' "$log"; then
  tail -12 "$log"
  fail 'Не вдалося підтвердити запис скетчу. Перевір USB та повтори запуск один раз.'
fi
echo '04 / 04   Перевіряю зв’язок зі скетчем і Bluetooth…'
radio=0; mask=-1; level=14; count=0; confirmed=0; first_sample=-1; linked_at=-1
for n in {1..35}; do
  state=$(remote 'if [ -r /run/zona30/status ]; then read r m l c t a < /run/zona30/status; u=$(cut -d. -f1 /proc/uptime); if [ "$((u-t))" -ge 0 ] && [ "$((u-t))" -lt 4 ]; then echo "$r $m $l $c $a"; fi; fi' | tr -d '\r' || true)
  if [[ "$state" =~ ^[01][[:space:]]-?[0-9]+[[:space:]][0-9]+[[:space:]][0-9]+[[:space:]]-?[0-9]+$ ]]; then
    read -r radio mask level count age <<< "$state"
    if (( radio==1 && mask>=0 && mask<=7 )); then
      if (( linked_at<0 )); then linked_at=$SECONDS; fi
      if (( level>=1 && level<=13 && count>0 && age>=0 && age<3000 )); then
        if (( first_sample>=0 && count>first_sample )); then confirmed=1; break; fi
        first_sample=$count
      else
        first_sample=-1
      fi
      if (( SECONDS-linked_at>=9 )); then break; fi
    else
      first_sample=-1
      linked_at=-1
    fi
  else
    mask=-1
    first_sample=-1
    linked_at=-1
  fi
  sleep 1
done
if (( radio!=1 || mask<0 || mask>7 )); then
  remote 'journalctl -u zona30.service -n 8 --no-pager' || true
  fail 'Немає підтвердження зв’язку плати з приймачем. Перейди на Receiver.'
fi
echo
echo '   Приймач увімкнено. Пошук мітки 30 · 26.'
(( mask & 1 )) && echo '   ✓ Buttons' || echo '   · Buttons не виявлено'
(( mask & 2 )) && echo '   ✓ Joystick' || echo '   · Joystick не виявлено'
(( mask & 4 )) && echo '   ✓ Movement' || echo '   · Movement не виявлено'
if (( confirmed==1 )); then
  echo "   Є сигнал 30 · 26. Рівень $level із 13. Пакетів $count."
else
  echo '   Стабільний прийом не підтверджено. Перевір Broadcast на iPhone та дочекайся стовпчиків біля мітки.'
fi
echo '   Більше стовпчиків — тепліше. Менше — холодніше.'
remote sync || fail 'Зв’язок із платою перервався. Перевір USB.'
echo
echo 'Перед зміною живлення зупини Linux. Можна лишитися на USB.'
echo 'Для переходу на павербанк натисни Enter та введи пароль плати, якщо потрібно.'
echo 'Для роботи від Mac закрий це вікно. Пізніше затисни A + C на 4 с або відкрий HALT.command.'
read -r answer
[ -z "$answer" ] || exit 0
echo 'Після зупинки зачекай 15 с. Потім під’єднай павербанк 5 В / 3 А.'
"$adb" -s "$serial" shell -t 'sudo halt' || echo 'USB може зникнути під час зупинки. Якщо є помилка пароля, повтори через HALT.command.'
