#!/bin/sh
cd /tmp/sdcard || exit 1
[ -f v26_request.txt ] || exit 0
n=$1
out="v26_run_$n"
[ -d "$out" ] || exit 1
exec > "$out/event_status.txt" 2>&1
echo "V26 LAN event bridge"
p=''
for f in /proc/[0-9]*; do
 [ "$(cat "$f/comm" 2>/dev/null)" = app_boot ] && { p="$f"; break; }
done
[ -n "$p" ] || { echo app_boot_missing; sync; exit 1; }
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in
 062d8061b69c3348c47b77f854896c81*) ;;
 *) echo unexpected_executable; sync; exit 1;;
esac
cat "$p/maps" > "$out/maps.txt"
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$out/maps.txt" || { echo unexpected_mapping; sync; exit 1; }
ip=$(cat receiver_ip.txt 2>/dev/null)
cr=$(printf '\r')
ip=${ip%"$cr"}
# Restrict this test to the known private subnet.
case "$ip" in 192.168.50.*) ;; *) echo invalid_receiver; sync; exit 1;; esac
case "$ip" in *[!0-9.]*) echo invalid_receiver; sync; exit 1;; esac
hostpart=${ip#192.168.50.}
case "$hostpart" in ''|*[!0-9]*) echo invalid_receiver; sync; exit 1;; esac
[ "$hostpart" -ge 1 ] && [ "$hostpart" -le 254 ] || { echo invalid_receiver; sync; exit 1; }
echo "receiver=$ip:8560"
chmod +x ring_byte_arm boot_byte_arm read_boot_arm
./read_boot_arm "$p/mem" > "$out/boot.bin" || { echo boot_read_failed; sync; exit 1; }
./boot_byte_arm "$p/mem"
cause=$?
[ "$cause" -ne 255 ] || { echo boot_byte_failed; sync; exit 1; }
echo "boot_cause=$cause"
seq=0
emit() {
 kind=$1
 seq=$((seq+1))
 read uptime rest < /proc/uptime
 echo "run=$n seq=$seq type=$kind uptime=$uptime cause=$cause" >> "$out/events.txt"
 sync
 # HTTP sends are independent of the sampling loop. Kill only the wget child
 # if it hangs, not app_boot; no retry storm or continuous traffic.
 (
  url="http://$ip:8560/event?run=$n&seq=$seq&type=$kind&uptime=$uptime&cause=$cause"
  # Network may not yet be configured at initial boot. Retry boot only.
  attempt=0
  limit=1
  [ "$kind" = boot ] && limit=12
  deadline=$((${uptime%%.*}+15))
  while [ "$attempt" -lt "$limit" ]; do
   [ -e /tmp/sleep_flag ] && { echo native_sleep; break; }
   attempt=$((attempt+1))
   read now rest < /proc/uptime
   echo "attempt=$attempt uptime=$now" >> "$out/send_$seq.txt"
   busybox wget -O /dev/null "$url" >> "$out/send_$seq.txt" 2>&1 &
   w=$!
   ( sleep 3; kill "$w" 2>/dev/null ) &
   timer=$!
   wait "$w"
   rc=$?
   kill "$timer" 2>/dev/null
   wait "$timer" 2>/dev/null
   echo "wget_exit=$rc" >> "$out/send_$seq.txt"
   [ "$rc" -eq 0 ] && break
   [ "$attempt" -ge "$limit" ] && break
   read now rest < /proc/uptime
   [ "${now%%.*}" -ge "$deadline" ] && break
   sleep 1
  done
  sync
 ) &
}
emit boot
prev=-1
i=0
while [ "$i" -lt 1800 ]; do
 [ -e /tmp/sleep_flag ] && { echo sleep_flag_present; break; }
 [ -d "$p" ] || { echo app_boot_gone; break; }
 ./ring_byte_arm "$p/mem"
 ring=$?
 case "$ring" in 0|1) ;; *) echo "ring_read_failed_or_invalid=$ring"; break;; esac
 if [ "$ring" -eq 1 ]; then
  case "$prev" in -1) emit ring_initial;; 0) emit ring_edge;; esac
 fi
 if [ "$ring" != "$prev" ]; then
  read sample_time rest < /proc/uptime
  echo "sample=$i uptime=$sample_time ring=$ring"
  sync
 fi
 prev=$ring
 i=$((i+1))
 usleep 100000
done
echo "samples=$i"
sync
