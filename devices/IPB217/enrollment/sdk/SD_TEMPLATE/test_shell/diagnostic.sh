#!/bin/sh
# IPB217 staged SDK direct-mode test. Requires verified v0.3 PARAM save.
# IPB217 USR_CONFIG: one-shot, backup-first verified scoped WLAN record save.
# This intentionally does NOT start Wi-Fi on the commit boot.
cd /tmp/sdcard || exit 1
export LC_ALL=C
umask 077
recovery=ipb217-sdk-private-recovery
# Never overwrite recovery files, repeat a commit, or rotate its logs.
[ ! -e "$recovery" ] || exit 0
mkdir /tmp/ipb217_sdk_v04.once 2>/dev/null || exit 0
[ -f sdk-test.enabled ] || exit 0
exec > ipb217-sdk-status.txt 2>&1
echo IPB217_SDK_WLAN_DIRECT_V0_4
refuse() { echo "$1"; sync; exit 1; }
fingerprint() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
same_file() {
 h1=$(fingerprint "$1") && h2=$(fingerprint "$2") && [ "$h1" = "$h2" ]
}
base=/tmp/usr_config
work=/tmp/ipb217_sdk_v04
primary=tuya_user.db
backup=tuya_user.db_bak
key=tuya_enckey.db
boot=062d8061b69c3348c47b77f854896c81
keyhash=__PRIVATE_DRYRUN_KEY_MD5__
[ "$(fingerprint /moobox/bin/app_boot)" = "$boot" ] && [ "$(fingerprint /moobox/bin/app_media)" = 9e46c4fa5cac68c2de2971dc906e3567 ] || refuse UNSUPPORTED_FIRMWARE
grep -q '^mtd9: 00020000 00001000 "USR_CONFIG"$' /proc/mtd || refuse MTD_LAYOUT_REFUSED
grep -q '^/dev/mtdblock9 /tmp/usr_config jffs2 rw[, ]' /proc/mounts || refuse MOUNT_REFUSED
space=$(df -k "$base" 2>/dev/null | { read -r header; read -r dev total used avail rest; [ "$dev" = /dev/mtdblock9 ] && printf '%s\n' "$avail"; })
case "$space" in ''|*[!0-9]*) refuse FREE_SPACE_UNREADABLE;; esac
echo "AVAILABLE_KIB=$space"
[ "$space" -ge 32 ] || refuse FREE_SPACE_REFUSED
for f in "$primary" "$backup" "$key"; do
 [ -f "$base/$f" ] && [ ! -L "$base/$f" ] || refuse FILE_LAYOUT_REFUSED
done
[ "$(fingerprint "$base/$key")" = "$keyhash" ] || refuse KEY_REFUSED
pid=
for pp in /proc/[0-9]*; do
 [ -r "$pp/comm" ] || continue
 IFS= read -r comm < "$pp/comm" || continue
 [ "$comm" = app_boot ] || continue
 [ "$(fingerprint "$pp/exe")" = "$boot" ] || continue
 [ -z "$pid" ] || refuse MULTIPLE_APP_BOOT
 pid=${pp#/proc/}
done
[ -n "$pid" ] || refuse APP_BOOT_MISSING
proc=/proc/$pid
grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps" || refuse APP_MAPPING_REFUSED
verify_helpers() {
 for item in "ipb217_sdk_db_dryrun_arm:__PRIVATE_DRYRUN_HELPER_MD5__" "ipb217_sdk_commit_backup_arm:__PRIVATE_COMMIT_BACKUP_MD5__" "ipb217_sdk_commit_primary_arm:__PRIVATE_COMMIT_PRIMARY_MD5__" "ipb217_ram_state_arm:b976ad18e628b71cbde66dc4cc316c47" "ipb217_ram_match_arm:__PRIVATE_RAM_MATCH_MD5__"; do
  f=./provision_probe/${item%:*}
  [ -f "$f" ] && [ ! -L "$f" ] && [ "$(fingerprint "$f")" = "${item#*:}" ] || return 1
  chmod 700 "$f" || return 1
 done
}
verify_helpers || refuse HELPER_REFUSED
[ -f wifi.txt ] && [ ! -L wifi.txt ] && [ "$(fingerprint wifi.txt)" = "__PRIVATE_WIFI_MD5__" ] || refuse WIFI_FILE_CHANGED_REGENERATE
{
 IFS= read -r ssid || refuse WIFI_FILE_REFUSED
 IFS= read -r pass || refuse WIFI_FILE_REFUSED
} < wifi.txt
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
[ "$mem" -ge 2048 ] || refuse AVAILABLE_MEMORY_LOW
verify_process && map_range 2c91e8 136 && map_range 25e680 24 && map_range 25ea81 256 && boot_window || refuse LIVE_GUARD_REFUSED
mkdir "$work" || refuse RAM_WORK_REFUSED
check_live() {
 verify_process && boot_window || return 1
 ./provision_probe/ipb217_ram_state_arm "$proc/mem" > "$work/state.txt" || return 1
 cat "$work/state.txt"
 for field in SDK_NC_TYPE=00000002 SDK_MODE=00000000 SDK_STATUS=00000000 SDK_AUTO_RECOVER=00000000 SDK_AUTO_CONNECT=00000000 SDK_SSID_PRESENT=00000000 SDK_PASSWORD_PRESENT=00000000 PARAM_LIVE_HEADER_VALID=00000001 PARAM_LIVE_SSID_PRESENT=00000001 PARAM_LIVE_PASSWORD_PRESENT=00000001; do
  grep -q "^$field$" "$work/state.txt" || return 1
 done
 ./provision_probe/ipb217_ram_match_arm "$proc/mem" "$ssid" "$pass" >/dev/null 2>&1 || return 1
 echo NATIVE_PARAM_RAM_MATCH_VERIFIED
}
paused=0
attempted=0
guard=
cleanup() {
 if [ -n "$guard" ]; then kill "$guard" 2>/dev/null || :; wait "$guard" 2>/dev/null || :; fi
 # An SDK that has seen a live file change must never resume with
 # stale cached database state. A power cycle is required instead.
 if [ "$paused" -eq 1 ] && [ "$attempted" -eq 0 ]; then
  if verify_process; then kill -CONT "$pid" 2>/dev/null || :; echo PREWRITE_PAUSE_RELEASED; fi
 elif [ "$attempted" -eq 1 ]; then echo POWER_CYCLE_REQUIRED_DO_NOT_RETRY; fi
 rm -f "$work/dry.bin" "$work/state.txt" "$work/original_$primary" "$work/original_$backup" "$work/candidate_$primary" "$work/candidate_$backup"
 sync
}
trap cleanup 0
trap 'exit 1' 1 2 15
check_live || refuse NATIVE_WLAN_OR_FACTORY_STATE_REFUSED

for f in "$backup" "$primary"; do
 cat "$base/$f" > "$work/original_$f" || refuse ORIGINAL_COPY_FAILED
 same_file "$base/$f" "$work/original_$f" || refuse ORIGINAL_CHANGED
 cat "$work/original_$f" > "$work/dry.bin" || refuse DRY_COPY_FAILED
 ./provision_probe/ipb217_sdk_db_dryrun_arm >/dev/null 2>&1
 rc=$?
 echo "DRYRUN=$f RC=$rc"
 [ "$rc" -eq 0 ] || refuse DRYRUN_REFUSED
 cat "$work/dry.bin" > "$work/candidate_$f" || refuse CANDIDATE_COPY_FAILED
 same_file "$work/dry.bin" "$work/candidate_$f" || refuse CANDIDATE_COPY_CHANGED
 rm -f "$work/dry.bin" || refuse DRY_CLEANUP_FAILED
done
# Save exact original files locally. They may contain private identity
# records, so do not upload this directory or the entire card.
mkdir "$recovery" || refuse RECOVERY_DIR_REFUSED
for f in "$backup" "$primary"; do
 cat "$work/original_$f" > "$recovery/$f" || refuse RECOVERY_COPY_FAILED
 same_file "$work/original_$f" "$recovery/$f" || refuse RECOVERY_COPY_CHANGED
done
printf 'Private originals. Keep offline. Do not upload.\n' > "$recovery/README.txt" || refuse RECOVERY_NOTE_FAILED
sync
for f in "$backup" "$primary"; do
 same_file "$work/original_$f" "$recovery/$f" || refuse RECOVERY_SYNC_VERIFY_FAILED
done
echo PRIVATE_RECOVERY_VERIFIED
# Abort rather than risk a second SDK/other process writing concurrently.
no_other_db_owner() {
 for pp in /proc/[0-9]*; do
  [ "$pp" = "$proc" ] && continue
  [ -d "$pp/fd" ] || continue
  if ls -l "$pp/fd" 2>/dev/null | grep -Eq '/tmp/usr_config/|/dev/mtd(block)?9([^0-9]|$)'; then return 1; fi
  if [ -r "$pp/maps" ] && grep -q '/tmp/usr_config/' "$pp/maps"; then return 1; fi
 done
 return 0
}
no_other_db_owner && check_live || refuse PREPAUSE_STATE_REFUSED
echo PREPARED_READY_TO_PAUSE
sync
# Timer releases an interrupted pre-write pause only. After the write
# gate is created this process must stay paused until manual power-off.
(
 sleep 10
 [ ! -e "$work/write_started" ] || exit 0
 [ "$(fingerprint "$proc/exe")" = "$boot" ] || exit 0
 [ ! -e "$work/write_started" ] || exit 0
 kill -CONT "$pid" 2>/dev/null || :
) &
guard=$!
paused=1
kill -STOP "$pid" 2>/dev/null || refuse STOP_FAILED
quiescent() {
 total=0; stopped=0
 for t in "$proc"/task/[0-9]*/status; do
  [ -r "$t" ] || continue
  total=$((total+1))
  grep -q '^State:[[:space:]]*T' "$t" && stopped=$((stopped+1))
 done
 [ "$total" -gt 0 ] && [ "$total" -eq "$stopped" ]
}
tries=0
while ! quiescent; do
 tries=$((tries+1)); [ "$tries" -lt 3 ] || refuse THREAD_STOP_REFUSED; sleep 1
done
echo "ALL_THREADS_STOPPED=$total"
[ "$(fingerprint "$base/$key")" = "$keyhash" ] || refuse KEY_CHANGED
for f in "$backup" "$primary"; do
 same_file "$work/original_$f" "$base/$f" || refuse LIVE_DB_CHANGED
done
quiescent && check_live && no_other_db_owner && quiescent || refuse PAUSED_PREWRITE_REFUSED
# Once the gate exists, never resume cached SDK even on a write failure.
: > "$work/write_started" || refuse WRITE_GATE_FAILED
# Cancel and reap the rescue timer before authorizing any writer.
kill "$guard" 2>/dev/null || :
wait "$guard" 2>/dev/null || :
quiescent || refuse PAUSE_LOST_BEFORE_WRITE
attempted=1
# Persist intent marker on SD first, then backup-first live writes.
printf 'Write attempted. Do not rerun. Keep originals.\n' > "$recovery/ATTEMPT_STARTED.txt" || refuse ATTEMPT_MARK_FAILED
sync
quiescent && boot_window && no_other_db_owner && [ "$(fingerprint "$base/$key")" = "$keyhash" ] || refuse FINAL_PREWRITE_REFUSED
for f in "$backup" "$primary"; do
 same_file "$work/original_$f" "$base/$f" || refuse FINAL_ORIGINAL_CHANGED
done
echo BACKUP_COMMIT_START
sync
./provision_probe/ipb217_sdk_commit_backup_arm >/dev/null 2>&1
rc=$?; echo "BACKUP_COMMIT_RC=$rc"
[ "$rc" -eq 0 ] || refuse BACKUP_WRITE_FAILED_PRIMARY_UNTOUCHED
same_file "$base/$backup" "$work/candidate_$backup" || refuse BACKUP_READBACK_FAILED_PRIMARY_UNTOUCHED
echo BACKUP_COMMIT_READBACK_VERIFIED
sync
quiescent && no_other_db_owner || refuse PAUSE_LOST_BEFORE_PRIMARY
[ "$(fingerprint "$base/$key")" = "$keyhash" ] || refuse KEY_CHANGED_BEFORE_PRIMARY
same_file "$base/$primary" "$work/original_$primary" || refuse PRIMARY_CHANGED_BACKUP_VALID
echo PRIMARY_COMMIT_START
sync
./provision_probe/ipb217_sdk_commit_primary_arm >/dev/null 2>&1
rc=$?; echo "PRIMARY_COMMIT_RC=$rc"
[ "$rc" -eq 0 ] || refuse PRIMARY_WRITE_FAILED_BACKUP_VERIFIED
same_file "$base/$primary" "$work/candidate_$primary" || refuse PRIMARY_READBACK_FAILED_BACKUP_VERIFIED
same_file "$base/$backup" "$work/candidate_$backup" || refuse FINAL_BACKUP_CHANGED
[ "$(fingerprint "$base/$key")" = "$keyhash" ] || refuse FINAL_KEY_CHANGED
sync
echo BOTH_DATABASES_COMMITTED_AND_VERIFIED
echo SDK_LEFT_PAUSED_POWER_CYCLE_REQUIRED
printf 'Both database writes verified. Power cycle required.\n' > "$recovery/COMMIT_COMPLETE.txt" || refuse COMPLETION_MARK_FAILED
sync
echo SDK_COMMIT_COMPLETE
exit 0
