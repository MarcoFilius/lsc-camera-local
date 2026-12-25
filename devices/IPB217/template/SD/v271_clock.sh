#!/bin/sh
# V27.1: one HTTP clock read, only after the original event and AV are up.
# No changes to events, Wi-Fi state, native sleep, or media processes.
cd /tmp/sdcard || exit 1
out=$1
p=$2
case "$out" in v26_run_*) ;; *) exit 1;; esac
case "$p" in ''|*[!0-9]*) exit 1;; esac
[ -d "$out" ] || exit 1
echo 'V27.1 independent clock sync'
[ -f v271_request.txt ] || { echo disabled; exit 0; }
alive() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$p" 2>/dev/null
}
i=0
while [ "$i" -lt 15 ]; do
 alive || { echo native_sleep_or_media_ended; exit 0; }
 # Original V26 worker logs wget_exit=0 only after the HA event handler
 # returned success; wire_bytes>0 means the original AV TCP has sent data.
 if grep -q '^wget_exit=0$' "$out/send_1.txt" 2>/dev/null &&
    grep -q '^wire_bytes=[1-9][0-9]*$' "$out/stream.txt" 2>/dev/null; then
  break
 fi
 i=$((i+1))
 sleep 1
done
[ "$i" -lt 15 ] || { echo event_or_av_not_ready; exit 0; }
alive || { echo native_sleep_or_media_ended; exit 0; }
read up rest < /proc/uptime
echo "ready_uptime=$up"
# V26.3 serves the native WebRTC HTML page here. GET only the HTML page;
# do not POST to WHEP, do not create a media reader, do not repeat events.
ip=$(cat receiver_ip.txt 2>/dev/null)
cr=$(printf '\r')
ip=${ip%"$cr"}
[ "$ip" = 192.168.50.10 ] || { echo unexpected_receiver; exit 1; }
url="http://$ip:28889/doorbell-live/"
echo "clock_url=$url"
busybox wget -S -O /dev/null "$url" > "$out/v271_http_headers.txt" 2>&1 &
w=$!
( sleep 3; kill "$w" 2>/dev/null ) &
timer=$!
wait "$w"
rc=$?
kill "$timer" 2>/dev/null
wait "$timer" 2>/dev/null
echo "wget_exit=$rc"
[ "$rc" -eq 0 ] || { echo clock_http_failed; exit 1; }
alive || { echo native_sleep_or_media_ended; exit 0; }
sh ./v271_time.sh "$out/v271_http_headers.txt" > "$out/v271_time_sync.txt" 2>&1
rc=$?
echo "time_sync_exit=$rc"
sync
exit "$rc"
