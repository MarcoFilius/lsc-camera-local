"""Generate fixed ARMv5 EABI Wi-Fi provisioning helpers. The expected-file
helper checks both PARAM records and constructs the predicted readback in
a fixed temporary regular file, never touching MTD. The RAM helper writes
only the two native, 128-byte WLAN string fields after strict guards.
"""
from pathlib import Path
import struct,hashlib
from build_led_setting_helpers import Asm,BASE,ENTRY,EQ,NE,MI,HI
EXPECTED=b'/tmp/ipc271_wifi_param_trial/expected.bin\0'
SIZE=0x20000;BLOCK=0x4000;BACKUP=0x5000
PARAM=0x24361c;SSID_OFFSET=0x401;PWD_OFFSET=0x481;LIVE=PARAM+SSID_OFFSET
# Native sys param pointer = 0x243a1c. SSID and password are contiguous
# 128-byte fields, excluding status (offset 0x400) and everything after.
def args(a,ram=False):
 argc=4 if ram else 3
 a.ldr(0,13);a.cmp(0,argc);a.b('badargs',NE)
 if ram:a.ldr(6,13,8)
 a.reg(12,13);a.sub(13,13,256);a.reg(11,13)
 for tag,idx,offset,minimum,maximum in [('ssid',3 if ram else 2,0,1,32),('pwd',4 if ram else 3,128,8,63)]:
  a.ldr(0,12,idx*4);a.add(1,11,offset);a.mov(2,0)
  a.label('copy_'+tag);a.ldr(3,0,byte=True);a.cmp(3,0);a.b('end_'+tag,EQ)
  a.cmp(2,maximum);a.b('badargs',EQ)
  a.str(3,1,byte=True);a.add(0,0,1);a.add(1,1,1);a.add(2,2,1);a.b('copy_'+tag)
  a.label('end_'+tag);a.mov(4,minimum);a.cmp(4,2,True);a.b('badargs',HI)
  a.label('pad_'+tag);a.cmp(2,128);a.b('done_'+tag,EQ)
  a.str(3,1,byte=True);a.add(1,1,1);a.add(2,2,1);a.b('pad_'+tag)
  a.label('done_'+tag)

def compare(a,ptr,tag,changed,same):
 # ptr points to actual bytes; r11 to desired fields.
 a.reg(0,ptr);a.reg(1,11);a.mov(2,256)
 a.label('compare_'+tag);a.ldr(3,0,byte=True);a.ldr(4,1,byte=True)
 a.cmp(3,4,True);a.b(changed,NE)
 a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b('compare_'+tag,NE);a.b(same)

def build_file():
 a=Asm();args(a)
 a.lit(0,'file');a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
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
 a.lit(0,SSID_OFFSET);a.dp(4,10,9,0,True) # r10 = main + SSID offset
 compare(a,10,'before','change','same')
 a.label('change');a.reg(0,10);a.reg(1,11);a.mov(2,256)
 a.label('replace');a.ldr(3,1,byte=True);a.str(3,0,byte=True)
 a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b('replace',NE)
 a.add(0,9,24);a.b('crc',link=True);a.str(0,9,20)
 seek(0);a.reg(0,8);a.reg(1,9);a.mov(2,BLOCK);a.svc(4);a.cmp(0,BLOCK);a.b('write',NE)
 a.mov(6,1);a.b('close')
 # Same native reflected CRC32 (verified on both original PARAM records).
 a.label('crc');a.lit(1,0x3fe8);a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2)
 a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
 for lab,rc in (('same',0),('io',13),('invalid',12),('write',14)):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish([('file',EXPECTED)])

def build_ram():
 a=Asm();args(a,True)
 a.reg(0,6);a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 a.sub(13,13,256);a.reg(9,13)
 def seek(n):
  a.reg(0,8);a.lit(1,n);a.mov(2,0);a.svc(19);a.lit(1,n);a.cmp(0,1,True);a.b('io',NE)
 def read(n,size):
  seek(n);a.reg(0,8);a.reg(1,9);a.mov(2,size);a.svc(3);a.cmp(0,size);a.b('io',NE)
 def check(n,v):
  read(n,4);a.ldr(0,9);a.lit(1,v);a.cmp(0,1,True);a.b('invalid',NE)
 # Verify exact native sys field access and live PARAM record header.
 for n,v in ((0x2e16c,0xe59f300c),(0x2e180,0x243a1c),(0x139ec,0xe2841001),(0x139fc,0xe2841081),
             (PARAM,0xaaaaaaaa),(PARAM+4,0xbbbbbbbb),(PARAM+8,0xcccccccc),
             (PARAM+12,0xdddddddd),(PARAM+16,BLOCK),
             (0x21bf28,0),(0x242aa4,0),(0x21bf98,0),(0x21d240,0)):check(n,v)
 read(LIVE,256);compare(a,9,'ram_before','change','same')
 a.label('change');seek(LIVE);a.reg(0,8);a.reg(1,11);a.mov(2,256);a.svc(4);a.cmp(0,256);a.b('write',NE)
 read(LIVE,256);compare(a,9,'ram_after','verify','same')
 for lab,rc in (('same',0),('io',13),('invalid',12),('write',14),('verify',15)):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish()

if __name__=='__main__':
 root=Path(__file__).resolve().parent.parent/'SD/provision_probe'
 for name,build in [('ipc271_wifi_expected_arm',build_file),('ipc271_wifi_ram_arm',build_ram)]:
  data=build();p=root/name;p.write_bytes(data);p.chmod(0o755)
  print(name,len(data),hashlib.md5(data).hexdigest())
