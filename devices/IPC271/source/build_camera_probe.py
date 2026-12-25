"""Generate two ARMv5 read-only probes. No credentials or raw memory in output."""
from pathlib import Path
from arm_asm import *
import hashlib

PARAM=0x24361c
FIELDS=[
 ('PIR_ENABLE_RAW',0xc00,1),
 ('PIR_DURATION_SECONDS',0xc01,2),
 ('PIR_DELAY_RAW',0xc03,2),
 ('PIR_SENS_RAW',0xc05,1),
 ('PIR_FIELD6_RAW',0xc06,1),
 ('AUTO_SIREN_RAW',0xc07,1),
 ('PIR_FIELD8_RAW',0xc08,1),
 ('STATUS_LED_PREF',0xc09,1),
 ('WHITE_LIGHT_MODE_RAW',0x83b,1),
 ('NIGHT_MODE_RAW',0xe03,1),
 ('FLIP',0x80b,1),('MIRROR',0x80c,1),
 ('ANTI_FLICKER_RAW',0x811,1),('WATERMARK',0x812,1),
 ('MOTION_RECORD',0x24de,1),('HUMAN_RECORD',0x24df,1),
 ('MOTION_PUSH',0x24e0,1),('HUMAN_PUSH',0x24e1,1),
 ('ALARM_LINKAGE_USAGE',0x24e2,1),
]
RUNTIME=[
 ('NATIVE_SLEEP',0x21bf28,1),
 ('WHITE_MANUAL_MODE_STATE',0x21a484,4),
 ('MOTION_LIGHT_ACTIVE',0x21d244,4),
 ('MOTION_SIREN_ACTIVE',0x242a58,4),
]
SIG={
 0x30764:0xe5d33c00,0x307e4:PARAM,
 0x2e1f0:0xe5933c00,0x2e210:PARAM,
 0x2e220:0xe5d32c03,0x2e224:0xe5d33c04,0x2e248:PARAM,
 0x2e258:0xe5d33c05,0x2e27c:0xe5d33c06,0x2e2a0:0xe5d33c07,
 0x2e2c4:0xe5d33c08,0x2e2e8:0xe5d33c09,
 0x2e2fc:PARAM,
 0x2f1ec:0xe5d3383b,0x2f200:PARAM,
 0x2e618:0xe5d33e03,0x2e62c:PARAM,
 0x2e430:0xe5d3380b,0x2e454:0xe5d3380c,
 0x2e4f0:0xe5d33811,0x2f1c8:0xe5d33812,
 0x2f898:0x245a1c,
 0x135ac:0xe5d000de,0x135d0:0xe5d000df,0x13618:0xe5d000e0,
 0x13640:0xe5d010e1,0x135f4:0xe5d000e2,
 0x15368:0x21a484,0x1d7b4:0xe5834000,0x1d7c0:0xe5835000,
}
BLOCK=0x4000
BACKUP=0x5000
def build(flash=False):
 a=Asm();strings=[]
 a.ldr(0,13);a.cmp(0,1 if flash else 2);a.b('badargs',NE)
 if flash:
  strings.append(('path',b'/dev/mtd7\0'));a.lit(0,'path')
 else:a.ldr(0,13,8)
 a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 # All input fds opened O_RDONLY. Flash is opened read-only even on the standard MTD node.
 a.sub(13,13,0x8000 if flash else 256);a.reg(11,13)
 def read_at(address,ptr,n):
  a.lit(0,address);a.reg(1,ptr);a.mov(2,n);a.b('read_at',link=True)
 def emit(name,ptr,off,size):
  # Read byte/halfword explicitly: no unaligned ARM word loads.
  a.lit(0,off);a.dp(4,6,ptr,0,True)
  a.ldr(0,6,byte=size!=4)
  if size==2:
   a.ldr(1,6,1,True);a.e(0xe1800401) # ORR r0,r0,r1,LSL #8
  a.reg(9,0)
  key='name'+str(len(strings));s=(name+'=').encode();strings.append((key,s))
  a.lit(1,key);a.mov(0,1);a.mov(2,len(s));a.svc(4);a.cmp(0,len(s));a.b('write',NE)
  a.reg(0,9);a.b('hex',link=True)
 if flash:
  # Buffers have 16 bytes of separate scratch for formatting; use an additional stack slot.
  a.sub(13,13,16);a.reg(11,13);a.add(10,11,16)
  read_at(0,10,BLOCK)
  for off,val in ((0,0xaaaaaaaa),(4,0xbbbbbbbb),(8,0xcccccccc),(12,0xdddddddd),(16,BLOCK)):
   a.ldr(0,10,off);a.lit(1,val);a.cmp(0,1,True);a.b('signature',NE)
  a.add(0,10,24);a.b('crc',link=True);a.ldr(1,10,20);a.cmp(0,1,True);a.b('signature',NE)
  for name,off,size in FIELDS:emit('PRIMARY_'+name,10,off,size)
  read_at(BACKUP,10,BLOCK)
  for off,val in ((0,0xaaaaaaaa),(4,0xbbbbbbbb),(8,0xcccccccc),(12,0xdddddddd),(16,BLOCK)):
   a.ldr(0,10,off);a.lit(1,val);a.cmp(0,1,True);a.b('backup_invalid',NE)
  a.add(0,10,24);a.b('crc',link=True);a.ldr(1,10,20);a.cmp(0,1,True);a.b('backup_invalid',NE)
  for name,off,size in FIELDS:emit('BACKUP_'+name,10,off,size)
 else:
  for addr,val in SIG.items():
   read_at(addr,11,4);a.ldr(0,11);a.lit(1,val);a.cmp(0,1,True);a.b('signature',NE)
  a.add(10,11,16)
  fields=[(n,PARAM+o,s) for n,o,s in FIELDS]+RUNTIME
  for i,(name,addr,size) in enumerate(fields):
   a.add(9,10,4*i);read_at(addr,9,size)
  for i,(name,addr,size) in enumerate(fields):emit(name,10,i*4,size)
 a.reg(0,8);a.svc(6);a.exit(0)
 # Read fixed input bytes: seek, check exact length; no writes to input.
 a.label('read_at');a.reg(3,0);a.reg(4,1);a.reg(5,2)
 a.reg(0,8);a.reg(1,3);a.mov(2,0);a.svc(19);a.cmp(0,3,True);a.b('io',NE)
 a.reg(0,8);a.reg(1,4);a.reg(2,5);a.svc(3);a.cmp(0,5,True);a.b('io',NE);a.ret()
 a.label('hex');a.reg(4,0);a.reg(1,11);a.mov(5,8)
 a.label('hexloop');a.e(0xe1a06e24)
 a.cmp(6,9);a.add(6,6,48);a.dp(4,6,6,39,c=HI)
 a.str(6,1,byte=True);a.add(1,1,1);a.e(0xe1a04204)
 a.sub(5,5,1);a.cmp(5,0);a.b('hexloop',NE)
 a.mov(6,10);a.str(6,1,byte=True);a.reg(1,11);a.mov(0,1);a.mov(2,9);a.svc(4);a.cmp(0,9);a.b('write',NE);a.ret()
 if flash:
  a.label('crc');a.lit(1,0x3fe8);a.lit(2,0xffffffff);a.lit(5,0xedb88320)
  a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
  a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2)
  a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
  a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
  a.label('backup_invalid');a.reg(0,8);a.svc(6);a.exit(15)
 for lab,rc in (('signature',12),('io',13)):
  a.label(lab);a.reg(0,8);a.svc(6);a.exit(rc)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10);a.label('write');a.exit(14)
 return a.finish(strings)
if __name__=='__main__':
 root=Path(__file__).resolve().parents[1]/'SD/provision_probe'
 for name,flash in [('ipc271_camera_ram_read_arm',False),('ipc271_camera_flash_read_arm',True)]:
  p=root/name;data=build(flash);p.write_bytes(data);p.chmod(0o755)
  print(name,len(data),hashlib.md5(data).hexdigest())
