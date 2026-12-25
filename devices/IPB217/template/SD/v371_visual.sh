#!/bin/sh
# V37.1: all preferences read-only; one explicit timestamp request via native media IPC.
# No flash writes, no direct hardware or process-memory writes, no sleep extension.
cd /tmp/sdcard || exit 1
[ -f v371_request.txt ] || exit 0
out=$1
run=$2
stream=$3
case "$run:$stream" in *[!0-9:]*|:*|*:) exit 1;; esac
[ "$out" = "v26_run_$run" ] && [ -d "$out" ] || exit 1
echo "V37.1 native visual reporting and timestamp control"
clock() { read up rest < /proc/uptime; now=${up%%.*}; }
awake() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$stream" 2>/dev/null &&
 [ "$now" -lt "$1" ]
}
# Wait for boot report and actual AV, but never beyond the request cutoff.
clock
while awake 19; do
 if grep -q '^wget_exit=0$' "$out/send_1.txt" 2>/dev/null &&
    grep -q '^wire_bytes=[1-9][0-9]*$' "$out/stream.txt" 2>/dev/null; then break; fi
 sleep 1
 clock
done
awake 19 || { echo not_ready; sync; exit 0; }
b=
m=
for f in /proc/[0-9]*; do
 case "$(cat "$f/comm" 2>/dev/null)" in
 app_boot) b=$f;;
 app_media) m=$f;;
 esac
done
[ -n "$b" ] || { echo app_boot_missing; sync; exit 1; }
actual=$(md5sum "$b/exe")
case "$actual" in 062d8061b69c3348c47b77f854896c81*) ;; *) echo wrong_app_boot; sync; exit 1;; esac
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$b/maps" &&
grep -q '^0021e000-00313000 rw.p ' "$b/maps" || { echo app_boot_maps_unexpected; sync; exit 1; }
chmod +x v37_visual_arm v371_osd_arm || { echo chmod_failed; sync; exit 1; }
sample=$(./v37_visual_arm "$b/mem") || { echo visual_read_failed; sync; exit 1; }
set -- $sample
[ "$#" -eq 7 ] || { echo invalid_sample; sync; exit 1; }
for v in "$@"; do case "$v" in ''|*[!0-9]*) echo invalid_sample; sync; exit 1;; esac; done
for v in "$1" "$2" "$3" "$4"; do [ "$v" -le 255 ] || { echo invalid_sample; sync; exit 1; }; done
native="$1,$2,$3,$4,$5,$6,$7"
pref=$3
# Verify the real media executable and its writable BSS containing the readback flag.
media_ok() {
 [ -n "$m" ] && [ "$(cat "$m/comm" 2>/dev/null)" = app_media ] || { echo app_media_missing; return 1; }
 actual=$(md5sum "$m/exe")
 case "$actual" in 9e46c4fa5cac68c2de2971dc906e3567*) ;; *) echo app_media_hash_unexpected; return 1;; esac
 grep -q '^0013e000-0014a000 rw.p .* /moobox/bin/app_media$' "$m/maps" &&
 grep -q '^0014a000-001fc000 rw.p ' "$m/maps" || { echo app_media_maps_unexpected; return 1; }
}
# Require exactly one local UDP listener on this port, owned by app_media.
socket_ok() {
 inode=
 count=0
 while read slot local remote st queues timer retry uid timeout node rest; do
  case "$local" in *:138A)
   count=$((count+1))
   case "$local" in 00000000:138A|0100007F:138A) inode=$node;; esac;;
  esac
 done < /proc/net/udp
 [ "$count" -eq 1 ] || { echo "media_udp_listener_count=$count"; return 1; }
 case "$inode" in ''|*[!0-9]*) return 1;; esac
 ls -l "$m/fd" 2>/dev/null | grep -q "socket:\[$inode\]" || { echo media_udp_owner_unexpected; return 1; }
}
read_osd() {
 observed=2
 if media_ok && socket_ok; then
  ./v371_osd_arm R "$m/mem"; rc=$?
  case "$rc" in 0|1) observed=$rc;; esac
 fi
}
read_osd
echo "before=$native observed_osd=$observed"
[ "$observed" -ne 2 ] || echo "app_media_or_socket_or_flag_unavailable"
ip=$(cat receiver_ip.txt 2>/dev/null)
cr=$(printf '\r');ip=${ip%"$cr"}
case "$ip" in 192.168.50.*) ;; *) echo invalid_receiver; sync; exit 1;; esac
host=${ip#192.168.50.}
case "$host" in ''|*[!0-9]*) echo invalid_receiver; sync; exit 1;; esac
[ "$host" -ge 1 ] && [ "$host" -le 254 ] || { echo invalid_receiver; sync; exit 1; }
fetch() {
 busybox wget -O "$out/$2" "http://$ip:8560/$1" &
 w=$!
 ( sleep 2; kill "$w" 2>/dev/null ) &
 timer=$!
 wait "$w"; rc=$?
 kill "$timer" 2>/dev/null
 wait "$timer" 2>/dev/null
 return "$rc"
}
clock
awake 19 || { echo deadline_before_report; sync; exit 0; }
if ! fetch "visual?run=$run&uptime=$up&values=$native,$observed" v371_reply.txt; then echo report_failed; sync; exit 0; fi
reply=$(cat "$out/v371_reply.txt")
echo "reply=$reply"
case "$reply" in 0|1) ;; *) echo no_action; sync; exit 0;; esac
[ "$observed" -ne 2 ] || { echo no_valid_media_readback; sync; exit 0; }
# Re-read immediately before request; no writes on unknown or newly sleeping state.
case "$pref" in 0|1) ;; *) echo native_preference_unexpected; sync; exit 0;; esac
clock
awake 21 || { echo deadline_before_command; sync; exit 0; }
read_osd
if [ "$observed" = 2 ]; then
 echo no_valid_media_readback
elif [ "$observed" = "$reply" ]; then
 echo already_matches
else
 clock
 if awake 21; then
  ./v371_osd_arm S "$reply"
  echo "native_packet_exit=$?"
  sleep 1
  clock
  if awake 26; then read_osd; else observed=2; fi
 else
  observed=2
 fi
fi
echo "after_osd=$observed"
outcome=failed
[ "$observed" = "$reply" ] && outcome=verified
echo "result=$outcome"
clock
if awake 26; then fetch "visual_result?run=$run&uptime=$up&actual=$observed&outcome=$outcome" v371_result.txt; echo "result_http_exit=$?"; fi
sync
