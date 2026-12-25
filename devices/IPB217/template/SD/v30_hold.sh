#!/bin/sh
# Bounded ring reservation and opt-in viewing lease during a PIR wake.
# No flash or code writes. Local bridge lease only; no cloud state changes.
cd /tmp/sdcard || exit 1
[ -f v30_request.txt ] || exit 0
out=$1
media_pid=$2
case "$media_pid" in ''|*[!0-9]*) exit 1;; esac
run=${out#v26_run_}
case "$run" in ''|*[!0-9]*) exit 1;; esac
case "$out" in v26_run_*) ;; *) exit 1;; esac
[ -d "$out" ] || exit 1
echo "V36.1 PIR recording window + V30 viewing lease, absolute boot cap 120s"
p=
for f in /proc/[0-9]*; do
 [ "$(cat "$f/comm" 2>/dev/null)" = app_boot ] && { p=$f; break; }
done
[ -n "$p" ] || { echo app_boot_missing; exit 1; }
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in
 062d8061b69c3348c47b77f854896c81*) ;;
 *) echo unexpected_executable; exit 1;;
esac
grep -q '^00010000-00208000 r-xp 00000000 .* /moobox/bin/app_boot$' "$p/maps" ||
 { echo text_mapping_unexpected; exit 1; }
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$p/maps" ||
 { echo data_mapping_unexpected; exit 1; }
grep -q '^0021e000-00313000 rw.p ' "$p/maps" ||
 { echo bss_mapping_unexpected; exit 1; }
for h in boot_byte_arm v30_hold_arm v30_pref_arm; do
 [ -f "$h" ] && chmod +x "$h" || { echo "helper_missing=$h"; exit 1; }
done
./boot_byte_arm "$p/mem"
cause=$?
echo "boot_cause=$cause"
[ "$cause" -eq 147 ] || { echo skipped_not_pir_wake; sync; exit 0; }
# Hard bounds: never extend beyond boot uptime 120, even if HA misbehaves.
# Physical ring reserves 90s from the ring (clamped to 120).
# Explicit visible viewer grants a rolling 15s deadline after each fresh
# ALLOW response. Apply only near the existing deadline, not on every poll.
ip=$(cat receiver_ip.txt 2>/dev/null)
cr=$(printf '\r')
ip=${ip%"$cr"}
[ "$ip" = 192.168.50.10 ] || { echo unexpected_receiver; exit 1; }
tmp="/tmp/v30_lease_${run}_$$"
trap 'rm -f "$tmp"' 0
old=25
start=-1
monitor=
attempts=0
poll_at=0
view_deadline=0
ring_deadline=0
last_result=unknown
capture_polled=0
capture_target=0
capture_done=0
last_pref=-1
scans=0
snapshots=0
read_errors=0
near_matches=0
echo prefilter_before_ring_or_view
finish() {
 echo "$1"
 echo "scans=$scans snapshots=$snapshots read_errors=$read_errors near_matches=$near_matches attempts=$attempts old_limit=$old start=$start ring_deadline=$ring_deadline"
 sync
 exit "${2:-0}"
}
clock() {
 read up rest < /proc/uptime || finish uptime_unavailable 1
 now=${up%%.*}
 case "$now" in ''|*[!0-9]*) finish invalid_uptime 1;; esac
}
pref() {
 read nr a b c d e f stack pc rest 2>/dev/null < "$1/syscall" || return 202
 case "$nr" in 0|162) ;; *) return 201;; esac
 case "$pc" in
  0x19328c|0x193290|0x1932d8|0x1932dc|0x0019328c|0x00193290|0x001932d8|0x001932dc) ;;
  *) return 201;;
 esac
 snapshots=$((snapshots+1))
 ./v30_pref_arm "$p/mem" "$stack" "$old"
 return $?
}
# Read only local event records. Multiple rings may renew the explicit ring
# reservation, never the absolute boot cap. No HA connectivity required.
read_rings() {
 [ -f "$out/events.txt" ] || return 0
 before=$ring_deadline
 while read a b c d e extra; do
  [ "$a" = "run=$run" ] && [ "$c" = type=ring_edge ] && [ "$e" = cause=147 ] || continue
  case "$d" in uptime=*) rt=${d#uptime=};; *) continue;; esac
  rt=${rt%%.*}
  case "$rt" in ''|*[!0-9]*) continue;; esac
  [ "$rt" -le "$now" ] && [ "$rt" -lt 120 ] || continue
  cand=$((rt+91))
  [ "$cand" -le 120 ] || cand=120
  [ "$cand" -le "$ring_deadline" ] || ring_deadline=$cand
 done < "$out/events.txt"
 if [ "$ring_deadline" -ne "$before" ]; then
  echo "ring_reservation_until=$ring_deadline uptime=$up"
 fi
}
lease_poll() {
 # Only request a lease for the current boot after events and actual AV.
 if ! kill -0 "$media_pid" 2>/dev/null ||
    ! grep -q '^wget_exit=0$' "$out/send_1.txt" 2>/dev/null ||
    ! grep -q '^wire_bytes=[1-9][0-9]*$' "$out/stream.txt" 2>/dev/null; then
  view_deadline=0
  return
 fi
 requested=$now
 rm -f "$tmp"
 url="http://$ip:8560/lease?run=$run&uptime=$up"
 busybox wget -O "$tmp" "$url" >/dev/null 2>&1 &
 w=$!
 ( sleep 1; kill "$w" 2>/dev/null ) &
 timer=$!
 wait "$w"
 rc=$?
 kill "$timer" 2>/dev/null
 wait "$timer" 2>/dev/null
 result=deny
 if [ "$rc" -eq 0 ] && [ -f "$tmp" ]; then
  read answer < "$tmp"
  [ "$answer" != ALLOW ] || result=allow
 fi
 rm -f "$tmp"
 clock
 if [ "$result" = allow ] && [ "$now" -le $((requested+2)) ]; then
  view_deadline=$((requested+15))
  [ "$view_deadline" -le 120 ] || view_deadline=120
 else
  result=deny
  view_deadline=0
 fi
 if [ "$result" != "$last_result" ]; then
  echo "viewer_lease=$result uptime=$up"
  last_result=$result
 fi
}
# Once per physical PIR wake, fetch a bounded minimum window. No poll on
# ring/power boots, no repeated requests, and no touch of native config.
capture_poll() {
 [ -f v361_capture_request.txt ] && [ "$capture_polled" -eq 0 ] || return
 [ "$now" -lt 24 ] && [ "$now" -lt $((deadline-2)) ] || return
 kill -0 "$media_pid" 2>/dev/null &&
 grep -q '^wget_exit=0$' "$out/send_1.txt" 2>/dev/null &&
 grep -q '^wire_bytes=[1-9][0-9]*$' "$out/stream.txt" 2>/dev/null || return
 capture_polled=1
 rm -f "$tmp"
 url="http://$ip:8560/capture?run=$run&uptime=$up"
 busybox wget -O "$tmp" "$url" >/dev/null 2>&1 &
 w=$!
 ( sleep 1; kill "$w" 2>/dev/null ) &
 timer=$!
 wait "$w"; rc=$?
 kill "$timer" 2>/dev/null
 wait "$timer" 2>/dev/null
 answer=
 if [ "$rc" -eq 0 ] && [ -f "$tmp" ]; then answer=$(cat "$tmp"); fi
 rm -f "$tmp"
 case "$answer" in
  25|30|45|60|90) capture_target=$answer; echo "capture_grant=$capture_target";;
  *) echo capture_not_granted;;
 esac
 clock
}
capture_report() {
 [ "$capture_target" -gt 0 ] && [ "$capture_done" -eq 0 ] || return
 capture_done=1
 # Report in parallel with the ring/view loop, bounded to one second.
 (
  read report_up rest < /proc/uptime
  url="http://$ip:8560/capture_result?run=$run&uptime=$report_up&limit=$1&result=$2"
  busybox wget -O /dev/null "$url" >/dev/null 2>&1 &
  w=$!
  ( sleep 1; kill "$w" 2>/dev/null ) &
  timer=$!
  wait "$w"; rc=$?
  kill "$timer" 2>/dev/null
  wait "$timer" 2>/dev/null
  echo "capture_report result=$2 limit=$1 wget_exit=$rc"
 ) &
}
while :; do
 [ -f v30_request.txt ] || finish disabled
 [ -e /tmp/sleep_flag ] && finish native_sleep
 [ "$(cat "$p/comm" 2>/dev/null)" = app_boot ] || finish app_boot_gone
 clock
 [ "$now" -lt 120 ] || finish hard_cap_reached
 if [ -z "$monitor" ]; then
  [ "$now" -lt 24 ] || finish monitor_not_found_before_deadline
  scans=$((scans+1))
  for task in "$p"/task/[0-9]*; do
   clock
   [ "$now" -lt 24 ] || finish monitor_not_found_before_deadline
   [ -f v30_request.txt ] || finish disabled
   pref "$task"; rc=$?
   if [ "$rc" -le 15 ]; then
    monitor=$task
    start=$rc
    echo "monitor_prefilter_match=${task##*/} start=$start uptime=$up"
    sync
    break
   fi
   case "$rc" in
    255) read_errors=$((read_errors+1));;
    200|201|202) ;;
    *) near_matches=$((near_matches+1)); echo "near_match tid=${task##*/} code=$rc uptime=$up";;
   esac
  done
  [ -n "$monitor" ] || { usleep 500000; continue; }
 fi
 deadline=$((start+old))
 [ "$now" -lt $((deadline-1)) ] || finish native_deadline_approaching
 [ "$deadline" -lt 120 ] || finish hard_cap_committed
 read_rings
 # Service explicit local ring before a potentially slow lease request.
 desired=$ring_deadline
 reason=ring
 if [ "$desired" -le "$deadline" ] && [ "$now" -ge "$poll_at" ]; then
  poll_at=$((now+3))
  lease_poll
  read_rings
  desired=$ring_deadline
 fi
 # Ring remains first priority. A normal motion session obtains one
 # capture grant after the boot event and AV arrived.
 if [ "$desired" -le "$deadline" ]; then
  capture_poll
  read_rings
  desired=$ring_deadline
 fi
 if [ "$capture_target" -gt 0 ] && [ "$capture_done" -eq 0 ]; then
  if [ "$old" -ge "$capture_target" ]; then
   if [ "$old" -eq 25 ]; then capture_report "$old" default
   else capture_report "$old" covered; fi
  else
   capture_deadline=$((start+capture_target))
   if [ "$capture_deadline" -gt "$desired" ]; then
    desired=$capture_deadline
    reason=capture
   fi
  fi
 fi
 # Viewing renewals are issued only within eight seconds of deadline.
 # Once committed they naturally expire if the viewer/HA disappears.
 if [ "$view_deadline" -gt "$desired" ] &&
    [ "$view_deadline" -gt "$now" ] && [ "$deadline" -le $((now+8)) ]; then
  desired=$view_deadline
  reason=viewer
 fi
 if [ "$desired" -gt "$deadline" ]; then
  [ "$desired" -le 120 ] || desired=120
  new=$((desired-start))
  if [ "$new" -gt "$old" ]; then
   clock
   [ "$now" -lt $((deadline-1)) ] || finish native_deadline_approaching
   [ -f v30_request.txt ] || finish disabled
   [ ! -e /tmp/sleep_flag ] || finish native_sleep
   [ "$attempts" -lt 16 ] || finish attempt_limit
   pref "$monitor"; rc=$?
   if [ "$rc" -eq "$start" ]; then
    # Recheck lease freshness before attaching; never renew from a stale grant.
    [ "$reason" != viewer ] || [ "$view_deadline" -gt "$now" ] || { view_deadline=0; continue; }
    if [ "$reason" = capture ] && [ ! -f v361_capture_request.txt ]; then
     capture_target=0
     continue
    fi
    attempts=$((attempts+1))
    echo "attempt=$attempts reason=$reason uptime=$up old_limit=$old new_limit=$new deadline=$desired"
    ./v30_hold_arm "${monitor##*/}" "$old" "$new" "$start"
    rc=$?
    echo "helper_exit=$rc"
    if [ "$rc" -ne 0 ]; then
     capture_report "$old" failed
     finish aborted_no_retry 1
    fi
    old=$new
    if [ "$capture_target" -gt 0 ] && [ "$old" -ge "$capture_target" ]; then
     if [ "$reason" = capture ]; then capture_report "$old" applied
     else capture_report "$old" covered; fi
    fi
    echo "native_deadline_committed=$desired reason=$reason"
    sync
   elif [ "$rc" -ne "$last_pref" ]; then
    echo "prefilter_not_ready=$rc uptime=$up"
    last_pref=$rc
   fi
  fi
 fi
 usleep 200000
done
