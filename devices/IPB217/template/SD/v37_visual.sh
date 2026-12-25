#!/bin/sh
# Sample seven known native fields; never write process memory or issue hardware commands.
cd /tmp/sdcard || exit 1
[ -f v37_request.txt ] || exit 0
out=$1
run=$2
case "$run" in ''|*[!0-9]*) exit 1;; esac
[ "$out" = "v26_run_$run" ] && [ -d "$out" ] || exit 1
echo "V37 visual settings (read-only)"
p=
for f in /proc/[0-9]*; do
 [ "$(cat "$f/comm" 2>/dev/null)" = app_boot ] && { p=$f; break; }
done
[ -n "$p" ] || { echo app_boot_missing; sync; exit 1; }
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in
 062d8061b69c3348c47b77f854896c81*) ;;
 *) echo unexpected_executable; sync; exit 1;;
esac
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$p/maps" || { echo file_mapping_unexpected; sync; exit 1; }
grep -q '^0021e000-00313000 rw.p ' "$p/maps" || { echo bss_mapping_unexpected; sync; exit 1; }
chmod +x v37_visual_arm || { echo chmod_failed; sync; exit 1; }
i=0
while [ "$i" -lt 2 ]; do
 [ -e /tmp/sleep_flag ] && { echo native_sleep_flag; break; }
 [ "$(cat "$p/comm" 2>/dev/null)" = app_boot ] || { echo app_boot_gone; break; }
 read up rest < /proc/uptime
 sample=$(./v37_visual_arm "$p/mem")
 rc=$?
 [ "$rc" -eq 0 ] || { echo "sample_failed uptime=$up rc=$rc"; break; }
 set -- $sample
 [ "$#" -eq 7 ] || { echo malformed_sample; break; }
 valid=1
 for v in "$@"; do
  case "$v" in ''|*[!0-9]*) valid=0; break;; esac
 done
 [ "$valid" -eq 1 ] || { echo malformed_sample; break; }
 for v in "$1" "$2" "$3" "$4"; do
  [ "$v" -le 255 ] || { valid=0; break; }
 done
 [ "$valid" -eq 1 ] || { echo malformed_sample; break; }
 echo "uptime=$up native_values=$sample"
 case "$1" in 0) led=off;; 1) led=on;; *) led=unknown;; esac
 case "$2" in 1) night=auto;; 3) night=off;; 4) night=on;; *) night=other;; esac
 case "$3" in 0) watermark=off;; 1) watermark=on;; *) watermark=unknown;; esac
 case "$4" in 0) flicker=off;; 1) flicker=50Hz;; 2) flicker=60Hz;; *) flicker=unknown;; esac
 case "$5" in 1) active=auto;; 3) active=off;; 4) active=on;; *) active=other;; esac
 case "$6" in 0) ir=day;; 1) ir=infrared_night;; 2) ir=white_light_night;; 3) ir=clear_or_transition;; *) ir=unknown;; esac
 echo "status_led_raw=$1 status_led=$led"
 echo "night_mode_raw=$2 night_mode=$night active_mode_raw=$5 active_mode=$active"
 echo "watermark_raw=$3 watermark=$watermark anti_flicker_raw=$4 anti_flicker=$flicker"
 echo "ir_state_raw=$6 ir_state=$ir cached_adc_raw=$7"
 i=$((i+1))
 sync
 [ "$i" -lt 2 ] && sleep 3
done
echo "samples=$i"
sync
