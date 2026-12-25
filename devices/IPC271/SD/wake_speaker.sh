#!/bin/sh
# Temporary local reverse audio receiver. No flash, native volume, speaker
# control flag, timer, stock process or network configuration changes.
cd /tmp/sdcard || exit 1
export LC_ALL=C
out=$1
pid=$2
stream=$3
receiver=$4
case "$out" in wake_config_logs/slot_[1-8]) ;; *) exit 1;; esac
for n in "$pid" "$stream"; do case "$n" in ''|*[!0-9]*) exit 1;; esac; done
[ -d "$out" ] && [ "$receiver" = 192.168.50.10 ] || exit 1
hash() { h=$(md5sum "$1" 2>/dev/null) || return 1; printf '%s\n' "${h%% *}"; }
now() {
 IFS=' ' read -r up rest < /proc/uptime || return 1
 sec=${up%%.*}
 case "$sec" in ''|*[!0-9]*) return 1;; esac
}
finish() { echo "$1"; sync; exit "${2:-0}"; }
boot=ee42654b4a9c07e96988cb1fc83ae9df
media=9e46c4fa5cac68c2de2971dc906e3567
[ -f speaker_test.txt ] && [ ! -L speaker_test.txt ] || finish SPEAKER_TEST_DISABLED
IFS= read -r arm < speaker_test.txt || exit 1
[ "$arm" = ENABLE_SHORT_SPEAKER_TEST ] || finish SPEAKER_TEST_DISABLED
[ "$(hash /moobox/bin/app_boot)" = "$boot" ] && [ "$(hash /proc/$pid/exe)" = "$boot" ] &&
 [ "$(hash /moobox/bin/app_media)" = "$media" ] || finish SPEAKER_FIRMWARE_REFUSED 1
exe=./provision_probe/ipc271_speaker_arm
mode=./provision_probe/ipc271_mcu_mode_arm
[ "$(hash "$exe")" = 4f3486a6283f60d830d1b281e08fa0ca ] &&
 [ "$(hash "$mode")" = 30527a187e31c52b59797d2aca15e24d ] || finish SPEAKER_HELPER_REFUSED 1
chmod 700 "$exe" "$mode" || exit 1
"$mode" /proc/"$pid"/mem
cause=$?
case "$cause" in 0|147) ;; *) finish SPEAKER_WAKE_CAUSE_REFUSED;; esac
[ -r config_wake_run.txt ] && IFS= read -r run < config_wake_run.txt || exit 1
case "$run" in ''|0*|*[!0-9]*|??????????*) finish SPEAKER_RUN_REFUSED 1;; esac
alive() {
 [ ! -e /tmp/sleep_flag ] && kill -0 "$pid" 2>/dev/null &&
 kill -0 "$stream" 2>/dev/null && now && [ "$sec" -lt 135 ]
}
native_udp() {
 while read -r slot local remote state rest; do
  case "$local" in 0100007F:138A|00000000:138A) return 0;; esac
 done < /proc/net/udp
 return 1
}
receiver_udp() {
 while read -r slot local remote state rest; do
  case "$local" in *:216D) return 0;; esac
 done < /proc/net/udp
 return 1
}
expected_ip() { ifconfig iot0 2>/dev/null | grep -Eq 'inet addr:192[.]168[.]50[.]21([[:space:]]|$)'; }
while alive && [ "$sec" -lt 19 ]; do
 native_udp && break
 sleep 1
done
alive && [ "$sec" -lt 20 ] && expected_ip && native_udp || finish SPEAKER_NATIVE_UDP_5002_NOT_READY
receiver_udp && finish SPEAKER_UDP_PORT_ALREADY_IN_USE 1
child=
wgetpid=
timer=
tmp=/tmp/ipc271_speaker_ready_$$
cleanup() {
 for p in "$wgetpid" "$timer" "$child"; do
  [ -n "$p" ] || continue
  kill "$p" 2>/dev/null || :
  wait "$p" 2>/dev/null || :
 done
 rm -f "$tmp"
 sync
}
trap cleanup 0
trap 'exit 1' 1 2 15
echo "SPEAKER_START_RUN=$run CAUSE=$cause UPTIME=$up"
"$exe" > "$out/speaker_receiver.txt" 2>&1 &
child=$!
i=0
while alive && kill -0 "$child" 2>/dev/null && [ "$i" -lt 3 ]; do
 receiver_udp && break
 usleep 200000
 i=$((i+1))
done
alive && kill -0 "$child" 2>/dev/null && receiver_udp && [ "$sec" -lt 22 ] ||
 finish SPEAKER_BIND_NOT_VERIFIED 1
echo "SPEAKER_UDP_8557_BOUND UPTIME=$up"
# Announce only a real local bind; never request remote wake or playback.
busybox wget -q -O "$tmp" "http://$receiver:8561/ipc271/speaker_ready?run=$run&uptime=$up" &
wgetpid=$!
( sleep 2; kill "$wgetpid" 2>/dev/null ) &
timer=$!
wait "$wgetpid"; rc=$?
wgetpid=
kill "$timer" 2>/dev/null || :
wait "$timer" 2>/dev/null || :
timer=
[ "$rc" -eq 0 ] || finish SPEAKER_READY_HTTP_FAILED
IFS= read -r reply < "$tmp" || :
[ "$reply" = OK ] || finish SPEAKER_READY_HTTP_REFUSED
echo SPEAKER_READY_ACK
sync
while alive && kill -0 "$child" 2>/dev/null; do sleep 1; done
echo SPEAKER_NATIVE_SLEEP_OR_MEDIA_END
# Parent media guard also stops the worker when native sleep is detected.
finish SPEAKER_TEST_COMPLETE
