#!/bin/sh
# Capture AV from the existing stock loopback media transport; no WLAN or flash writes.
cd /tmp/sdcard || exit 1
export LC_ALL=C
out=$1
pid=$2
perf=${3:-baseline}
case "$perf" in fast|baseline) ;; *) exit 1;; esac
case "$out" in wake_config_logs/slot_[1-8]) ;; *) exit 1;; esac
case "$pid" in ''|*[!0-9]*) exit 1;; esac
[ -d "$out" ] || exit 1
proc=/proc/$pid
hash() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
now() {
 IFS=' ' read -r up rest < /proc/uptime || return 1
 sec=${up%%.*}
 case "$sec" in ''|*[!0-9]*) return 1;; esac
}
now || exit 1
echo "PERF_MEDIA_ENTER=$up MODE=$perf"
boot=ee42654b4a9c07e96988cb1fc83ae9df
[ "$(hash /moobox/bin/app_boot)" = "$boot" ] &&
 [ "$(hash "$proc/exe")" = "$boot" ] &&
 [ "$(hash /moobox/bin/app_media)" = 9e46c4fa5cac68c2de2971dc906e3567 ] ||
 { echo MEDIA_FIRMWARE_REFUSED; exit 1; }
cr=$(printf '\r')
IFS= read -r receiver < receiver_ip.txt || exit 1
receiver=${receiver%"$cr"}
[ "$receiver" = 192.168.50.10 ] || { echo MEDIA_RECEIVER_REFUSED; exit 1; }
ram=./provision_probe/ipc271_camera_ram_read_arm
[ "$(hash "$ram")" = 1f426af3493a1078ff5ff28f73807949 ] || exit 1
alive() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$pid" 2>/dev/null &&
 now && [ "$sec" -lt 135 ] || return 1
 values=$("$ram" "$proc/mem") || return 1
 printf '%s\n' "$values" | grep -q '^NATIVE_SLEEP=00000000$'
}
expected_ip() { ifconfig iot0 2>/dev/null | grep -Eq 'inet addr:192[.]168[.]50[.]21([[:space:]]|$)'; }
now || exit 1
echo "PERF_MEDIA_HASHES_OK=$up"
while alive; do
 if expected_ip && grep -q ':138A ' /proc/net/tcp; then break; fi
 [ "$sec" -lt 17 ] || { echo MEDIA_NOT_READY; exit 1; }
 if [ "$perf" = fast ]; then usleep 250000; else sleep 1; fi
done
alive && [ "$sec" -lt 18 ] && expected_ip && grep -q ':138A ' /proc/net/tcp ||
 { echo MEDIA_NATIVE_SLEEP_OR_LATE; exit 0; }
echo "PERF_MEDIA_PREREQUISITES=$up"
stream_exe=./provision_probe/ipc271_stream_arm
[ "$(hash "$stream_exe")" = a7d5732f556f0959b8aab9eb3eec913c ] ||
 { echo MEDIA_HELPER_HASH_REFUSED; exit 1; }
ring_kib=1024
avail=
grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|Slab):' /proc/meminfo > "$out/memory_before.txt"
while read -r key value rest; do
 case "$key" in MemAvailable:) avail=$value; break;; esac
done < /proc/meminfo
mode=1m
[ ! -f ipc271_ring_mode.txt ] || IFS= read -r mode < ipc271_ring_mode.txt
mode=${mode%"$cr"}
if [ "$mode" = 2m ]; then
 case "$avail" in
  ''|*[!0-9]*) echo MEDIA_RING_MEMORY_UNKNOWN_USE_BASELINE;;
  *)
   if [ "$avail" -ge 12288 ] &&
    [ "$(hash ./provision_probe/ipc271_stream_2m_arm)" = 08d4bb8ef9adecb1584c2c1493a21d2d ]; then
    stream_exe=./provision_probe/ipc271_stream_2m_arm; ring_kib=2048
   else echo MEDIA_RING_LOW_MEMORY_OR_HASH_USE_BASELINE; fi;;
 esac
fi
echo "requested_ring=$mode"
echo "selected_ring_kib=$ring_kib"
echo "mem_available_kib=${avail:-unknown}"
stream=
clock=
speaker=
cleanup() {
 for child in "$speaker" "$clock" "$stream"; do
  [ -n "$child" ] || continue
  kill "$child" 2>/dev/null || :
  wait "$child" 2>/dev/null || :
 done
 sync
}
trap cleanup 0
trap 'exit 1' 1 2 15
chmod +x "$stream_exe" || exit 1
alive || exit 0
echo "MEDIA_START_UPTIME=$up"
"$stream_exe" > "$out/stream.txt" 2>&1 &
stream=$!
sh ./ipc271_clock.sh "$out" "$stream" "$receiver" > "$out/clock.txt" 2>&1 &
clock=$!
# Independent speaker worker; never delay the already running AV pipeline.
sh ./wake_speaker.sh "$out" "$pid" "$stream" "$receiver" > "$out/speaker_status.txt" 2>&1 &
speaker=$!
while kill -0 "$stream" 2>/dev/null; do
 if ! alive; then echo MEDIA_NATIVE_SLEEP_OR_CAP; kill "$stream" 2>/dev/null || :; break; fi
 sleep 1
done
wait "$stream"
echo "stream_exit=$?"
now && echo "PERF_MEDIA_FINISH=$up"
stream=
grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|Slab):' /proc/meminfo > "$out/memory_after.txt"
echo MEDIA_COMPLETE
