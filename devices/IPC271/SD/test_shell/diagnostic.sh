#!/bin/sh
# IPC271 config and bounded motion awake-window observation.
cd /tmp/sdcard || exit 1
export LC_ALL=C
mkdir /tmp/ipc271_ha_config_once 2>/dev/null || exit 0
logdir=wake_config_logs
mkdir -p "$logdir" || exit 1
last=0
[ ! -f "$logdir/last_slot.txt" ] || IFS= read -r last < "$logdir/last_slot.txt"
case "$last" in 1|2|3|4|5|6|7) slot=$((last+1));; *) slot=1;; esac
out="$logdir/slot_$slot"
mkdir -p "$out" || exit 1
# Clear only this rotating slot's previous media logs, never recovery or counter files.
for name in stream.txt media_status.txt clock.txt clock_http_headers.txt time_sync.txt memory_before.txt memory_after.txt speaker_status.txt speaker_receiver.txt battery_status.txt timer_status.txt; do
 rm -f "$out/$name"
done
exec > "$out/status.txt" 2>&1
printf '%s\n' "$slot" > "$logdir/last_slot.txt" || exit 1
trap 'sync' 0
trap 'exit 1' 1 2 15
echo IPC271_HA_TIMER_HEARTBEAT_V1_0
perf=baseline
[ ! -f wake_perf_mode.txt ] || IFS= read -r perf < wake_perf_mode.txt
cr=$(printf '\r');perf=${perf%"$cr"}
case "$perf" in fast|baseline) ;; *) perf=baseline;; esac
stamp_perf() {
 IFS=' ' read -r perf_up rest < /proc/uptime || return 1
 echo "PERF_$1=$perf_up"
}
poll_ready() { if [ "$perf" = fast ]; then usleep 250000; else sleep 1; fi; }
echo "PERF_MODE=$perf"
stamp_perf HOOK
echo "LOG_SLOT=$slot"
boot=$(md5sum /moobox/bin/app_boot 2>/dev/null)
[ "${boot%% *}" = ee42654b4a9c07e96988cb1fc83ae9df ] ||
 { echo UNSUPPORTED_APP_BOOT; exit 1; }
echo "APP_BOOT_MD5=${boot%% *}"
ram=./provision_probe/ipc271_camera_ram_read_arm
flash=./provision_probe/ipc271_camera_flash_read_arm
h=$(md5sum "$ram" 2>/dev/null)
[ "${h%% *}" = 1f426af3493a1078ff5ff28f73807949 ] || { echo RAM_HELPER_HASH_REFUSED; exit 1; }
chmod +x "$ram" || exit 1
# The separate diagnostic flash reader is never a commit authorization
# check. Baseline mode retains its old snapshots; fast mode never uses it.
if [ "$perf" = baseline ]; then
 h=$(md5sum "$flash" 2>/dev/null)
 [ "${h%% *}" = 591cfdb9c85c20e46199fb8459743fb2 ] || { echo FLASH_HELPER_HASH_REFUSED; exit 1; }
 chmod +x "$flash" || exit 1
fi
stamp_perf STOCK_HASHED
# Up to 8 seconds of polling delay for the stock app (plus scan time). Never start it.
tries=0
max_tries=8
[ "$perf" != fast ] || max_tries=32
pid=
while [ "$tries" -le "$max_tries" ]; do
 for pp in /proc/[0-9]*; do
  [ -r "$pp/comm" ] || continue
  IFS= read -r comm < "$pp/comm"
  [ "$comm" = app_boot ] || continue
  mh=$(md5sum "$pp/exe" 2>/dev/null)
  [ "${mh%% *}" = "${boot%% *}" ] || continue
  pid=${pp#/proc/}
  break
 done
 [ -z "$pid" ] || break
 tries=$((tries+1))
 [ "$tries" -le "$max_tries" ] || break
 poll_ready
done
[ -n "$pid" ] || { echo MATCHING_APP_BOOT_PROCESS_NOT_FOUND; exit 1; }
proc="/proc/$pid"
grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps" ||
 { echo EXEC_MAPPING_UNEXPECTED; exit 1; }
echo "PID=$pid"
stamp_perf PROCESS_VERIFIED
mapped() {
 checkaddr=$((0x$1))
 while read -r bounds perm other; do
  case "$perm" in rw*) ;; *) continue;; esac
  low=${bounds%-*}; high=${bounds#*-}
  [ "$checkaddr" -ge "$((0x$low))" ] && [ "$((checkaddr+3))" -lt "$((0x$high))" ] && return 0
 done < "$proc/maps"
 return 1
}
# All configuration fields lie between these bounds; fixed runtime addresses.
for addr in 243e27 244225 24441f 245afe 21bf28 21a484 21d244 242a58; do
 mapped "$addr" || { echo "STATE_ADDRESS_NOT_MAPPED=$addr"; exit 1; }
done
# Snapshot only known fields via an O_RDONLY app-memory reader.
sample() {
 [ -r "$proc/maps" ] || { echo APP_BOOT_EXITED; return 1; }
 IFS=' ' read -r up rest < /proc/uptime
 echo "SAMPLE=$1 UPTIME=$up"
 if ifconfig iot0 2>/dev/null | grep 'inet addr:' | grep -qv 'inet addr:0.0.0.0'; then echo IPV4_PRESENT=1; else echo IPV4_PRESENT=0; fi
 adcpath=/sys/bus/iio/devices/iio:device0/in_voltage1_raw
 if [ -r "$adcpath" ]; then
  IFS= read -r adc < "$adcpath" || adc=
  case "$adc" in ''|*[!0-9]*) echo AMBIENT_ADC=unavailable;; *) echo "AMBIENT_ADC=$adc";; esac
 else echo AMBIENT_ADC=unavailable
 fi
 values=$("$ram" "$proc/mem")
 rc=$?
 printf '%s\n' "$values"
 echo "RAM_PROBE_RC=$rc"
 sync
 [ "$rc" -eq 0 ] || return 1
 if [ -e /tmp/sleep_flag ] || printf '%s\n' "$values" | grep -q '^NATIVE_SLEEP=00000001$'; then
  echo NATIVE_SLEEP_OBSERVED
  sync
  return 1
 fi
 return 0
}
if [ "$perf" = baseline ]; then
 sample 0 || exit 0
 # Legacy diagnostic snapshot (not the config authorization path).
 echo PERSISTED_PARAM_SNAPSHOT
 if grep -q '^mtd7: 00020000 00001000 "PARAM"$' /proc/mtd && [ -c /dev/mtd7 ]; then
  "$flash"
  rc=$?
  echo "FLASH_PROBE_RC=$rc"
 else
  echo PARAM_GEOMETRY_OR_DEVICE_REFUSED
 fi
 sync
else
 # Preserve the initial exact native RAM signature/sleep gate. Skip only
 # the diagnostic values/ADC/IPv4 dump and duplicate read-only PARAM probe.
 [ ! -e /tmp/sleep_flag ] || { echo NATIVE_SLEEP_OBSERVED; exit 0; }
 values=$("$ram" "$proc/mem") || { echo RAM_PROBE_REFUSED; exit 0; }
 printf '%s\n' "$values" | grep -q '^NATIVE_SLEEP=00000000$' || { echo NATIVE_SLEEP_OBSERVED; exit 0; }
 echo PERF_FAST_SKIPPED_DUPLICATE_DIAGNOSTICS
fi
stamp_perf CONFIG_START
echo WAKE_COMMIT_STAGE
chmod +x ./wake_config.sh || exit 1
./wake_config.sh "$pid" "$perf"
config_rc=$?
echo "WAKE_COMMIT_RC=$config_rc"
stamp_perf CONFIG_FINISH
if [ "$config_rc" -eq 146 ]; then
 # A verified native timer wake is not motion. Never launch media,
 # speaker, clock, window or a config save on this path.
 echo TIMER_WAKE_NO_MEDIA_NO_WINDOW
 sh ./wake_timer.sh "$out" "$pid" > "$out/timer_status.txt" 2>&1
 echo "TIMER_WORKER_RC=$?"
 stamp_perf FINISH
 exit 0
fi
if [ "$config_rc" -eq 0 ]; then
 # Independent media worker: the proven bounded motion window can run concurrently.
 sh ./wake_media.sh "$out" "$pid" "$perf" > "$out/media_status.txt" 2>&1 &
 media_pid=$!
 stamp_perf MEDIA_WORKER_STARTED
 chmod +x ./wake_window.sh && ./wake_window.sh "$pid"
 echo "WAKE_WINDOW_RC=$?"
 stamp_perf WINDOW_FINISH
 # Read-only battery report follows the latency-critical native window setup.
 sh ./wake_battery.sh "$out" "$pid" > "$out/battery_status.txt" 2>&1 &
 battery_pid=$!
else
 echo WAKE_WINDOW_SKIPPED_AFTER_CONFIG_FAILURE
fi
if [ "$perf" = fast ]; then
 # The existing media worker still verifies native sleep on its own
 # one-second loop and flushes logs on exit. No duplicated polling of
 # native config or global sync every three seconds.
 if [ "$config_rc" -eq 0 ]; then
  wait "$battery_pid"; echo "BATTERY_WORKER_RC=$?"
  wait "$media_pid"; echo "MEDIA_WORKER_RC=$?"
 fi
 stamp_perf FINISH
 exit 0
fi
sample after_commit || exit 0
if grep -q '^mtd7: 00020000 00001000 "PARAM"$' /proc/mtd && [ -c /dev/mtd7 ]; then
 "$flash"
 echo "POST_COMMIT_FLASH_PROBE_RC=$?"
fi
i=1
while [ "$i" -le 40 ]; do
 sleep 3
 sample "$i" || exit 0
 i=$((i+1))
done
echo WAKE_COMMIT_OBSERVATION_COMPLETE
sync
