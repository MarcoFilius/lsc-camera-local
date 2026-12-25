#!/bin/sh
# One local HTTP clock read per natural wake; starts only after AV is flowing.
# Adapted from the MIT-licensed IPB217 V27.1 worker. Does not extend native wake.
cd /tmp/sdcard || exit 1
export LC_ALL=C
out=$1
p=$2
ip=$3
case "$out" in wake_config_logs/slot_*) ;; *) exit 1;; esac
case "$p" in ''|*[!0-9]*) exit 1;; esac
case "$ip" in ''|*[!0-9.]*) exit 1;; esac
[ -d "$out" ] || exit 1
alive() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$p" 2>/dev/null
}
w=
timer=
cleanup() {
 for child in "$w" "$timer"; do
  [ -n "$child" ] || continue
  kill "$child" 2>/dev/null || :
  wait "$child" 2>/dev/null || :
 done
}
trap cleanup 0
trap 'exit 1' 1 2 15
echo IPC271_LOCAL_CLOCK
i=0
while [ "$i" -lt 12 ]; do
 alive || { echo native_sleep_or_media_ended; exit 0; }
 if grep -q '^wire_bytes=[1-9][0-9]*$' "$out/stream.txt" 2>/dev/null; then
  break
 fi
 sleep 1
 i=$((i+1))
done
[ "$i" -lt 12 ] || { echo av_not_ready; exit 0; }
alive || { echo native_sleep_or_media_ended; exit 0; }
read up rest < /proc/uptime
echo "ready_uptime=$up"
url="http://$ip:8561/clock"
echo "clock_url=$url"
busybox wget -S -O /dev/null "$url" > "$out/clock_http_headers.txt" 2>&1 &
w=$!
# Limit the HTTP operation to approximately three seconds, including native sleep.
(
 j=0
 while [ "$j" -lt 3 ] && alive; do
  sleep 1
  j=$((j+1))
 done
 kill "$w" 2>/dev/null || :
) &
timer=$!
wait "$w"
rc=$?
w=
kill "$timer" 2>/dev/null || :
wait "$timer" 2>/dev/null || :
timer=
echo "wget_exit=$rc"
[ "$rc" -eq 0 ] || { echo clock_http_failed; exit 1; }
alive || { echo native_sleep_or_media_ended; exit 0; }
sh ./ipc271_time.sh "$out/clock_http_headers.txt" > "$out/time_sync.txt" 2>&1
rc=$?
echo "time_sync_exit=$rc"
exit "$rc"
