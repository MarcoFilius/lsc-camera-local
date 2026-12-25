#!/bin/sh
# Fetch desired once per natural wake; guarded single-byte change only if needed.
cd /tmp/sdcard || exit 1
[ -f v352_request.txt ] || exit 0
out=$1
run=$2
case "$run" in ''|*[!0-9]*) exit 1;; esac
[ "$out" = "v26_run_$run" ] && [ -d "$out" ] || exit 1
echo "V35.2 PIR wake-time control"
p=
for f in /proc/[0-9]*; do
 [ "$(cat "$f/comm" 2>/dev/null)" = app_boot ] && { p=$f; break; }
done
[ -n "$p" ] || { echo app_boot_missing; exit 1; }
actual=$(md5sum /moobox/bin/app_boot)
case "$actual" in 062d8061b69c3348c47b77f854896c81*) ;; *) echo wrong_firmware; exit 1;; esac
grep -q '^00218000-0021e000 rw.p .* /moobox/bin/app_boot$' "$p/maps" || { echo wrong_file_map; exit 1; }
grep -q '^0021e000-00313000 rw.p ' "$p/maps" || { echo wrong_bss_map; exit 1; }
chmod +x v35_pir_arm || exit 1
ip=$(cat receiver_ip.txt 2>/dev/null)
cr=$(printf '\r')
ip=${ip%"$cr"}
case "$ip" in 192.168.50.*) ;; *) echo bad_receiver; exit 1;; esac
host=${ip#192.168.50.}
case "$host" in ''|*[!0-9]*) exit 1;; esac
[ "$host" -ge 1 ] && [ "$host" -le 254 ] || exit 1
# Strictly format exactly eight unsigned byte values.
pack() {
 set -- $1
 [ "$#" -eq 8 ] || return 1
 for v in "$@"; do case "$v" in ''|*[!0-9]*) return 1;; esac; [ "$v" -le 255 ] || return 1; done
 printf '%s,%s,%s,%s,%s,%s,%s,%s\n' "$@"
}
fetch() {
 [ -e /tmp/sleep_flag ] && return 1
 read up rest < /proc/uptime
 url="http://$ip:8560/$1?run=$run&uptime=$up&bytes=$2"
 busybox wget -O "$out/$3" "$url" &
 w=$!
 ( sleep 3; kill "$w" 2>/dev/null ) &
 timer=$!
 wait "$w"; rc=$?
 kill "$timer" 2>/dev/null
 wait "$timer" 2>/dev/null
 return "$rc"
}
[ -e /tmp/sleep_flag ] && exit 0
before=$(./v35_pir_arm "$p/mem") || { echo read_failed; exit 1; }
echo "before=$before"
csv=$(pack "$before") || { echo bad_snapshot; exit 1; }
if ! fetch pir "$csv" v352_reply.txt; then echo request_failed_no_write; sync; exit 0; fi
reply=$(cat "$out/v352_reply.txt")
echo "reply=$reply"
case "$reply" in
 KEEP) echo no_change; sync; exit 0;;
 0|1|2) ;;
 *) echo invalid_response_no_write; sync; exit 0;;
esac
case "$before" in
 '1 15 0 3 0 0 1 0') old=0;;
 '1 15 0 3 0 1 1 0') old=1;;
 '1 15 0 3 0 2 1 0') old=2;;
 *) echo unexpected_baseline_no_write; sync; exit 0;;
esac
[ "$old" != "$reply" ] || { echo no_change; sync; exit 0; }
[ ! -e /tmp/sleep_flag ] && [ "$(cat "$p/comm" 2>/dev/null)" = app_boot ] || { echo sleep_or_exit; sync; exit 0; }
read up rest < /proc/uptime
[ "${up%%.*}" -lt 15 ] || { echo too_late_no_write; sync; exit 0; }
helper="v352_${old}_${reply}_arm"
[ -f "$helper" ] && chmod +x "$helper" || { echo missing_helper; sync; exit 1; }
# Recheck full eight-byte baseline inside this narrowly scoped ARM helper.
"./$helper" "$p/mem"
rc=$?
echo "setter_exit=$rc"
after=$(./v35_pir_arm "$p/mem") || { echo result_read_failed; sync; exit 1; }
echo "after=$after"
csv=$(pack "$after") || { echo invalid_result; sync; exit 1; }
# Results only report observed bytes; cannot request another mutation.
fetch pir_result "$csv" v352_result_reply.txt || echo result_delivery_failed
sync
