#!/bin/sh
# One explicitly queued settings batch per PIR wake. No automatic retry.
cd /tmp/sdcard || exit 1
export LC_ALL=C
umask 077
set -f
refuse() { echo "$1"; return 1; }
fingerprint() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
now() { IFS=' ' read -r up rest < /proc/uptime; }
stamp() { now; echo "$1=$up"; }
[ "$#" -ge 1 ] && [ "$#" -le 2 ] || exit 1
pid=$1
perf=${2:-baseline}
case "$perf" in fast|baseline) ;; *) exit 1;; esac
case "$pid" in ''|*[!0-9]*) exit 1;; esac
proc=/proc/$pid
boot=ee42654b4a9c07e96988cb1fc83ae9df
same_process() {
 [ "$(fingerprint "$proc/exe")" = "$boot" ] &&
 grep -q '^00010000-.* r-xp 00000000 .* /moobox/bin/app_boot$' "$proc/maps"
}
guard() {
 [ ! -e /tmp/sleep_flag ] && same_process || return 1
 now
 [ "${up%%.*}" -lt "$1" ] || return 1
 # Exact read-only native sleep and code-signature check.
 current=$(./provision_probe/ipc271_camera_ram_read_arm "$proc/mem") || return 1
 printf '%s\n' "$current" | grep -q '^NATIVE_SLEEP=00000000$'
}
[ "$(fingerprint /moobox/bin/app_boot)" = "$boot" ] && same_process || exit 1
for spec in ipc271_mcu_mode_arm:30527a187e31c52b59797d2aca15e24d ipc271_camera_ram_read_arm:1f426af3493a1078ff5ff28f73807949 ipc271_cfg_expected_arm:90a75bec064680926e858afb8c64bbe7 ipc271_cfg_patch_arm:0e0b53326b4a9c5dacbe67e381a63de4 ipc271_cfg_precheck_arm:3400171b63ef032fadb6eeb6bab4b58c ipc271_cfg_sync_arm:38a57f7fedc51883626c35f0c008ac36; do
 f=./provision_probe/${spec%:*}
 [ "$(fingerprint "$f")" = "${spec#*:}" ] || { echo COMMIT_HELPER_REFUSED; exit 1; }
 chmod 700 "$f" || exit 1
done
./provision_probe/ipc271_mcu_mode_arm "$proc/mem"
cause=$?
echo "MCU_WAKE_CAUSE=$cause"
case "$cause" in
 146) echo COMMIT_TIMER_READ_ONLY; exit 146;;
 0|129|147) ;;
 *) echo COMMIT_UNKNOWN_WAKE_CAUSE; exit 0;;
esac
grep -q '^mtd7: 00020000 00001000 "PARAM"$' /proc/mtd && [ -c /dev/mtd7 ] ||
 { echo COMMIT_GEOMETRY_REFUSED; exit 1; }
# Use unique per-card run numbers (separate from rotating slots).
run=0
[ ! -f config_wake_run.txt ] || IFS= read -r run < config_wake_run.txt
case "$run" in 0) ;; ''|0*|*[!0-9]*|??????????*) run=0;; esac
run=$((run+1))
printf '%s\n' "$run" > config_wake_run.txt || exit 1
echo "WAKE_RUN=$run"
work=/tmp/ipc271_config_apply
mkdir "$work" || { echo COMMIT_RAM_WORK_REFUSED; exit 1; }
trap 'rm -f "$work/snapshot.bin" "$work/expected.bin" "$work/param" "$work/reply.txt" "$work/result.txt"; rmdir "$work" 2>/dev/null || :; sync' 0
trap 'exit 1' 1 2 15
# Prepare the native baseline before Wi-Fi, but only in private RAM.
stamp SNAPSHOT_START
guard 18 || { echo COMMIT_EARLY_GUARD_REFUSED; exit 1; }
cat /dev/mtd7 > "$work/snapshot.bin" || exit 1
cp "$work/snapshot.bin" "$work/expected.bin" || exit 1
before=$(fingerprint "$work/snapshot.bin") || exit 1
baseline=$(./provision_probe/ipc271_cfg_expected_arm '--------------------')
rc=$?
echo "BASELINE_RC=$rc"
[ "$rc" -eq 0 ] && [ "${#baseline}" -eq 20 ] || { echo COMMIT_BASELINE_REFUSED; exit 1; }
case "$baseline" in *[!A-P]*) echo COMMIT_BASELINE_SYNTAX_REFUSED; exit 1;; esac
echo "BASELINE_VECTOR=$baseline"
./provision_probe/ipc271_cfg_precheck_arm "$proc/mem" '--------------------' "$baseline" ||
 { echo COMMIT_LIVE_BASELINE_REFUSED; exit 1; }
stamp BASELINE_READY
# Wait for native association only; no request to connect.
expected_ip() { ifconfig iot0 2>/dev/null | grep -Eq 'inet addr:192[.]168[.]50[.]21([[:space:]]|$)'; }
while ! expected_ip; do
 now
 [ "${up%%.*}" -lt 16 ] && [ ! -e /tmp/sleep_flag ] || { echo COMMIT_IPV4_NOT_READY; exit 1; }
 if [ "$perf" = fast ]; then usleep 250000; else sleep 1; fi
done
stamp IPV4_READY
receiver=
[ ! -f receiver_ip.txt ] || IFS= read -r receiver < receiver_ip.txt
cr=$(printf '\r');receiver=${receiver%"$cr"}
case "$receiver" in 192.168.50.*) host=${receiver#192.168.50.};; *) echo COMMIT_RECEIVER_IP_REFUSED; exit 1;; esac
case "$host" in ''|*[!0-9]*|0*|????*) echo COMMIT_RECEIVER_IP_REFUSED; exit 1;; esac
[ "$host" -le 254 ] && [ "$host" -ne 21 ] || { echo COMMIT_RECEIVER_IP_REFUSED; exit 1; }
fetch() {
 # Bound each network request to 2 seconds; do not extend the wake.
 busybox wget -q -O "$work/$2" "http://$receiver:8561/$1" &
 w=$!
 ( sleep 2; kill "$w" 2>/dev/null ) &
 timer=$!
 wait "$w"; rc=$?
 kill "$timer" 2>/dev/null
 wait "$timer" 2>/dev/null
 return "$rc"
}
# Distinct commit endpoint; an old dry-run receiver cannot authorize writes.
# Report verified primary + backup + live baseline even if a previous
# attempt marker exists. Subsequent wakes remain observational.
guard 18 || { echo COMMIT_BRIDGE_DEADLINE; exit 1; }
stamp BRIDGE_REQUEST_START
if ! fetch "ipc271/config_v2_probe?run=$run&uptime=$up&cause=$cause&values=$baseline" reply.txt; then
 echo COMMIT_BRIDGE_UNREACHABLE_NO_WRITE
 exit 0
fi
stamp BRIDGE_REPLY_AT
IFS= read -r reply < "$work/reply.txt" || :
case "$reply" in
 KEEP) echo BRIDGE_REPLIED_KEEP; exit 0;;
 'APPLY '*) ;;
 *) echo COMMIT_REPLY_REFUSED; exit 1;;
esac
set -- $reply
[ "$#" -eq 4 ] || { echo COMMIT_REPLY_FORMAT_REFUSED; exit 1; }
request_id=$2;reply_run=$3;vector=$4
case "$request_id" in ''|0*|*[!0-9]*|?????????*) echo COMMIT_REQUEST_ID_REFUSED; exit 1;; esac
[ "$reply_run" = "$run" ] || { echo COMMIT_RUN_REFUSED; exit 1; }
[ "${#vector}" -eq 20 ] && [ "$vector" != -------------------- ] || { echo COMMIT_SCOPE_REFUSED; exit 1; }
case "$vector" in *[!A-P-]*) echo COMMIT_SCOPE_REFUSED; exit 1;; esac
echo "COMMIT_REQUEST_ID=$request_id"
echo "COMMIT_VECTOR=$vector"
report() {
 status=$1
 stamp "COMMIT_RESULT_UPTIME"
 echo "COMMIT_RESULT=$status"
 sync
 [ ! -e /tmp/sleep_flag ] && [ "${up%%.*}" -lt 23 ] || { echo BRIDGE_RESULT_DEADLINE; return 0; }
 if fetch "ipc271/config_v2_result?run=$run&request=$request_id&uptime=$up&result=$status" result.txt; then
  IFS= read -r ack < "$work/result.txt" || :
  case "$ack" in OK|KEEP) echo "BRIDGE_RESULT_ACK=$ack";; *) echo BRIDGE_RESULT_ACK_REFUSED;; esac
 else echo BRIDGE_RESULT_UNREACHABLE
 fi
}
# Each request has a permanent private recovery/attempt marker.
private=PRIVATE_HA_CONFIG_RECOVERY_DO_NOT_UPLOAD
recovery=$private/request_$request_id
[ "$cause" -eq 147 ] || { echo COMMIT_WRONG_WAKE_CAUSE; report refused; exit 1; }
[ -f arm_config.txt ] && [ ! -L arm_config.txt ] || { echo COMMIT_NOT_ARMED; report refused; exit 1; }
IFS= read -r armed < arm_config.txt || :
[ "$armed" = ENABLE_HA_CONFIG_BATCH_SAVES ] || { echo COMMIT_NOT_ARMED; report refused; exit 1; }
[ ! -e "$recovery" ] || { echo COMMIT_ALREADY_ATTEMPTED_NO_RETRY; report refused; exit 1; }
guard 12 || { echo COMMIT_DEADLINE_REFUSED; report refused; exit 1; }
stamp CANDIDATE_PREPARE_START
# Only writes the private expected.bin RAM file, verifies both CRCs.
candidate_baseline=$(./provision_probe/ipc271_cfg_expected_arm "$vector")
rc=$?
echo "CANDIDATE_RC=$rc"
[ "$candidate_baseline" = "$baseline" ] && [ "$rc" -eq 1 ] ||
 { echo COMMIT_CANDIDATE_REFUSED; report refused; exit 1; }
stamp CANDIDATE_READY
./provision_probe/ipc271_cfg_precheck_arm "$proc/mem" "$vector" "$baseline" ||
 { report refused; exit 1; }
cp /moobox/bin/app_boot "$work/param" || { report refused; exit 1; }
[ "$(fingerprint "$work/param")" = "$boot" ] || { report refused; exit 1; }
./provision_probe/ipc271_cfg_patch_arm || { report refused; exit 1; }
[ "$(fingerprint "$work/param")" = ce97167d0bf6bb05d3bbac93536e659d ] ||
 { report refused; exit 1; }
chmod 700 "$work/param" || { report refused; exit 1; }
stamp PRIVATE_CLI_READY
anticipated=$(fingerprint "$work/expected.bin") || { report refused; exit 1; }
# The per-request recovery directory is a permanent gate.
# It must exist and be verified BEFORE the native save; never upload it.
[ ! -L "$private" ] && mkdir -p "$private" && mkdir "$recovery" || { report refused; exit 1; }
cat "$work/snapshot.bin" > "$recovery/PARAM_before.bin" || { report refused; exit 1; }
printf '%s\n' 'Private original PARAM; may contain credentials. Never upload.' > "$recovery/README.txt" || { report refused; exit 1; }
printf '%s\n' "Run $run request $request_id authorized for vector $vector" > "$recovery/attempted.txt" ||
 { report refused; exit 1; }
sync
[ "$(fingerprint "$recovery/PARAM_before.bin")" = "$before" ] ||
 { echo COMMIT_RECOVERY_VERIFY_REFUSED; report refused; exit 1; }
stamp PRIVATE_RECOVERY_VERIFIED
# Repeat all guards directly before the native writer; don't resume/retry
# after a failure, even if a grant is retransmitted or HA is restarted.
guard 12 && expected_ip || { echo COMMIT_FINAL_GUARD_REFUSED; report refused; exit 1; }
./provision_probe/ipc271_mcu_mode_arm "$proc/mem"
[ "$?" -eq 147 ] || { echo COMMIT_WAKE_CAUSE_CHANGED; report refused; exit 1; }
./provision_probe/ipc271_cfg_precheck_arm "$proc/mem" "$vector" "$baseline" ||
 { echo COMMIT_FINAL_LIVE_REFUSED; report refused; exit 1; }
[ "$(fingerprint /dev/mtd7)" = "$before" ] ||
 { echo COMMIT_FLASH_CHANGED_REFUSED; report refused; exit 1; }
[ ! -e /tmp/sleep_flag ] || { report refused; exit 1; }
now
[ "${up%%.*}" -lt 12 ] || { echo COMMIT_FINAL_DEADLINE_REFUSED; report refused; exit 1; }
echo "NATIVE_SAVE_START=$up"
# No timeout/kill for a flash writer; never interrupt it intentionally.
"$work/param" set sys bat_led "$vector" >/dev/null 2>&1
rc=$?
stamp NATIVE_SAVE_RETURN
echo "NATIVE_SAVE_RC=$rc"
sync
[ "$(fingerprint /dev/mtd7)" = "$anticipated" ] ||
 { echo COMMIT_FULL_PARTITION_MISMATCH_NO_RETRY; report mismatch; exit 1; }
stamp COMMIT_FULL_PARTITION_MATCH
# Live preference sync is from the previously proven generic backend,
# but only for the requested mapped preference bytes.
same_process && [ ! -e /tmp/sleep_flag ] ||
 { echo COMMIT_RAM_SYNC_SKIPPED_POWER_CYCLE; report flash_verified_ram_uncertain; exit 1; }
./provision_probe/ipc271_cfg_sync_arm "$proc/mem" "$vector" "$baseline"
rc=$?
echo "COMMIT_RAM_SYNC_RC=$rc"
[ "$rc" -eq 0 ] || { report flash_verified_ram_uncertain; exit 1; }
stamp PERSISTENT_SAVE_VERIFIED
printf '%s\n' verified > "$recovery/result.txt"
report verified
exit 0
