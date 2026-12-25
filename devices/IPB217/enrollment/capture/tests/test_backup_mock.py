"""Linux mock of the SD script: regular files in place of MTD nodes.
Only synthetic fixture data are read; simulated firmware edits fixture files.
No device access. Real hardware execution is still required.
"""
import os, pathlib, subprocess, tempfile, shutil
ROOT=pathlib.Path(__file__).resolve().parents[1]
GEOM=((0,0x10000,'SPL'),(1,0x1000,'ENV'),(2,0x1000,'ENVBK'),(3,0x10000,'DTB'),(4,0x24b000,'KERNEL'),(5,0xc8000,'ROOTFS'),(6,0x4000,'FACTORY'),(7,0x20000,'PARAM'),(8,0x10000,'CONFIG'),(9,0x20000,'USR_CONFIG'),(10,0x44f000,'APP2'),(11,0x28000,'FASTSYS'))

def executable(p,s):p.write_text(s);p.chmod(0o755)
def run(mode):
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        t=pathlib.Path(td);sd=t/'sd';usr=t/'usr';dev=t/'dev';bin=t/'bin';boot=t/'moobox';proc=t/'proc'
        for p in (sd,usr,dev,bin,boot,proc):p.mkdir()
        (sd/'private-backup.enabled').write_text('synthetic')
        for n,size,name in GEOM:(dev/f'mtd{n}').write_bytes(bytes([n])*size)
        (proc/'mtd').write_text(''.join(f'mtd{n}: {size:08x} 00001000 "{name}"\n' for n,size,name in GEOM))
        (proc/'mounts').write_text(f'{dev}/mtdblock9 {usr} jffs2 rw 0 0\n')
        for name,n in [('tuya_user.db',30560),('tuya_user.db_bak',30560),('tuya_enckey.db',16)]: (usr/name).write_bytes(b'S'*n)
        md5=shutil.which('md5sum');assert md5
        executable(bin/'md5sum',f'''#!/bin/sh
case "$1" in
 {boot}/bin/app_boot) echo "062d8061b69c3348c47b77f854896c81  $1";;
 {boot}/bin/app_media) echo "9e46c4fa5cac68c2de2971dc906e3567  $1";;
 *) exec {md5} "$@";;
esac
''')
        executable(bin/'cp',f'''#!/usr/bin/python3
import os,sys,pathlib,shutil
s=pathlib.Path(sys.argv[1]);d=pathlib.Path(sys.argv[2]);shutil.copyfile(s,d)
if s.name=='tuya_user.db_bak' and s.parent==pathlib.Path({str(usr)!r}):
 m=os.environ['MOCK_CHANGE'];flag=pathlib.Path({str(t/'changed')!r})
 if m=='always' or (m=='once' and not flag.exists()):
  b=bytearray(s.read_bytes());b[0]^=1;s.write_bytes(b);flag.touch()
''')
        for name in ('sync','sleep'):executable(bin/name,'#!/bin/sh\nexit 0\n')
        for name in ('wc','mv'):executable(bin/name,'#!/bin/sh\necho applet not found >&2\nexit 127\n')
        script=(ROOT/'SD/test_shell/diagnostic.sh').read_text()
        for a,b in [('/tmp/sdcard',str(sd)),('/tmp/ipb217_backup_v022.once',str(t/'once')),('/moobox',str(boot)),('/proc/mtd',str(proc/'mtd')),('/proc/mounts',str(proc/'mounts')),('/tmp/usr_config',str(usr)),('/dev/mtd',str(dev/'mtd')),('[ -c ', '[ -f ')]:script=script.replace(a,b)
        sh=t/'mock.sh';sh.write_text(script)
        result=subprocess.run(['sh',str(sh)],env=dict(os.environ,PATH=str(bin)+':'+os.environ['PATH'],MOCK_CHANGE=mode),check=False)
        log=(sd/'ipb217-backup-status.txt').read_text();out=sd/'ipb217-private-backup'
        if mode=='always':
            assert result.returncode!=0 and 'NO_STABLE_SNAPSHOT_WINDOW' in log and not (out/'backup.complete').exists() and log.count('SNAPSHOT_ATTEMPT=')==6,log
        else:
            assert result.returncode==0 and log.endswith('BACKUP_COMPLETE\n') and (out/'backup.complete').is_file(),log
            assert log.count('SNAPSHOT_ATTEMPT=')==(2 if mode=='once' else 1),log
            for name in ('tuya_user.db','tuya_user.db_bak','tuya_enckey.db'):assert (out/name).read_bytes()==(usr/name).read_bytes()
            for n,size,name in GEOM:assert (out/f'mtd{n}_{name}.bin').stat().st_size==size
            assert not (sd/'private-backup.enabled').exists()
        assert 'SSSSSSSS' not in log
        print(f'PASS {mode}: {"bounded refusal without completion marker" if mode=="always" else "consistent snapshot and completion marker"}')
if __name__=='__main__':
    for mode in ('never','once','always'):run(mode)
