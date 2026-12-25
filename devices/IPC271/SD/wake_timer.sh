#!/bin/sh
# Native 0x92 timer wake: one independent read-only heartbeat and battery
# report. Do not start AV, configuration, speaker, clock or sleep control.
cd /tmp/sdcard || exit 1
export LC_ALL=C
umask 077
set -f
out=$1
pid=$2
case "$out" in wake_config_logs/slot_[1-8]) ;; *) exit 1;; esac
case "$pid" in ''|*[!0-9]*) exit 1;; esac
[ -d "$out" ] || exit 1
finish() { echo "$1"; exit "${2:-0}"; }
hash() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
boot=ee42654b4a9c07e96988cb1fc83ae9df
proc=/proc/$pid
[ "$(hash /moobox/bin/app_boot)" = "$boot" ] && [ "$(hash "$proc/exe")" = "$boot" ] || finish TIMER_FIRMWARE_REFUSED 1
grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps" || finish TIMER_MAPPING_REFUSED 1
mapped() {
 while read -r bounds perm rest; do
  case "$perm" in rw*) ;; *) continue;; esac
  low=${bounds%-*}; high=${bounds#*-}
  [ "$1" -ge "$((0x$low))" ] && [ "$2" -le "$((0x$high))" ] && return 0
 done < "$proc/maps"
 return 1
}
mapped $((0x2a2bbc)) $((0x2a2bc0)) || finish TIMER_MAPPING_REFUSED 1
mode=./provision_probe/ipc271_mcu_mode_arm
ram=./provision_probe/ipc271_camera_ram_read_arm
[ "$(hash "$mode")" = 30527a187e31c52b59797d2aca15e24d ] &&
 [ "$(hash "$ram")" = 1f426af3493a1078ff5ff28f73807949 ] || finish TIMER_HELPER_REFUSED 1
chmod 700 "$mode" "$ram" || exit 1
cr=$(printf '\r')
IFS= read -r receiver < receiver_ip.txt || exit 1
receiver=${receiver%"$cr"}
[ "$receiver" = 192.168.50.10 ] || finish TIMER_RECEIVER_REFUSED 1
now() {
 IFS=' ' read -r up rest < /proc/uptime || return 1
 sec=${up%%.*}
 case "$sec" in ''|*[!0-9]*) return 1;; esac
}
alive() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$pid" 2>/dev/null && now && [ "$sec" -lt "$1" ]
}
timer_guard() {
 alive "$1" || return 1
 "$mode" "$proc/mem"; [ "$?" -eq 146 ] || return 1
 values=$("$ram" "$proc/mem") || return 1
 printf '%s\n' "$values" | grep -q '^NATIVE_SLEEP=00000000$'
}
expected_ip() { ifconfig iot0 2>/dev/null | grep -Eq 'inet addr:192[.]168[.]50[.]21([[:space:]]|$)'; }
timer_guard 18 || finish TIMER_CAUSE_OR_SLEEP_REFUSED
# Share the monotonic counter with ordinary wake_config.sh, but never
# enter its config authorization route. Diagnostic singleton ensures one
# allocator per boot. Invalid/depleted counter stops, never resets.
counter=config_wake_run.txt
[ ! -L "$counter" ] || finish TIMER_COUNTER_REFUSED 1
run=0
[ ! -f "$counter" ] || IFS= read -r run < "$counter" || finish TIMER_COUNTER_REFUSED 1
case "$run" in 0) ;; ''|0*|*[!0-9]*|??????????*) finish TIMER_COUNTER_REFUSED 1;; esac
[ "$run" -lt 999999999 ] || finish TIMER_COUNTER_REFUSED 1
run=$((run+1))
printf '%s\n' "$run" > "$counter" || finish TIMER_COUNTER_WRITE_FAILED 1
sync
echo "TIMER_RUN=$run CAUSE=146"
# Wait for the stock network only, not for AV or any additional wake.
while ! expected_ip; do
 alive 16 || finish TIMER_IPV4_NOT_READY
 usleep 250000
done
timer_guard 18 && expected_ip && now || finish TIMER_DEADLINE_OR_SLEEP_REFUSED
url="http://$receiver:8561/ipc271/timer_wake?run=$run&uptime=$up&cause=146"
echo "TIMER_REQUEST_UPTIME=$up"
tmp=/tmp/ipc271_timer_$$
wgetpid=;timer=
cleanup() {
 for p in "$wgetpid" "$timer"; do [ -n "$p" ] || continue; kill "$p" 2>/dev/null || :; wait "$p" 2>/dev/null || :; done
 rm -f "$tmp"
 sync
}
trap cleanup 0
trap 'exit 1' 1 2 15
for attempt in 1 2; do
 timer_guard 19 && expected_ip || finish TIMER_DEADLINE_OR_SLEEP_REFUSED
 busybox wget -q -O "$tmp" "$url" &
 wgetpid=$!
 ( sleep 2; kill "$wgetpid" 2>/dev/null ) &
 timer=$!
 wait "$wgetpid"; rc=$?;wgetpid=
 kill "$timer" 2>/dev/null || :;wait "$timer" 2>/dev/null || :;timer=
 reply=
 [ "$rc" -ne 0 ] || IFS= read -r reply < "$tmp" || :
 echo "TIMER_HTTP attempt=$attempt rc=$rc reply=$reply"
 if [ "$reply" = OK ]; then
  echo TIMER_HEARTBEAT_DELIVERED
  timer_guard 21 || finish TIMER_BATTERY_SKIPPED_NATIVE_SLEEP
  # The existing battery worker is read-only and independently bounded.
  sh ./wake_battery.sh "$out" "$pid" > "$out/battery_status.txt" 2>&1
  echo "TIMER_BATTERY_RC=$?"
  finish TIMER_COMPLETE
 fi
 [ "$reply" != KEEP ] || finish TIMER_REPORT_REFUSED
done
finish TIMER_DELIVERY_FAILED
