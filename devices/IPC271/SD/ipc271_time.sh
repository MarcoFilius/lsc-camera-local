#!/bin/sh
# IPC271 — correct the Linux RTC-independent wall clock from the successful
# local receiver HTTP Date header. Adapted from IPB217 V27.2. No flash, hardware RTC or vendor config writes.
# Invoked only by the independent worker after AV transmission has started.
set -f
export LC_ALL=C
echo "IPC271 HTTP Date time sync"
[ -e /tmp/sleep_flag ] && { echo native_sleep; exit 1; }
[ -r "$1" ] || { echo missing_headers; exit 1; }
# Expect an RFC 9110 IMF-fixdate header: Date: Fri, 11 Dec 2026 18:00:01 GMT.
# BusyBox wget -S prefixes response headers with spaces.
# The factory BusyBox does not include awk. Parse the captured header
# entirely with POSIX shell builtins; no pattern expansion or evaluation.
headers_file=$1
header=''
cr=$(printf '\r')
while IFS= read -r line || [ -n "$line" ]; do
 line=${line%"$cr"}
 set -- $line
 if [ "$#" -eq 7 ]; then
  case "$1" in
   [Dd][Aa][Tt][Ee]:)
    [ "$7" = GMT ] && header="$3 $4 $5 $6";;
  esac
 fi
done < "$headers_file"
set -- $header
[ "$#" -eq 4 ] || { echo "missing_valid_http_date"; exit 2; }
day=$1
month=$2
year=$3
hms=$4
case "$day" in 0[1-9]|[12][0-9]|3[01]) ;; *) echo invalid_day; exit 2;; esac
case "$year" in 202[5-9]|203[0-7]) ;; *) echo invalid_year; exit 2;; esac
case "$month" in
 Jan) month=01;; Feb) month=02;; Mar) month=03;; Apr) month=04;;
 May) month=05;; Jun) month=06;; Jul) month=07;; Aug) month=08;;
 Sep) month=09;; Oct) month=10;; Nov) month=11;; Dec) month=12;;
 *) echo invalid_month; exit 2;;
esac
case "$hms" in [01][0-9]:[0-5][0-9]:[0-5][0-9]|2[0-3]:[0-5][0-9]:[0-5][0-9]) ;; *) echo invalid_time; exit 2;; esac
# BusyBox 1.30.1 in the original firmware supports -u, -d and -s.
target="$year-$month-$day $hms"
epoch=$(busybox date -u -d "$target" +%s) || { echo invalid_date; exit 2; }
case "$epoch" in ''|*[!0-9]*) echo invalid_epoch; exit 2;; esac
[ "$epoch" -ge 1735689600 ] && [ "$epoch" -le 2145916799 ] || { echo epoch_outside_range; exit 2; }
# Ensure the calendar date round-trips, rejecting e.g. Feb 30.
roundtrip=$(busybox date -u -d "$target" '+%Y-%m-%d %H:%M:%S') || { echo date_roundtrip_failed; exit 2; }
[ "$roundtrip" = "$target" ] || { echo noncanonical_date; exit 2; }
echo "server_utc=$target"
echo "server_epoch=$epoch"
echo "before_utc=$(busybox date -u '+%Y-%m-%d %H:%M:%S %Z')"
echo "before_local=$(busybox date '+%Y-%m-%d %H:%M:%S %Z')"
if [ -r /etc/TZ ]; then echo "before_TZ=$(cat /etc/TZ)"; else echo before_TZ=absent; fi
# Apply timezone only if the root and any /etc mounts are demonstrably RAM
# and neither /etc nor TZ is a symlink. Never edit /etc/config or MTD.
zone=$(cat ipc271_timezone.txt 2>/dev/null)
cr=$(printf '\r')
zone=${zone%"$cr"}
# Read mount table with shell builtins as well. A non-RAM bind or mount
# at /etc or /etc/TZ must prevent the timezone write.
ram_timezone_safe() {
 [ ! -L /etc ] && [ ! -L /etc/TZ ] && [ -r /proc/mounts ] || return 1
 root_seen=0
 root_ram=0
 bad=0
 while read -r device mountpoint fstype options rest; do
  case "$mountpoint" in
   /)
    root_seen=1
    case "$fstype" in tmpfs|ramfs|rootfs) root_ram=1;; *) root_ram=0;; esac
    ;;
   /etc|/etc/TZ)
    case "$fstype" in tmpfs|ramfs|rootfs) ;; *) bad=1;; esac
    ;;
  esac
 done < /proc/mounts
 [ "$root_seen" -eq 1 ] && [ "$root_ram" -eq 1 ] && [ "$bad" -eq 0 ]
}
case "$zone" in
 'CET-1CEST,M3.5.0/2,M10.5.0/3'|'UTC0')
  if ram_timezone_safe; then
   if [ ! -e /tmp/sleep_flag ]; then
    if printf '%s\n' "$zone" > /etc/TZ; then echo "ram_timezone=$zone"; else echo timezone_write_failed; fi
   fi
  else
   echo timezone_skipped_non_ram_or_symlink
  fi
  ;;
 *) echo timezone_skipped_invalid_setting;;
esac
[ -e /tmp/sleep_flag ] && { echo native_sleep; exit 1; }
now=$(busybox date -u +%s)
case "$now" in ''|*[!0-9]*) echo invalid_current_clock; exit 3;; esac
delta=$((epoch-now))
echo "clock_delta_seconds=$delta"
if [ "$delta" -gt 2 ] || [ "$delta" -lt -2 ]; then
 if ! busybox date -u -s "$target"; then echo date_set_failed; exit 3; fi
 echo clock_set_ok
else
 echo clock_already_close
fi
echo "after_utc=$(busybox date -u '+%Y-%m-%d %H:%M:%S %Z')"
echo "after_local=$(busybox date '+%Y-%m-%d %H:%M:%S %Z')"
if [ -r /etc/TZ ]; then echo "after_TZ=$(cat /etc/TZ)"; fi
echo "uptime=$(cat /proc/uptime)"
sync
exit 0
