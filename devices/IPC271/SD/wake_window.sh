#!/bin/sh
# One bounded per-wake offline-monitor extension; no flash writes.
cd /tmp/sdcard || exit 1
export LC_ALL=C
umask 077
hash() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
now() {
 IFS=' ' read -r up rest < /proc/uptime || return 1
 sec=${up%%.*}
 case "$sec" in ''|*[!0-9]*) return 1;; esac
}
finish() { echo "$1"; sync; exit "${2:-0}"; }
[ "$#" -eq 1 ] || exit 1
pid=$1
case "$pid" in ''|*[!0-9]*) exit 1;; esac
proc=/proc/$pid
boot=ee42654b4a9c07e96988cb1fc83ae9df
same_process() {
 [ "$(hash "$proc/exe")" = "$boot" ] &&
 grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps"
}
[ -f awake_window.txt ] && [ ! -L awake_window.txt ] || finish WINDOW_NOT_ENABLED
IFS= read -r arm < awake_window.txt
[ "$arm" = ENABLE_BOUNDED_PIR_WINDOW ] || finish WINDOW_NOT_ENABLED
[ "$(hash /moobox/bin/app_boot)" = "$boot" ] && same_process || finish WINDOW_FIRMWARE_REFUSED 1
for spec in ipc271_mcu_mode_arm:30527a187e31c52b59797d2aca15e24d ipc271_camera_ram_read_arm:1f426af3493a1078ff5ff28f73807949 ipc271_hold_arm:6729c88d8bb15125876a026c9e7dea5e ipc271_hold_pref_arm:14c7009f550da62095ba4d85581efef1; do
 f=./provision_probe/${spec%:*}
 [ "$(hash "$f")" = "${spec#*:}" ] || finish WINDOW_HELPER_REFUSED 1
 chmod 700 "$f" || exit 1
done
mode=./provision_probe/ipc271_mcu_mode_arm
pref=./provision_probe/ipc271_hold_pref_arm
hold=./provision_probe/ipc271_hold_arm
"$mode" "$proc/mem"; cause=$?
echo "WINDOW_CAUSE=$cause"
[ "$cause" -eq 147 ] || finish WINDOW_NON_PIR_NO_CHANGE
[ -r config_wake_run.txt ] && IFS= read -r run < config_wake_run.txt || exit 1
case "$run" in ''|0*|*[!0-9]*|??????????*) finish WINDOW_RUN_REFUSED 1;; esac
echo "WINDOW_RUN=$run"
[ -r receiver_ip.txt ] && IFS= read -r receiver < receiver_ip.txt || exit 1
cr=$(printf '\r');receiver=${receiver%"$cr"}
[ "$receiver" = 192.168.50.10 ] || finish WINDOW_RECEIVER_REFUSED 1
expected_ip() { ifconfig iot0 2>/dev/null | grep -Eq 'inet addr:192[.]168[.]50[.]21([[:space:]]|$)'; }
eligible() {
 [ ! -e /tmp/sleep_flag ] && same_process && now && [ "$sec" -lt 23 ] || return 1
 current=$(./provision_probe/ipc271_camera_ram_read_arm "$proc/mem") || return 1
 printf '%s\n' "$current" | grep -q '^NATIVE_SLEEP=00000000$'
}
tmp=/tmp/ipc271_window_reply_$$
trap 'rm -f "$tmp"; sync' 0
trap 'exit 1' 1 2 15
fetch() {
 busybox wget -q -O "$tmp" "http://$receiver:8561/$1" &
 w=$!
 ( sleep 2; kill "$w" 2>/dev/null ) &
 timer=$!
 wait "$w"; rc=$?
 kill "$timer" 2>/dev/null
 wait "$timer" 2>/dev/null
 return "$rc"
}
check_stack() {
 read nr a b c d e f stack pc rest 2>/dev/null < "$1/syscall" || return 202
 case "$nr" in 0|162) ;; *) return 201;; esac
 case "$pc" in
  0x1921ec|0x1921f0|0x192238|0x19223c|0x001921ec|0x001921f0|0x00192238|0x0019223c) ;;
  *) return 201;;
 esac
 "$pref" "$proc/mem" "$stack" 25
 return $?
}
monitor=
start=
scans=0
while eligible; do
 scans=$((scans+1))
 found=0
 for task in "$proc"/task/[0-9]*; do
  [ -d "$task" ] || continue
  now && [ "$sec" -lt 23 ] || finish WINDOW_SCAN_LATE
  check_stack "$task"; rc=$?
  if [ "$rc" -le 15 ]; then
   found=$((found+1)); monitor=$task; start=$rc
  elif [ "$rc" -ne 200 ] && [ "$rc" -ne 201 ] && [ "$rc" -ne 202 ] && [ "$rc" -ne 255 ]; then
   echo "WINDOW_NEAR_MATCH=${task##*/}:$rc"
  fi
 done
 [ "$found" -le 1 ] || finish WINDOW_AMBIGUOUS_MONITOR 1
 [ "$found" -eq 0 ] || break
 monitor=
 usleep 200000
done
[ -n "$monitor" ] || finish WINDOW_MONITOR_NOT_FOUND
now || exit 1
echo "WINDOW_PREFILTER_MATCH=${monitor##*/} start=$start uptime=$up scans=$scans"
eligible && expected_ip && [ "$sec" -lt $((start+23)) ] && [ "$sec" -ge "$start" ] || finish WINDOW_DEADLINE_OR_NETWORK_REFUSED
if ! fetch "ipc271/window_probe?run=$run&uptime=$up&cause=$cause&start=$start"; then
 finish WINDOW_BRIDGE_UNREACHABLE
fi
IFS= read -r reply < "$tmp" || :
case "$reply" in KEEP) finish WINDOW_BRIDGE_KEEP;; 'WINDOW '*) ;; *) finish WINDOW_REPLY_REFUSED 1;; esac
set -f
set -- $reply
[ "$#" -eq 3 ] && [ "$2" = "$run" ] || finish WINDOW_REPLY_RUN_REFUSED 1
target=$3
case "$target" in 25|30|40|55|70|100) ;; *) finish WINDOW_TARGET_REFUSED 1;; esac
[ $((start+target)) -le 120 ] || finish WINDOW_HARD_CAP_REFUSED 1
echo "WINDOW_GRANT=$target"
report() {
 now || return 1
 echo "WINDOW_RESULT=$1 LIMIT=$2 UPTIME=$up"
 [ "$sec" -lt 25 ] && [ "$sec" -lt $((start+25)) ] && [ ! -e /tmp/sleep_flag ] || return 0
 if fetch "ipc271/window_result?run=$run&uptime=$up&limit=$2&result=$1"; then
  IFS= read -r ack < "$tmp" || :
  echo "WINDOW_RESULT_ACK=$ack"
 else echo WINDOW_RESULT_UNREACHABLE
 fi
}
if [ "$target" -eq 25 ]; then
 report native 25
 finish WINDOW_NATIVE_UNCHANGED
fi
eligible && expected_ip && [ "$sec" -lt $((start+23)) ] &&
 [ -d "$monitor" ] && [ -f awake_window.txt ] || { report refused 25; finish WINDOW_FINAL_GUARD_REFUSED 1; }
"$mode" "$proc/mem"; [ "$?" -eq 147 ] || { report refused 25; finish WINDOW_CAUSE_CHANGED 1; }
check_stack "$monitor"; rc=$?
[ "$rc" -eq "$start" ] || { report refused 25; finish WINDOW_FINAL_STACK_REFUSED 1; }
now && [ "$sec" -lt $((start+23)) ] && [ "$sec" -lt 23 ] || { report refused 25; finish WINDOW_FINAL_DEADLINE_REFUSED 1; }
echo "WINDOW_ATTEMPT_UPTIME=$up LIMIT=$target"
# Exactly one invocation. Helper validates the stopped thread, flags and
# monotonic deadline; it reads back the single saved local timer word.
"$hold" "${monitor##*/}" 25 "$target" "$start"
rc=$?
echo "WINDOW_HELPER_EXIT=$rc"
if [ "$rc" -ne 0 ]; then
 report refused 25
 finish WINDOW_ABORTED_NO_RETRY 1
fi
echo "WINDOW_NATIVE_DEADLINE=$((start+target))"
report applied "$target"
finish WINDOW_EXTENSION_VERIFIED
