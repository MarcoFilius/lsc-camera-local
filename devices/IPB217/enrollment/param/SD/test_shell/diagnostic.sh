#!/bin/sh
# IPB217 v0.3: one native PARAM WLAN save test. No SDK database writes,
# no MCU/event injection, no direct raw MTD writes, no installed binary patch.
cd /tmp/sdcard || exit 1
export LC_ALL=C
umask 077
recovery=ipb217-param-private-recovery
# This directory is a durable one-shot gate, even for an incomplete attempt.
[ ! -e "$recovery" ] || exit 0
[ -f param-test.enabled ] || exit 0
mkdir /tmp/ipb217_param_v03.once 2>/dev/null || exit 0
exec > ipb217-param-status.txt 2>&1
echo 'IPB217 NATIVE PARAM WLAN TEST v0.3'
work=/tmp/ipb217_param_v03
pid=; paused=0; attempted=0; guard=; prepared=0
boot=062d8061b69c3348c47b77f854896c81
media=9e46c4fa5cac68c2de2971dc906e3567
fingerprint() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
same_file() { h1=$(fingerprint "$1") && h2=$(fingerprint "$2") && [ -n "$h1" ] && [ "$h1" = "$h2" ]; }
refuse() { echo "$1"; sync; exit 1; }
cleanup() {
 if [ -n "$guard" ]; then kill "$guard" 2>/dev/null || :; wait "$guard" 2>/dev/null || :; fi
 if [ "$paused" -eq 1 ] && [ "$attempted" -eq 0 ] && [ "$(fingerprint "/proc/$pid/exe")" = "$boot" ]; then
  kill -CONT "$pid" 2>/dev/null || :
  echo PREWRITE_PAUSE_RELEASED
 elif [ "$attempted" -eq 1 ]; then echo POWER_CYCLE_REQUIRED_DO_NOT_RETRY; fi
 # Only our explicitly prepared temporary files are removed. Recovery on SD is retained.
 if [ "$prepared" -eq 1 ]; then
  rm -f "$work/param" "$work/snapshot.bin" "$work/expected.bin" "$work/state.txt" 2>/dev/null || :
 fi
 unset ssid pass
 sync
}
trap cleanup 0
trap 'exit 1' 1 2 15
[ "$(fingerprint /moobox/bin/app_boot)" = "$boot" ] && [ "$(fingerprint /moobox/bin/app_media)" = "$media" ] || refuse FIRMWARE_REFUSED
[ -c /dev/mtd7 ] && grep -q '^mtd7: 00020000 00001000 "PARAM"$' /proc/mtd || refuse PARAM_GEOMETRY_REFUSED
[ -f wifi.txt ] && [ ! -L wifi.txt ] || refuse WIFI_CONFIG_MISSING
ssid=; pass=; extra=
{
 IFS= read -r ssid || :
 IFS= read -r pass || :
 if IFS= read -r extra || [ -n "$extra" ]; then refuse WIFI_CONFIG_EXTRA_LINE; fi
} < wifi.txt
cr=$(printf '\r');ssid=${ssid%"$cr"};pass=${pass%"$cr"}
[ "${#ssid}" -ge 1 ] && [ "${#ssid}" -le 32 ] && [ "${#pass}" -ge 8 ] && [ "${#pass}" -le 63 ] || refuse WIFI_LENGTH_REFUSED
printf '%s\n' "$ssid" | grep -Eq '^[ -~]+$' || refuse WIFI_NONASCII_REFUSED
printf '%s\n' "$pass" | grep -Eq '^[ -~]+$' || refuse WIFI_NONASCII_REFUSED
case "$ssid:$pass" in *REPLACE_WITH*) refuse WIFI_PLACEHOLDER_REFUSED;; esac
# The factory WSM has 188 plaintext bytes and 260-byte record capacity;
# conservatively require the later direct-mode AES candidate to fit.
[ "$(((${#ssid}+2)/3 + (${#pass}+2)/3))" -le 17 ] || refuse FUTURE_SDK_RECORD_CAPACITY_REFUSED
for item in 'ipb217_ram_state_arm:b976ad18e628b71cbde66dc4cc316c47' 'ipb217_param_state_arm:78b153de4cfe9a035eb03fba4cadb77f' 'ipb217_param_expected_arm:11b1b472dc85b495ab0d268d0c8602f5' 'ipb217_param_cli_patch_arm:0aadd80ce4e752501eca7e57c568c6d3'; do
 helper="./provision_probe/${item%:*}"
 [ -f "$helper" ] && [ ! -L "$helper" ] && [ "$(fingerprint "$helper")" = "${item#*:}" ] && chmod +x "$helper" || refuse HELPER_REFUSED
done
# Require the exact running stock process and a cold boot within a bounded window.
for pp in /proc/[0-9]*; do
 [ -r "$pp/comm" ] || continue
 IFS= read -r comm < "$pp/comm" || continue
 [ "$comm" = app_boot ] || continue
 [ "$(fingerprint "$pp/exe")" = "$boot" ] || continue
 [ -z "$pid" ] || refuse MULTIPLE_APP_BOOT
 pid=${pp#/proc/}
done
[ -n "$pid" ] || refuse APP_BOOT_MISSING
proc="/proc/$pid"
verify_process() {
 [ "$(fingerprint "$proc/exe")" = "$boot" ] && grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps"
}
map_range() {
 lo=$((0x$1)); end=$((lo+$2))
 while read -r bounds perm rest; do
  case "$perm" in rw*) ;; *) continue;; esac
  low=${bounds%-*}; high=${bounds#*-}
  [ "$lo" -ge "$((0x$low))" ] && [ "$end" -le "$((0x$high))" ] && return 0
 done < "$proc/maps"
 return 1
}
boot_window() {
 IFS=' ' read -r up rest < /proc/uptime || return 1
 [ "${up%%.*}" -lt 35 ] && [ ! -e /tmp/sleep_flag ]
}
verify_process && map_range 2c91e8 136 && map_range 25e680 24 && map_range 25ea81 256 && boot_window || refuse LIVE_GUARD_REFUSED
# Temp executable must be on volatile storage, with enough available memory.
# Refuse rather than write a modified executable to an unknown persistent mount.
if grep -q ' /tmp ' /proc/mounts; then
 grep -Eq ' /tmp (tmpfs|ramfs|rootfs) ' /proc/mounts || refuse TMP_RAM_MOUNT_UNCONFIRMED
else
 grep -Eq ' / (tmpfs|ramfs|rootfs) ' /proc/mounts || refuse TMP_RAM_MOUNT_UNCONFIRMED
fi
mem=
while read -r label value unit; do
 [ "$label" = MemAvailable: ] || continue
 mem=$value; break
done < /proc/meminfo
case "$mem" in ''|*[!0-9]*) refuse AVAILABLE_MEMORY_UNREADABLE;; esac
echo "AVAILABLE_MEMORY_KIB=$mem"
[ "$mem" -ge 4096 ] || refuse AVAILABLE_MEMORY_LOW
mkdir "$work" || refuse TEMP_WORK_REFUSED
prepared=1
./provision_probe/ipb217_ram_state_arm "$proc/mem" > "$work/state.txt" || refuse NATIVE_STATE_PROBE_REFUSED
cat "$work/state.txt"
for field in SDK_NC_TYPE=00000002 SDK_MODE=00000000 SDK_STATUS=00000000 SDK_AUTO_RECOVER=00000000 SDK_AUTO_CONNECT=00000000 SDK_SSID_PRESENT=00000000 SDK_PASSWORD_PRESENT=00000000 PARAM_LIVE_HEADER_VALID=00000001 PARAM_LIVE_SSID_PRESENT=00000000 PARAM_LIVE_PASSWORD_PRESENT=00000000; do
 grep -q "^$field$" "$work/state.txt" || refuse NOT_FACTORY_WLAN_STATE
done
# Construct independent expected image from exact current partition. This is a RAM file only.
cat /dev/mtd7 > "$work/snapshot.bin" || refuse PARAM_SNAPSHOT_READ_FAILED
cp "$work/snapshot.bin" "$work/expected.bin" || refuse EXPECTED_COPY_FAILED
./provision_probe/ipb217_param_expected_arm "$ssid" "$pass"
rc=$?; echo "PARAM_PREDICTION_RC=$rc"
[ "$rc" -eq 1 ] || refuse EXPECTED_PREDICTION_REFUSED
anticipated=$(fingerprint "$work/expected.bin") || refuse EXPECTED_HASH_FAILED
# Create a temporary copy of the exact native executable, not an installed binary.
cp /moobox/bin/app_boot "$work/param" || refuse TEMP_CLI_COPY_FAILED
[ "$(fingerprint "$work/param")" = "$boot" ] || refuse TEMP_CLI_STOCK_HASH_REFUSED
./provision_probe/ipb217_param_cli_patch_arm
rc=$?; echo "CLI_PATCH_RC=$rc"
[ "$rc" -eq 0 ] && [ "$(fingerprint "$work/param")" = 79c18961f95202dd5f70b8716347df73 ] && chmod +x "$work/param" || refuse TEMP_CLI_PATCH_REFUSED
# Exact read-only recovery capture. The folder prevents automatic repeated saves.
mkdir "$recovery" || refuse PRIVATE_RECOVERY_CREATE_FAILED
cp "$work/snapshot.bin" "$recovery/param-before.bin" || refuse PRIVATE_RECOVERY_COPY_FAILED
sync
same_file "$work/snapshot.bin" "$recovery/param-before.bin" || refuse PRIVATE_RECOVERY_READBACK_FAILED
echo PRIVATE_PARAM_RECOVERY_VERIFIED
other_param_owner() {
 for pp in /proc/[0-9]*; do
  [ "$pp" != "$proc" ] || continue
  [ -d "$pp/fd" ] || continue
  if ls -l "$pp/fd" 2>/dev/null | grep -Eq '/dev/mtd(block)?7([^0-9]|$)'; then return 0; fi
 done
 return 1
}
! other_param_owner || refuse OTHER_PARAM_OWNER_REFUSED
verify_process && boot_window && same_file /dev/mtd7 "$work/snapshot.bin" || refuse PREPAUSE_STATE_CHANGED
echo READY_TO_PAUSE_STOCK_PROCESS
sync
# Pre-write rescue only: once the gate exists, never resume stale cached PARAM.
(
 sleep 10
 [ ! -e "$work/write_started" ] || exit 0
 [ "$(fingerprint "$proc/exe")" = "$boot" ] || exit 0
 [ ! -e "$work/write_started" ] || exit 0
 kill -CONT "$pid" 2>/dev/null || :
) &
guard=$!
paused=1
kill -STOP "$pid" 2>/dev/null || refuse PROCESS_STOP_FAILED
quiescent() {
 total=0; stopped=0
 for t in "$proc"/task/[0-9]*/status; do
  [ -r "$t" ] || continue
  total=$((total+1)); grep -q '^State:[[:space:]]*T' "$t" && stopped=$((stopped+1))
 done
 [ "$total" -gt 0 ] && [ "$total" -eq "$stopped" ]
}
tries=0
while ! quiescent; do
 tries=$((tries+1)); [ "$tries" -lt 3 ] || refuse THREAD_STOP_REFUSED; sleep 1
done
echo "ALL_THREADS_STOPPED=$total"
verify_process && boot_window && same_file /dev/mtd7 "$work/snapshot.bin" && ! other_param_owner && quiescent || refuse PAUSED_PREWRITE_REFUSED
: > "$work/write_started" || refuse WRITE_GATE_FAILED
kill "$guard" 2>/dev/null || :; wait "$guard" 2>/dev/null || :; guard=
quiescent || refuse PAUSE_LOST_BEFORE_ATTEMPT
# Persist one-shot marker and retain originals before the native save call.
printf 'One native PARAM save attempt. Do not retry. Keep private backup.\n' > "$recovery/ATTEMPT_STARTED.txt" || refuse ATTEMPT_MARK_FAILED
sync
quiescent && boot_window && same_file /dev/mtd7 "$work/snapshot.bin" || refuse FINAL_PREWRITE_REFUSED
attempted=1
echo NATIVE_PARAM_SAVE_START
sync
# Original native save routine, invoked once with bounded literal SSID/pass.
# Do not display arguments or native CLI stdout, and never interrupt the flash writer.
"$work/param" set sys "$ssid" "$pass" >/dev/null 2>&1
rc=$?; echo "NATIVE_PARAM_SAVE_RC=$rc"
sync
cat /dev/mtd7 > "$recovery/param-after.bin" || refuse PARAM_READBACK_CAPTURE_FAILED
sync
./provision_probe/ipb217_param_state_arm /dev/mtd7
prc=$?; echo "PARAM_POSTCHECK_RC=$prc"
[ "$prc" -eq 0 ] && [ "$(fingerprint "$recovery/param-after.bin")" = "$anticipated" ] && same_file /dev/mtd7 "$recovery/param-after.bin" || refuse PARAM_READBACK_MISMATCH_NO_RETRY
printf 'Exact predicted primary PARAM readback verified. Power cycle required.\n' > "$recovery/COMMIT_COMPLETE.txt" || refuse COMPLETION_MARK_FAILED
sync
echo PARAM_PRIMARY_EXPECTED_READBACK_VERIFIED
echo PARAM_ONLY_COMMIT_COMPLETE
echo SDK_DATABASES_NOT_CHANGED_BY_THIS_PACKAGE
# app_boot stays quiesced after write until manual power cycle; no RAM alteration.
echo POWER_OFF_REMOVE_SD_THEN_REBOOT
sync
exit 0
