#!/bin/sh
# IPB217 owner-only backup capture, v0.2.2. Native data sources read only.
# Writes private backup files and a redacted status file only to the SD card.
cd /tmp/sdcard || exit 1
export LC_ALL=C
[ -f private-backup.enabled ] || exit 0
mkdir /tmp/ipb217_backup_v022.once 2>/dev/null || exit 0
exec > ipb217-backup-status.txt 2>&1
trap 'sync' 0
trap 'exit 1' 1 2 15
umask 077
echo 'IPB217 PRIVATE BACKUP v0.2.2 (READ ONLY DEVICE INPUTS)'
check_hash() {
 h=$(md5sum "$1" 2>/dev/null) || return 1
 [ "${h%% *}" = "$2" ]
}
check_hash /moobox/bin/app_boot 062d8061b69c3348c47b77f854896c81 && check_hash /moobox/bin/app_media 9e46c4fa5cac68c2de2971dc906e3567 || { echo FIRMWARE_REFUSED; exit 1; }
echo FINGERPRINTS_MATCH
for spec in '0 00010000 SPL' '1 00001000 ENV' '2 00001000 ENVBK' '3 00010000 DTB' '4 0024b000 KERNEL' '5 000c8000 ROOTFS' '6 00004000 FACTORY' '7 00020000 PARAM' '8 00010000 CONFIG' '9 00020000 USR_CONFIG' '10 0044f000 APP2' '11 00028000 FASTSYS'; do
 set -- $spec
 grep -q "^mtd$1: $2 00001000 \"$3\"$" /proc/mtd && [ -c "/dev/mtd$1" ] || { echo "PARTITION_GEOMETRY_REFUSED=$1"; exit 1; }
done
grep -q '^/dev/mtdblock9 /tmp/usr_config jffs2 ' /proc/mounts || { echo USR_CONFIG_MOUNT_REFUSED; exit 1; }
for cmd in ls cp cat md5sum; do command -v "$cmd" >/dev/null 2>&1 || { echo "TOOL_MISSING=$cmd"; exit 1; }; done
# wc is an unavailable BusyBox applet on the reference IPB217. The actual
# ls -ln field layout was observed on this device in v0.1.
size_bytes() {
 line=$(ls -ln "$1" 2>/dev/null) || return 1
 set -- $line
 [ "$#" -ge 5 ] || return 1
 case "$5" in ''|*[!0-9]*) return 1;; esac
 printf '%s\n' "$5"
}
# Never overwrite a private backup, including a partial backup.
out=ipb217-private-backup
mkdir "$out" || { echo BACKUP_DIRECTORY_EXISTS_OR_UNWRITABLE; exit 1; }
# Capture the full partition inventory first. The raw images are not an atomic
# filesystem snapshot. PARAM and the regular database files get a fresh,
# separately verified snapshot in a short stable window afterwards.
for spec in '0 00010000 SPL' '1 00001000 ENV' '2 00001000 ENVBK' '3 00010000 DTB' '4 0024b000 KERNEL' '5 000c8000 ROOTFS' '6 00004000 FACTORY' '7 00020000 PARAM' '8 00010000 CONFIG' '9 00020000 USR_CONFIG' '10 0044f000 APP2' '11 00028000 FASTSYS'; do
 set -- $spec
 src="/dev/mtd$1"; dst="$out/mtd${1}_${3}.bin"; expected=$((0x$2))
 cat "$src" > "$dst" || { echo "MTD_COPY_FAILED=$1"; exit 1; }
 n=$(size_bytes "$dst") || { echo "MTD_SIZE_CHECK_FAILED=$1"; exit 1; }
 [ "$n" -eq "$expected" ] || { echo "MTD_SIZE_REFUSED=$1"; exit 1; }
 echo "MTD_CAPTURED=$1 SIZE_BYTES=$expected"
 sync
done
# Native startup may rewrite the SDK backup DB during an ordinary read.
# Try up to six short, complete snapshot windows, without quiescing firmware.
# Never print even hashes of the private target inputs.
stage="$out/.snapshot"
mkdir "$stage" || { echo SNAPSHOT_STAGE_CREATE_FAILED; exit 1; }
digest() {
 h=$(md5sum "$1" 2>/dev/null) || return 1
 [ -n "$h" ] || return 1
 printf '%s\n' "${h%% *}"
}
source_hashes() {
 for name in tuya_user.db tuya_user.db_bak tuya_enckey.db; do
  src="/tmp/usr_config/$name"
  [ -f "$src" ] && [ ! -L "$src" ] && [ -s "$src" ] || return 1
  digest "$src" || return 1
 done
 digest /dev/mtd7 || return 1
}
captured_hashes() {
 for name in tuya_user.db tuya_user.db_bak tuya_enckey.db mtd7_PARAM.bin; do
  digest "$stage/$name" || return 1
 done
}
capture_attempt() {
 before=$(source_hashes) || { echo SNAPSHOT_SOURCE_READ_FAILED; return 1; }
 for name in tuya_user.db tuya_user.db_bak tuya_enckey.db; do
  cp "/tmp/usr_config/$name" "$stage/$name" 2>/dev/null || { echo "SDK_COPY_FAILED=$name"; return 1; }
 done
 cat /dev/mtd7 > "$stage/mtd7_PARAM.bin" || { echo PARAM_COPY_FAILED; return 1; }
 n=$(size_bytes "$stage/mtd7_PARAM.bin") || { echo PARAM_SIZE_CHECK_FAILED; return 1; }
 [ "$n" -eq 131072 ] || { echo PARAM_SIZE_REFUSED; return 1; }
 copied=$(captured_hashes) || { echo SNAPSHOT_READBACK_FAILED; return 1; }
 after=$(source_hashes) || { echo SNAPSHOT_SOURCE_RECHECK_FAILED; return 1; }
 [ "$before" = "$copied" ] && [ "$copied" = "$after" ] || { echo SNAPSHOT_CHANGED_DURING_CAPTURE; return 1; }
 return 0
}
i=1
while [ "$i" -le 6 ]; do
 echo "SNAPSHOT_ATTEMPT=$i"
 if capture_attempt; then
  echo SNAPSHOT_WINDOW_MATCHED
  break
 fi
 sync
 i=$((i+1))
 [ "$i" -gt 6 ] || sleep 1
done
[ "$i" -le 6 ] || { echo NO_STABLE_SNAPSHOT_WINDOW; exit 1; }
# Promote only the verified captures on SD; replace the earlier SD PARAM image,
# not the native partition. The original raw USR_CONFIG image remains available.
for name in tuya_user.db tuya_user.db_bak tuya_enckey.db mtd7_PARAM.bin; do
 cp "$stage/$name" "$out/$name" || { echo "SNAPSHOT_PROMOTION_FAILED=$name"; exit 1; }
 a=$(digest "$stage/$name") && b=$(digest "$out/$name") && [ "$a" = "$b" ] || { echo "SNAPSHOT_PROMOTION_CHECK_FAILED=$name"; exit 1; }
 echo "STABLE_FILE_CAPTURED=$name"
done
# The stage is also private. Cleanup failure must not invalidate the verified
# copies; the owner will retain/remove the entire private backup directory.
for name in tuya_user.db tuya_user.db_bak tuya_enckey.db mtd7_PARAM.bin; do
 rm -f "$stage/$name" 2>/dev/null || echo SNAPSHOT_TEMP_CLEANUP_REQUIRES_PC
done
rmdir "$stage" 2>/dev/null || echo SNAPSHOT_STAGE_CLEANUP_REQUIRES_PC
sync
# Marker contents are deliberately non-secret. Full MTD capture is not atomic.
printf 'IPB217 v0.2.2: all partition lengths and a stable SDK/PARAM capture window validated\n' > "$out/backup.complete" || exit 1
sync
echo SDK_AND_PARAM_SNAPSHOT_STABLE
# Remove intent marker from SD only, never from native filesystem.
rm -f private-backup.enabled || { echo BACKUP_COMPLETE_REMOVE_MARKER_MANUALLY; exit 0; }
echo BACKUP_COMPLETE
sync
