#!/bin/sh
# Bounded, read-only telemetry: exactly one measurement sent per wake
# (one retry only on delivery failure). Does not wait for AV or extend wake.
cd /tmp/sdcard || exit 1
[ -f v34_request.txt ] || exit 0
out=$1
run=$2
case "$run" in ''|*[!0-9]*) exit 1;; esac
[ "$out" = "v26_run_$run" ] && [ -d "$out" ] || exit 1
echo "V34 native battery report"
p=
for f in /proc/[0-9]*; do
 [ "$(cat "$f/comm" 2>/dev/null)" = app_boot ] && { p=$f; break; }
done
[ -n "$p" ] || { echo app_boot_missing; sync; exit 1; }
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in
 062d8061b69c3348c47b77f854896c81*) ;;
 *) echo unexpected_executable; sync; exit 1;;
esac
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$p/maps" || { echo file_mapping_unexpected; sync; exit 1; }
grep -q '^0021e000-00313000 rw.p ' "$p/maps" || { echo bss_mapping_unexpected; sync; exit 1; }
[ -f v33_battery_arm ] || { echo missing_helper; sync; exit 1; }
chmod +x v33_battery_arm || { echo chmod_failed; sync; exit 1; }
ip=$(cat receiver_ip.txt 2>/dev/null)
cr=$(printf '\r')
ip=${ip%"$cr"}
case "$ip" in 192.168.50.*) ;; *) echo invalid_receiver; sync; exit 1;; esac
host=${ip#192.168.50.}
case "$host" in ''|*[!0-9]*) echo invalid_receiver; sync; exit 1;; esac
[ "$host" -ge 1 ] && [ "$host" -le 254 ] || { echo invalid_receiver; sync; exit 1; }
send_report() {
 url="http://$ip:8560/battery?run=$run&uptime=$up&voltage=$1&flags=$2"
 attempt=1
 while [ "$attempt" -le 2 ]; do
  [ -e /tmp/sleep_flag ] && { echo native_sleep_flag; return 1; }
  busybox wget -O /dev/null "$url" &
  w=$!
  ( sleep 3; kill "$w" 2>/dev/null ) &
  timer=$!
  wait "$w"
  rc=$?
  kill "$timer" 2>/dev/null
  wait "$timer" 2>/dev/null
  echo "attempt=$attempt wget_exit=$rc"
  [ "$rc" -eq 0 ] && return 0
  [ "$attempt" -eq 2 ] && break
  attempt=$((attempt+1))
  sleep 1
 done
 return 1
}
i=0
while [ "$i" -lt 4 ]; do
 [ -e /tmp/sleep_flag ] && { echo native_sleep_flag; break; }
 [ "$(cat "$p/comm" 2>/dev/null)" = app_boot ] || { echo app_boot_gone; break; }
 read up rest < /proc/uptime
 sample=$(./v33_battery_arm "$p/mem")
 rc=$?
 if [ "$rc" -ne 0 ]; then echo "sample_failed uptime=$up rc=$rc"; break; fi
 set -- $sample
 if [ "$#" -ne 3 ]; then echo malformed_sample; break; fi
 case "$1:$2:$3" in *[!0-9:]*) echo malformed_sample; break;; esac
 echo "uptime=$up voltage_raw=$1 secondary_raw=$2 power_flags=$3"
 if [ "$1" -ge 2500 ] && [ "$1" -le 5000 ] && [ "$3" -le 255 ]; then
  # Use the exact same sample on retry; bridge derives percent from voltage.
  if send_report "$1" "$3"; then echo battery_delivered; else echo battery_delivery_failed; fi
  sync
  exit 0
 fi
 i=$((i+1))
 [ "$i" -lt 4 ] && sleep 3
done
echo no_valid_battery_report
sync
