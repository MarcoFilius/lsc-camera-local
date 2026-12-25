"""ARMv5 fixed-layout backend; validates enumerated values and native CRC.
Only temporary expected/CLI files and enumerated live preference bytes writable.
"""
from pathlib import Path
import struct,hashlib
from arm_asm import *
from config_schema import FIELDS
from build_camera_probe import SIG,PARAM,BLOCK,BACKUP
SIZE=0x20000;WORK='/tmp/ipc271_config_apply';EXPECTED=WORK+'/expected.bin';CLI=WORK+'/param'
N=len(FIELDS)
def branch(src,dst):return 0xea000000|(((dst-src-8)//4)&0xffffff)
# The private CLI 'set sys bat_led' branch jumps into its unused GET branch.
# A static offset table limits the destination to precisely these settings.
# argv[4] contains 2 chars per field: -- or uppercase A-P encoded byte.
CAVE=0x21f20
def native_stub():
 w=[
 0xe5940010,  # ldr r0,[r4,#16] (argv[4])
 0xe28f1030,  # add r1,pc,#48 -> offset table at CAVE+0x3c
 0xe3a06001,  # mov r6,#1; native save flag
 0xe0d120b2,  # ldrh r2,[r1],#2
 0xe3520000,  # cmp r2,#0
 branch(CAVE+20,CAVE+56)&0x0fffffff, # beq finish
 0xe4d03001,  # ldrb r3,[r0],#1
 0xe4d0c001,  # ldrb r12,[r0],#1
 0xe353002d,  # cmp r3,#'-'
 branch(CAVE+36,CAVE+12)&0x0fffffff, # beq loop
 0xe2433041,  # sub r3,r3,#65
 0xe24cc041,  # sub r12,r12,#65
 0xe18c3203,  # orr r3,r12,r3,lsl #4
 0xe7c53002,  # strb r3,[r5,r2]
 # At +56 branch needs go to loop after store, end label separate
 ]
 # branch on sentinel to +60; table begins +64. Adjust ADR at +4.
 w[1]=0xe28f1034
 w[5]=branch(CAVE+20,CAVE+60)&0x0fffffff
 w += [branch(CAVE+56,CAVE+12), branch(CAVE+60,0x21dd0)]
 stub=struct.pack('<%dI'%len(w),*w)+struct.pack('<%dH'%(N+1),*(off-0x400 for _,_,off,_ in FIELDS),0)
 return stub+b'\0'*(-len(stub)%4)
STUB=native_stub()
def seek(a,off):
 a.reg(0,8);a.lit(1,off);a.mov(2,0);a.svc(19);a.lit(1,off);a.cmp(0,1,True);a.b('io',NE)
def read_at(a,off,p,n):
 seek(a,off);a.reg(0,8);a.reg(1,p);a.mov(2,n);a.svc(3);a.cmp(0,n);a.b('io',NE)
def write_at(a,off,p,n):
 seek(a,off);a.reg(0,8);a.reg(1,p);a.mov(2,n);a.svc(4);a.cmp(0,n);a.b('write',NE)
def checkword(a,p,offset,val,fail='invalid'):
 a.ldr(0,p,offset);a.lit(1,val);a.cmp(0,1,True);a.b(fail,NE)
def checkbyte(a,p,off,val,fail='invalid'):
 a.ldr(0,p,off,True);a.cmp(0,val);a.b(fail,NE)
def open_fixed(a):
 a.lit(0,'file');a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
def finish(a,other=(),strings=()):
 for lab,rc in (('same',0),('io',13),('invalid',12),('write',14),('verify',15),*other):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish(strings)
def decode(a,ptr,buf,tag,allow_keep):
 # Validate exact positional string, each code against field-specific allowlist.
 for i,(_,_,_,values) in enumerate(FIELDS):
  a.ldr(0,ptr,2*i,True);a.ldr(1,ptr,2*i+1,True)
  if allow_keep:
   a.cmp(0,45);a.b(tag+str(i)+'numeric',NE);a.cmp(1,45);a.b('badargs',NE)
   a.mov(2,255);a.b(tag+str(i)+'ok')
   a.label(tag+str(i)+'numeric')
  a.sub(0,0,65);a.sub(1,1,65);a.cmp(0,15);a.b('badargs',HI);a.cmp(1,15);a.b('badargs',HI)
  a.e(0xe1812200) # orr r2,r1,r0,lsl #4
  for v in values.values():a.cmp(2,v);a.b(tag+str(i)+'ok',EQ)
  a.b('badargs');a.label(tag+str(i)+'ok');a.str(2,buf,i,True)
 a.ldr(0,ptr,2*N,True);a.cmp(0,0);a.b('badargs',NE)
def field_ptr(a,p,off):
 a.lit(0,off);a.dp(4,4,p,0,True)
def validate_raw(a,r,vals,tag):
 for v in vals:a.cmp(r,v);a.b(tag,EQ)
 a.b('invalid');a.label(tag)
def crc(a):
 a.label('crc');a.lit(1,0x3fe8);a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2)
 a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
def build_expected():
 a=Asm();a.ldr(0,13);a.cmp(0,2);a.b('badargs',NE);a.ldr(6,13,8)
 a.sub(13,13,64);a.reg(11,13);decode(a,6,11,'D',True)
 open_fixed(a)
 a.reg(0,8);a.mov(1,0);a.mov(2,2);a.svc(19);a.cmp(0,SIZE);a.b('io',NE)
 a.sub(13,13,0x8000);a.reg(9,13);a.add(10,9,BLOCK)
 read_at(a,0,9,BLOCK);read_at(a,BACKUP,10,BLOCK)
 for p in (9,10):
  for off,val in ((0,0xaaaaaaaa),(4,0xbbbbbbbb),(8,0xcccccccc),(12,0xdddddddd),(16,BLOCK)):
   checkword(a,p,off,val)
  a.add(0,p,24);a.b('crc',link=True);a.ldr(1,p,20);a.cmp(0,1,True);a.b('invalid',NE)
  checkbyte(a,p,0xc02,0)
 # Baselines for observed settings must match both valid records.
 # Baseline output consists of 2 chars per allowlisted field, no secret bytes.
 for i,(_,_,off,vals) in enumerate(FIELDS):
  field_ptr(a,9,off);a.ldr(3,4,byte=True);validate_raw(a,3,vals.values(),'known'+str(i))
  field_ptr(a,10,off);a.ldr(0,4,byte=True);a.cmp(0,3,True);a.b('invalid',NE)
  a.e(0xe1a00223);a.add(0,0,65);a.str(0,11,16+2*i,True)
  a.dp(0,0,3,15);a.add(0,0,65);a.str(0,11,17+2*i,True)
 a.add(1,11,16);a.mov(0,1);a.mov(2,2*N);a.svc(4);a.cmp(0,2*N);a.b('write',NE)
 # Apply only changed and requested bytes.
 a.mov(6,0)
 for i,(_,_,off,_) in enumerate(FIELDS):
  a.ldr(3,11,i,True);a.cmp(3,255);a.b('skip'+str(i),EQ)
  field_ptr(a,9,off);a.ldr(0,4,byte=True);a.cmp(0,3,True);a.b('skip'+str(i),EQ)
  a.str(3,4,byte=True);a.mov(6,1)
  a.label('skip'+str(i))
 a.cmp(6,0);a.b('same',EQ)
 a.add(0,9,24);a.b('crc',link=True);a.str(0,9,20)
 write_at(a,0,9,BLOCK);a.b('changed')
 crc(a)
 return finish(a,(('changed',1),),[('file',EXPECTED.encode()+b'\0')])
def build_patch(app):
 a=Asm();a.ldr(0,13);a.cmp(0,1);a.b('badargs',NE);open_fixed(a)
 a.sub(13,13,128);a.reg(9,13)
 edits=[(0x11db8,struct.pack('<I',branch(0x21db8,CAVE))),(CAVE-0x10000,STUB)]
 for off,b in edits:
  read_at(a,off,9,len(b))
  for i,v in enumerate(struct.unpack('<%dI'%(len(b)//4),app[off:off+len(b)])):checkword(a,9,4*i,v)
 for off,b in edits:
  for i,v in enumerate(struct.unpack('<%dI'%(len(b)//4),b)):a.lit(0,v);a.str(0,9,4*i)
  write_at(a,off,9,len(b));read_at(a,off,9,len(b))
  for i,v in enumerate(struct.unpack('<%dI'%(len(b)//4),b)):checkword(a,9,4*i,v,'verify')
 a.b('same')
 return finish(a,strings=[('file',CLI.encode()+b'\0')])
def build_ram(sync=False):
 a=Asm();a.ldr(0,13);a.cmp(0,4);a.b('badargs',NE)
 a.ldr(4,13,8);a.ldr(5,13,12);a.ldr(6,13,16)
 a.sub(13,13,128);a.reg(11,13);a.add(10,11,16)
 decode(a,5,11,'D',True);decode(a,6,10,'B',False)
 a.reg(0,4);a.mov(1,2 if sync else 0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 a.add(9,11,48)
 # Shortened verification signatures: exact stock hash and full probe checked by shell.
 for off,v in [(0x307e4,PARAM),(0x2e1f0,0xe5933c00),(0x2e258,0xe5d33c05),(0x135f4,0xe5d000e2),(0x2f898,0x245a1c),(PARAM,0xaaaaaaaa),(PARAM+16,BLOCK)]:
  read_at(a,off,9,4);checkword(a,9,0,v)
 read_at(a,0x21bf28,9,1);checkbyte(a,9,0,0)
 read_at(a,PARAM+0xc02,9,1);checkbyte(a,9,0,0)
 for i,(_,_,off,_) in enumerate(FIELDS):
  read_at(a,PARAM+off,9,1);a.ldr(0,9,byte=True);a.ldr(1,10,i,True);a.cmp(0,1,True);a.b('invalid',NE)
 if sync:
  for i,(_,_,off,_) in enumerate(FIELDS):
   a.ldr(0,11,i,True);a.cmp(0,255);a.b('skip'+str(i),EQ)
   a.ldr(1,10,i,True);a.cmp(0,1,True);a.b('skip'+str(i),EQ)
   a.str(0,9,byte=True);write_at(a,PARAM+off,9,1)
   read_at(a,PARAM+off,9,1);a.ldr(0,9,byte=True);a.ldr(1,11,i,True);a.cmp(0,1,True);a.b('verify',NE)
   a.label('skip'+str(i))
 a.b('same')
 return finish(a)
if __name__=='__main__':
 root=Path(__file__).resolve().parents[1]
 app=(root.parent/'analysis_local/app_boot').read_bytes()
 assert hashlib.md5(app).hexdigest()=='ee42654b4a9c07e96988cb1fc83ae9df'
 patched=bytearray(app);struct.pack_into('<I',patched,0x11db8,branch(0x21db8,CAVE));patched[CAVE-0x10000:CAVE-0x10000+len(STUB)]=STUB
 print('patched',hashlib.md5(patched).hexdigest(),'stub bytes',len(STUB))
 for n,fn in [('expected',build_expected),('patch',lambda:build_patch(app)),('precheck',build_ram),('sync',lambda:build_ram(True))]:
  p=root/'SD/provision_probe'/('ipc271_cfg_'+n+'_arm');b=fn();p.write_bytes(b);p.chmod(0o755)
  print(p.name,len(b),hashlib.md5(b).hexdigest())
