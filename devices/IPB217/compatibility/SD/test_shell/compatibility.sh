#!/bin/sh
# Read-only compatibility probe: no credentials or configuration readback.
cd /tmp/sdcard || exit 1
exec > lsc-compatibility.txt 2>&1
echo "LSC IPB217 compatibility check"
echo "SDK:"
cat /etc/Version
echo "Executable MD5 fingerprints:"
md5sum /moobox/bin/app_boot /moobox/bin/app_media
boot=$(md5sum /moobox/bin/app_boot)
media=$(md5sum /moobox/bin/app_media)
case "$boot" in 062d8061b69c3348c47b77f854896c81*) ;; *) echo UNSUPPORTED_APP_BOOT; sync; exit 1;; esac
case "$media" in 9e46c4fa5cac68c2de2971dc906e3567*) ;; *) echo UNSUPPORTED_APP_MEDIA; sync; exit 1;; esac
echo MATCHED_EXECUTABLES
sync
