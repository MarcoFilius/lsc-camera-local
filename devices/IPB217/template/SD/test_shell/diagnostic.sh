#!/bin/sh
cd /tmp/sdcard || exit 1
[ -f v26_request.txt ] || exit 0
n=1
while [ -d "v26_run_$n" ]; do n=$((n+1)); done
out="v26_run_$n"
mkdir "$out" || exit 1
exec > "$out/media_status.txt" 2>&1
echo "V26 concurrent AV, speaker and local events"
read up rest < /proc/uptime
echo "start_uptime=$up"
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in
 062d8061b69c3348c47b77f854896c81*) ;;
 *) echo unexpected_executable; sync; exit 1;;
esac
# Publication guard: both firmware executable fingerprints must match.
actual=$(md5sum /moobox/bin/app_media)
case "$actual" in
 9e46c4fa5cac68c2de2971dc906e3567*) ;;
 *) echo unexpected_media_executable; sync; exit 1;;
esac
# Events start immediately and are independent of the media lifetime.
sh ./v26_events.sh "$n" &
e=$!
echo "event_pid=$e"
# V34 read-only battery report: independent of network/media readiness.
if [ -f v34_request.txt ] && [ -f v34_battery.sh ]; then
 sh ./v34_battery.sh "$out" "$n" > "$out/v34_battery.txt" 2>&1 &
fi
# V35.2: independent, bounded worker; old SD one-shot hooks retired.
echo "V35.2 startup active"
if [ -f v352_request.txt ] && [ -f v352_pir.sh ] && [ -f v35_pir_arm ]; then
 sh ./v352_pir.sh "$out" "$n" > "$out/v352_pir.txt" 2>&1 &
 echo "v352_worker_started=$!"
else
 echo "v352_worker_disabled_or_missing"
fi
# V37 passive visual-state sampling; never delays media launch.
if [ -f v37_request.txt ] && [ -f v37_visual.sh ] && [ -f v37_visual_arm ]; then
 sh ./v37_visual.sh "$out" "$n" > "$out/v37_visual.txt" 2>&1 &
 echo "v37_worker_started=$!"
fi
# Give native UDP playback a short bounded opportunity to initialize.
i=0
while ! grep -q ':138A ' /proc/net/udp; do
 [ -e /tmp/sleep_flag ] && break
 [ "$i" -ge 2 ] && break
 i=$((i+1))
 sleep 1
done
if [ -e /tmp/sleep_flag ]; then
 echo native_sleep_before_media
elif ! grep -q ':138A ' /proc/net/udp; then
 echo UDP_5002_missing_media_skipped
else
 stream_exe=stream_arm
 receiver_exe=receiver_arm
 mode=baseline
 if [ -f v30_request.txt ] && [ -f v30_hold.sh ] && [ -f v30_hold_arm ] &&
    [ -f v30_pref_arm ] && [ -f stream_v30_arm ] && [ -f receiver_v30_arm ]; then
  mode=v30
  stream_exe=stream_v30_arm
  receiver_exe=receiver_v30_arm
 fi
 echo "media_mode=$mode"
 chmod +x "$stream_exe" "$receiver_exe"
 "./$receiver_exe" > "$out/speaker.txt" 2>&1 &
 r=$!
 "./$stream_exe" > "$out/stream.txt" 2>&1 &
 p=$!
 echo "stream_pid=$p receiver_pid=$r"
 # V27.1 clock worker starts only after the original event and AV launch.
 # It waits for a successful boot event and transmitted AV before any HTTP.
 # It never blocks the original media or event loop.
 if [ -f v271_request.txt ] && [ -f v271_clock.sh ] && [ -f v271_time.sh ]; then
  sh ./v271_clock.sh "$out" "$p" > "$out/v271_clock.txt" 2>&1 &
 fi
 # V37.1 waits for actual boot and AV separately, never holds the stream awake.
 if [ -f v371_request.txt ] && [ -f v371_visual.sh ] && [ -f v371_osd_arm ] && [ -f v37_visual_arm ]; then
  sh ./v371_visual.sh "$out" "$n" "$p" > "$out/v371_visual.txt" 2>&1 &
 fi
 # V28 read-only observation, independent of events/clock/AV.
 if [ -f v28_request.txt ] && [ -f v28_state.sh ]; then
  sh ./v28_state.sh "$out" > "$out/v28_state.txt" 2>&1 &
 fi
 # V30 bounded hold worker, only when enabled.
 if [ "$mode" = v30 ]; then
  sh ./v30_hold.sh "$out" "$p" > "$out/v30_hold.txt" 2>&1 &
 fi
 # Keep V21's coupled media lifetime; do not stop event monitoring
 # when either media process exits or hits its built-in test cap.
 while kill -0 "$p" 2>/dev/null && kill -0 "$r" 2>/dev/null; do
  read up rest < /proc/uptime
  echo "uptime=$up"
  grep MemAvailable /proc/meminfo
  for pid in "$p" "$r"; do echo "pid=$pid"; grep VmRSS "/proc/$pid/status"; done
  if [ -e /tmp/sleep_flag ]; then echo sleep_flag_present; break; fi
  sleep 1
 done
 for pid in "$p" "$r"; do
  if kill -0 "$pid" 2>/dev/null; then echo "stopping=$pid"; kill "$pid" 2>/dev/null; fi
 done
 wait "$p"; echo "stream_exit=$?"
 wait "$r"; echo "receiver_exit=$?"
fi
read up rest < /proc/uptime
echo "media_end_uptime=$up"
dmesg > "$out/dmesg.txt" 2>&1
sync
# No restarts or keep-awake operations. The V24.2 loop sees the native
# sleep flag on its next sample, or ends at its existing sample cap.
wait "$e"
echo "event_exit=$?"
sync
