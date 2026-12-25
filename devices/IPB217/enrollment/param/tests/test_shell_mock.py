"""Exercise shell sequencing against synthetic regular files and fake process state.
No device access; native save is a local fixture copy, not a real flash write.
"""
from pathlib import Path
import tempfile,subprocess,os,struct,zlib,shutil
ROOT=Path(__file__).resolve().parents[1]
HASHES={'ipb217_ram_state_arm':'b976ad18e628b71cbde66dc4cc316c47','ipb217_param_state_arm':'78b153de4cfe9a035eb03fba4cadb77f','ipb217_param_expected_arm':'11b1b472dc85b495ab0d268d0c8602f5','ipb217_param_cli_patch_arm':'0aadd80ce4e752501eca7e57c568c6d3'}
def exe(p,s):p.write_text(s);p.chmod(0o755)
def run(mode):
 with tempfile.TemporaryDirectory(dir=ROOT) as td:
  t=Path(td);sd=t/'sd';proc=t/'proc';native=t/'moobox/bin';device=t/'mtd7';work=t/'work';bin=t/'bin';probe=sd/'provision_probe';ps=proc/'441';task=ps/'task/441';fd=ps/'fd'
  for p in (sd,proc,native,bin,probe,task,fd):p.mkdir(parents=True,exist_ok=True)
  b=bytearray(0x20000)
  for off in (0,0x5000):
   struct.pack_into('<5I',b,off,0xaaaaaaaa,0xbbbbbbbb,0xcccccccc,0xdddddddd,0x4000);struct.pack_into('<I',b,off+20,zlib.crc32(b[off+24:off+0x4000]))
  device.write_bytes(b);(sd/'wifi.txt').write_text('Synthetic AP\nSyntheticPass1\n');(sd/'param-test.enabled').write_text('test')
  (ps/'comm').write_text('app_boot\n');(ps/'exe').write_text('fake');(task/'status').write_text('State: S\n');(proc/'mtd').write_text('mtd7: 00020000 00001000 "PARAM"\n');(proc/'mounts').write_text('tmpfs /tmp tmpfs rw 0 0\n');(proc/'uptime').write_text('8.0 0.0\n');(proc/'meminfo').write_text('MemAvailable: 8192 kB\n')
  (ps/'maps').write_text(f'00010000-00208000 r-xp 00000000 00:00 0 {native}/app_boot\n00218000-00313000 rw-p 00000000 00:00 0\n')
  exe(native/'app_boot',f'''#!/bin/sh
printf called > {t}/native_called
[ "$MOCK_MODE" != save_fail ] || exit 1
cp {work}/expected.bin {device}
''');(native/'app_media').write_text('fake')
  md5=shutil.which('md5sum');assert md5
  lines=''.join(f'*/{name}) echo "{h}  $1";;\n' for name,h in HASHES.items())
  exe(bin/'md5sum',f'''#!/bin/sh
case "$1" in
 {native}/app_boot|{ps}/exe) echo "062d8061b69c3348c47b77f854896c81  $1";;
 {native}/app_media) echo "9e46c4fa5cac68c2de2971dc906e3567  $1";;
 {work}/param) if grep -q '^# patched$' "$1"; then echo "79c18961f95202dd5f70b8716347df73  $1"; else echo "062d8061b69c3348c47b77f854896c81  $1"; fi;;
 {lines}*) exec {md5} "$@";;
esac
''')
  exe(bin/'sync','#!/bin/sh\nexit 0\n')
  exe(probe/'ipb217_ram_state_arm',"#!/bin/sh\ncat <<'EOF'\n"+'\n'.join(['SDK_NC_TYPE=00000002','SDK_MODE=00000000','SDK_STATUS=00000000','SDK_AUTO_RECOVER=00000000','SDK_AUTO_CONNECT=00000000','SDK_SSID_PRESENT=00000000','SDK_PASSWORD_PRESENT=00000000','PARAM_LIVE_HEADER_VALID=00000001','PARAM_LIVE_SSID_PRESENT=00000000','PARAM_LIVE_PASSWORD_PRESENT=00000000'])+'\nEOF\n')
  exe(probe/'ipb217_param_state_arm','#!/bin/sh\necho PARAM_PRIMARY_VALID=00000001\nexit 0\n')
  exe(probe/'ipb217_param_cli_patch_arm',f'#!/bin/sh\necho "# patched" >> {work}/param\n')
  exe(probe/'ipb217_param_expected_arm',f'''#!/usr/bin/python3
from pathlib import Path
import sys,zlib,struct
p=Path({str(work/'expected.bin')!r});b=bytearray(p.read_bytes());b[0x401:0x481]=sys.argv[1].encode().ljust(128,b'\\0');b[0x481:0x501]=sys.argv[2].encode().ljust(128,b'\\0');struct.pack_into('<I',b,20,zlib.crc32(b[24:0x4000]));p.write_bytes(b);sys.exit(1)
''')
  script=(ROOT/'SD/test_shell/diagnostic.sh').read_text()
  for a,z in [('/tmp/sdcard',str(sd)),('/tmp/ipb217_param_v03.once',str(t/'once')),('/tmp/ipb217_param_v03',str(work)),('/tmp/sleep_flag',str(t/'sleep_flag')),('/moobox',str(t/'moobox')),('/proc',str(proc)),('/dev/mtd7',str(device)),('[ -c ','[ -f ')]:script=script.replace(a,z)
  mock=f'''mock_kill() {{
 case "$1" in
 -STOP) printf 'State: T\\n' > {task}/status; if [ "$MOCK_MODE" = prewrite_fail ]; then printf X >> {device}; fi;;
 -CONT) printf 'State: S\\n' > {task}/status;;
 *) command kill "$@";;
 esac
}}
'''
  script=mock+script.replace('kill -STOP','mock_kill -STOP').replace('kill -CONT','mock_kill -CONT').replace('kill "$guard"','mock_kill "$guard"')
  sh=t/'mock.sh';sh.write_text(script)
  env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'],MOCK_MODE=mode)
  r=subprocess.run(['sh',str(sh)],env=env);log=(sd/'ipb217-param-status.txt').read_text();rec=sd/'ipb217-param-private-recovery'
  assert 'SyntheticPass1' not in log and 'Synthetic AP' not in log
  if mode=='ok':
   assert r.returncode==0 and 'PARAM_ONLY_COMMIT_COMPLETE' in log and (rec/'COMMIT_COMPLETE.txt').is_file(),log
   assert (rec/'param-before.bin').read_bytes()==bytes(b) and (rec/'param-after.bin').read_bytes()==device.read_bytes();assert (task/'status').read_text()=='State: T\n'
   assert (t/'native_called').exists();(t/'native_called').unlink();subprocess.run(['sh',str(sh)],env=env);assert not (t/'native_called').exists()
  elif mode=='prewrite_fail':
   assert r.returncode!=0 and 'PAUSED_PREWRITE_REFUSED' in log and not (t/'native_called').exists() and (task/'status').read_text()=='State: S\n',log
  else:
   assert r.returncode!=0 and 'PARAM_READBACK_MISMATCH_NO_RETRY' in log and (t/'native_called').exists() and (rec/'ATTEMPT_STARTED.txt').is_file() and not (rec/'COMMIT_COMPLETE.txt').exists() and (task/'status').read_text()=='State: T\n',log
  print('PASS mock',mode)
if __name__=='__main__':
 for mode in ('ok','prewrite_fail','save_fail'):run(mode)
