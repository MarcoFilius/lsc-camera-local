"""ARMv5 reader: only open O_RDONLY; output two validated fields to fd 1.
The shell redirects fd 1 to a mode-0600 temporary RAM file, never logs.
Return 0=live match, 1=live mismatch, 3=live unreadable.
Other statuses refuse connection; no writes to the input files.
"""
from pathlib import Path
import hashlib
from build_wifi_setting_helpers import Asm,EQ,NE,MI,HI,SIZE,BLOCK,BACKUP,SSID_OFFSET,LIVE,EXPECTED,compare

def build_reader():
 a=Asm()
 a.ldr(0,13);a.cmp(0,2);a.b('badargs',NE);a.ldr(6,13,8)
 # Snapshot must have exact partition size. Open read-only.
 a.lit(0,'file');a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 a.reg(0,8);a.mov(1,0);a.mov(2,2);a.svc(19);a.cmp(0,SIZE);a.b('io',NE)
 a.sub(13,13,0x8000);a.reg(9,13);a.add(10,9,BLOCK)
 def seek(n):
  a.reg(0,8);a.mov(1,n);a.mov(2,0);a.svc(19);a.cmp(0,n);a.b('io',NE)
 def read(ptr):
  a.reg(0,8);a.reg(1,ptr);a.mov(2,BLOCK);a.svc(3);a.cmp(0,BLOCK);a.b('io',NE)
 seek(0);read(9);seek(BACKUP);read(10)
 for ptr in (9,10):
  for off,val in ((0,0xaaaaaaaa),(4,0xbbbbbbbb),(8,0xcccccccc),(12,0xdddddddd),(16,BLOCK)):
   a.ldr(0,ptr,off);a.lit(1,val);a.cmp(0,1,True);a.b('invalid',NE)
  a.add(0,ptr,24);a.b('crc',link=True);a.ldr(1,ptr,20);a.cmp(0,1,True);a.b('invalid',NE)
 a.lit(11,SSID_OFFSET);a.dp(4,11,9,11,True)
 # Require bounded nonempty C strings and exact zero padding.
 # No CR/LF allowed in this two-line provisioning format.
 for tag,off,minlen,maxlen,reg in [('ssid',0,1,32,9),('pass',128,8,63,10)]:
  a.add(0,11,off);a.mov(2,0)
  a.label('scan_'+tag);a.ldr(3,0,byte=True);a.cmp(3,0);a.b('end_'+tag,EQ)
  a.cmp(2,maxlen);a.b('badfield',EQ)
  a.cmp(3,10);a.b('badfield',EQ);a.cmp(3,13);a.b('badfield',EQ)
  a.add(0,0,1);a.add(2,2,1);a.b('scan_'+tag)
  a.label('end_'+tag);a.mov(4,minlen);a.cmp(4,2,True);a.b('badfield',HI)
  a.reg(reg,2)
  a.label('pad_'+tag);a.cmp(2,128);a.b('done_'+tag,EQ)
  a.ldr(3,0,byte=True);a.cmp(3,0);a.b('badfield',NE)
  a.add(0,0,1);a.add(2,2,1);a.b('pad_'+tag)
  a.label('done_'+tag)
 a.reg(0,8);a.svc(6)
 # Read the live fields for diagnostics, using the exact same bytes.
 a.reg(0,6);a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('unreadable',MI);a.reg(8,0)
 a.reg(0,8);a.lit(1,LIVE);a.mov(2,0);a.svc(19);a.lit(1,LIVE);a.cmp(0,1,True);a.b('livereadfail',NE)
 a.sub(13,13,256);a.reg(4,13)
 a.reg(0,8);a.reg(1,4);a.mov(2,256);a.svc(3);a.cmp(0,256);a.b('livereadfail',NE)
 compare(a,4,'live','different','same')
 for label,rc in (('same',0),('different',1),('livereadfail',3)):
  a.label(label);a.mov(6,rc);a.b('close_live')
 a.label('close_live');a.reg(0,8);a.svc(6);a.b('output')
 a.label('unreadable');a.mov(6,3)
 a.label('output')
 # Change NUL to LF only in the local process's private stack buffer.
 # Write ONLY stdout; shell has redirected it to a private RAM file.
 for off,reg in ((0,9),(128,10)):
  a.add(1,11,off);a.dp(4,0,1,reg,True);a.mov(3,10);a.str(3,0,byte=True)
  a.add(2,reg,1);a.mov(0,1);a.svc(4);a.cmp(0,2,True);a.b('writefail',NE)
 a.reg(0,6);a.svc(1)
 # Verified native standard reflected CRC32, initial/final XOR all ones.
 a.label('crc');a.lit(1,0x3fe8);a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2)
 a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
 for lab,rc in (('badfield',2),('io',13),('invalid',12)):
  a.label(lab);a.mov(6,rc);a.b('close_bad')
 a.label('close_bad');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10);a.label('writefail');a.exit(14)
 return a.finish([('file',EXPECTED)])
if __name__=='__main__':
 p=Path(__file__).resolve().parents[1]/'SD/provision_probe/ipc271_stored_wifi_reader_arm'
 data=build_reader();p.write_bytes(data);p.chmod(0o755)
 print(p.name,len(data),hashlib.md5(data).hexdigest())
