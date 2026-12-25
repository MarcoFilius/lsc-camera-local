#!/bin/sh
# Read-only native state. No cloud traffic, memory modifications or power commands.
cd /tmp/sdcard || exit 1
[ -f v28_request.txt ] || exit 0
out=$1
case "$out" in v26_run_*) ;; *) exit 1;; esac
[ -d "$out" ] || exit 1
echo "V28 native sleep state observation"
p=
for f in /proc/[0-9]*; do
 [ "$(cat "$f/comm" 2>/dev/null)" = app_boot ] && { p=$f; break; }
done
[ -n "$p" ] || { echo app_boot_missing; exit 1; }
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in
 062d8061b69c3348c47b77f854896c81*) ;;
 *) echo unexpected_executable; exit 1;;
esac
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$p/maps" || { echo file_mapping_unexpected; exit 1; }
grep -q '^0021e000-00313000 rw.p ' "$p/maps" || { echo bss_mapping_unexpected; exit 1; }
for f in v28_ready_arm v28_client_arm v28_deep_arm v28_sleep_arm; do
 [ -f "$f" ] || { echo "missing=$f"; exit 1; }
 chmod +x "$f" || exit 1
done
echo "pid=${p##*/}"
echo "uptime,keepalive_ready,client_busy,deep_sleep_entered,normal_sleep_requested,sleep_flag"
i=0
last=''
while [ "$i" -lt 240 ]; do
 [ "$(cat "$p/comm" 2>/dev/null)" = app_boot ] || { echo app_boot_gone; break; }
 read up rest < /proc/uptime
 ./v28_ready_arm "$p/mem";ready=$?
 ./v28_client_arm "$p/mem";client=$?
 ./v28_deep_arm "$p/mem";deep=$?
 ./v28_sleep_arm "$p/mem";normal=$?
 flag=0
 [ -e /tmp/sleep_flag ] && flag=1
 echo "$up,$ready,$client,$deep,$normal,$flag"
 state="$ready,$client,$deep,$normal,$flag"
 if [ "$state" != "$last" ] || [ $((i%10)) -eq 0 ]; then sync; fi
 last=$state
 [ "$flag" -eq 1 ] && { echo native_sleep_flag; break; }
 case "$state" in *255*) echo read_failed; break;; esac
 i=$((i+1))
 usleep 500000
done
echo "samples=$i"
sync
