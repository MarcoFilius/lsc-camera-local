#!/bin/sh
# One bounded read-only native cache report; no wake extension or flash write.
cd /tmp/sdcard || exit 1
export LC_ALL=C
set -f
out=$1
pid=$2
case "$out" in wake_config_logs/slot_[1-8]) ;; *) exit 1;; esac
case "$pid" in ''|*[!0-9]*) exit 1;; esac
[ -d "$out" ] || exit 1
finish() { echo "$1"; sync; exit "${2:-0}"; }
[ -f battery.txt ] && [ ! -L battery.txt ] || finish BATTERY_DISABLED
IFS= read -r mode < battery.txt || exit 1
[ "$mode" = ENABLE_NATIVE_BATTERY ] || finish BATTERY_DISABLED
hash() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
boot=ee42654b4a9c07e96988cb1fc83ae9df
proc=/proc/$pid
[ "$(hash /moobox/bin/app_boot)" = "$boot" ] && [ "$(hash "$proc/exe")" = "$boot" ] || finish BATTERY_FIRMWARE_REFUSED 1
grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps" || finish BATTERY_MAPPING_REFUSED 1
mapped() {
 while read -r bounds perm rest; do
  case "$perm" in rw*) ;; *) continue;; esac
  low=${bounds%-*}; high=${bounds#*-}
  [ "$1" -ge "$((0x$low))" ] && [ "$2" -le "$((0x$high))" ] && return 0
 done < "$proc/maps"
 return 1
}
mapped $((0x2a2bd0)) $((0x2a2bdc)) && mapped $((0x21a3e4)) $((0x21a484)) && mapped $((0x21bf28)) $((0x21bf29)) || finish BATTERY_MAPPING_REFUSED 1
exe=./provision_probe/ipc271_battery_arm
[ "$(hash "$exe")" = f6645ba73b67d9307dd8ac8514d84c0d ] || finish BATTERY_HELPER_REFUSED 1
chmod 700 "$exe" || exit 1
cr=$(printf '\r')
IFS= read -r receiver < receiver_ip.txt || exit 1
receiver=${receiver%"$cr"}
[ "$receiver" = 192.168.50.10 ] || finish BATTERY_RECEIVER_REFUSED 1
IFS= read -r run < config_wake_run.txt || exit 1
case "$run" in ''|0*|*[!0-9]*|??????????*) finish BATTERY_RUN_REFUSED 1;; esac
alive() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$pid" 2>/dev/null &&
 IFS=' ' read -r up rest < /proc/uptime || return 1
 sec=${up%%.*}
 case "$sec" in ''|*[!0-9]*) return 1;; esac
 [ "$sec" -lt 21 ]
}
expected_ip() { ifconfig iot0 2>/dev/null | grep -Eq 'inet addr:192[.]168[.]50[.]21([[:space:]]|$)'; }
tmp=/tmp/ipc271_battery_$$
wgetpid=;timer=
cleanup() {
 for p in "$wgetpid" "$timer"; do [ -n "$p" ] || continue; kill "$p" 2>/dev/null || :; wait "$p" 2>/dev/null || :; done
 rm -f "$tmp";sync
}
trap cleanup 0
trap 'exit 1' 1 2 15
i=0
while alive && [ "$i" -lt 5 ]; do
 i=$((i+1))
 sample=$("$exe" "$proc/mem") || finish BATTERY_SAMPLE_REFUSED
 set -- $sample
 [ "$#" -eq 4 ] || finish BATTERY_SAMPLE_FORMAT_REFUSED 1
 for word in "$@"; do
  case "$word" in *[!0-9a-f]*) finish BATTERY_SAMPLE_FORMAT_REFUSED 1;; esac
  [ "${#word}" -eq 8 ] || finish BATTERY_SAMPLE_FORMAT_REFUSED 1
 done
 mv=$((0x$1));secondary=$((0x$2));flags=$((0x$3));table=$((0x$4))
 echo "BATTERY_SAMPLE run=$run uptime=$up mv=$mv secondary=$secondary flags=$flags table=$table"
 if [ "$mv" -ge 2500 ] && [ "$mv" -le 5000 ] && [ "$secondary" -ge 0 ] && [ "$flags" -ge 0 ] && [ "$flags" -le 255 ] && [ "$table" -ge 0 ] && [ "$table" -le 2 ] && expected_ip; then
  # Cache may be uninitialized on early boot. Unknown calibration/flags
  # are accepted only on the last sampling attempt or near the deadline.
  if [ "$table" -gt 0 ] && [ "$((flags & 3))" -gt 0 ] || [ "$i" -eq 5 ] || [ "$sec" -ge 18 ]; then
   url="http://$receiver:8561/ipc271/battery?run=$run&uptime=$up&mv=$mv&secondary=$secondary&flags=$flags&table=$table"
   for attempt in 1 2; do
    alive && expected_ip || finish BATTERY_DEADLINE
    busybox wget -q -O "$tmp" "$url" &
    wgetpid=$!
    ( sleep 2; kill "$wgetpid" 2>/dev/null ) &
    timer=$!
    wait "$wgetpid"; rc=$?;wgetpid=
    kill "$timer" 2>/dev/null || :;wait "$timer" 2>/dev/null || :;timer=
    reply=
    [ "$rc" -ne 0 ] || IFS= read -r reply < "$tmp" || :
    echo "BATTERY_HTTP attempt=$attempt rc=$rc reply=$reply"
    [ "$reply" = OK ] && finish BATTERY_DELIVERED
    [ "$reply" = KEEP ] && finish BATTERY_REPORT_REFUSED
   done
   finish BATTERY_DELIVERY_FAILED
  fi
 fi
 sleep 2
done
finish BATTERY_NO_VALID_SAMPLE
