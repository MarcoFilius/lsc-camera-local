"""Fixed-path guarded USR_CONFIG record writer. Only for the tested
IPB217 after the live SDK has been quiesced by the separate shell.
No device/MTD paths, arbitrary target names or credentials in logs."""
from pathlib import Path
import struct,zlib,hashlib,json
from arm_assembler import Asm,EQ,NE,MI,HI
def build_commit(original,patches,target):
 size=len(original);_,_,_=patches[0]
 hdr_off,oldhd,newhd=patches[1]
 ptr,oldarea,newdata=patches[2]
 oldlen,oldcrc=struct.unpack('<II',oldhd)
 newlen,newcrc=struct.unpack('<II',newhd)
 assert hdr_off==0xbc and ptr==0x71d4 and oldlen==192 and newlen<=256 and size==30560
 olddata=oldarea[:oldlen]
 assert zlib.crc32(olddata)==oldcrc and zlib.crc32(newdata)==newcrc
 assert target in ('tuya_user.db','tuya_user.db_bak')
 def path(prefix):return (prefix+target+'\x00').encode()
 strings=[('file',path('/tmp/usr_config/')),('original',path('/tmp/ipb217_sdk_v04/original_')),('candidate',path('/tmp/ipb217_sdk_v04/candidate_')),('olddata',olddata),('newdata',newdata),('name',b'gw_wsm\0')]
 a=Asm();a.ldr(0,13);a.cmp(0,1);a.b('badargs',NE)
 a.lit(0,'file');a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 a.reg(0,8);a.mov(1,0);a.mov(2,2);a.svc(19);a.cmp(0,0);a.b('io',MI);a.lit(1,size);a.cmp(0,1,True);a.b('layout',NE)
 a.sub(13,13,0x8000);a.reg(9,13)
 a.sub(13,13,0x8000);a.reg(11,13)
 def seek(off):
  a.reg(0,8);a.lit(1,off);a.mov(2,0);a.svc(19);a.lit(1,off);a.cmp(0,1,True);a.b('io',NE)
 def read_full(reg):
  seek(0);a.reg(0,8);a.reg(1,reg);a.lit(2,size);a.svc(3);a.lit(1,size);a.cmp(0,1,True);a.b('io',NE)
 def cmpword(off,val,fail):
  a.ldr(0,9,off);a.lit(1,val);a.cmp(0,1,True);a.b(fail,NE)
 def match_bytes(off,label,n,tag,fail):
  a.lit(0,off);a.dp(4,0,9,0,True);a.lit(1,label);a.mov(2,n)
  a.label(tag);a.ldr(3,0,byte=True);a.ldr(4,1,byte=True);a.cmp(3,4,True);a.b(fail,NE)
  a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b(tag,NE)
 def compare_buffers(tag,fail):
  a.reg(0,9);a.reg(1,11);a.lit(2,size)
  a.label(tag);a.ldr(3,0,byte=True);a.ldr(4,1,byte=True);a.cmp(3,4,True);a.b(fail,NE)
  a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b(tag,NE)
 def read_ref(label):
  a.lit(0,label);a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('reference',MI);a.reg(6,0)
  a.reg(0,6);a.mov(1,0);a.mov(2,2);a.svc(19);a.lit(1,size);a.cmp(0,1,True);a.b('refclose',NE)
  a.reg(0,6);a.mov(1,0);a.mov(2,0);a.svc(19);a.cmp(0,0);a.b('refclose',NE)
  a.reg(0,6);a.reg(1,11);a.lit(2,size);a.svc(3);a.lit(1,size);a.cmp(0,1,True);a.b('refclose',NE)
  a.reg(0,6);a.svc(6);a.cmp(0,0);a.b('reference',NE)
 read_full(9)
 read_ref('original');compare_buffers('originalmatch','reference')
 for off,v in ((4,2),(12,0x701c),(16,0x55aa55aa),(20,512)):cmpword(off,v,'layout')
 count=struct.unpack_from('<I',original,24)[0]
 assert count==5, 'unexpected factory SDK table count'
 cmpword(24,count,'layout')
 # Preserve unrelated fields and accept normal counter/record-length changes only
 # with exact key names, capacities, offsets and validity words from the local backup.
 for entry in range(32,32+56*count,56):
  for off in list(range(entry,entry+44,4))+[entry+52]:
   cmpword(off,struct.unpack_from('<I',original,off)[0],'layout')
 a.mov(10,24+56*count)
 a.add(0,9,4);a.reg(1,10);a.b('crc',link=True);a.ldr(1,9);a.cmp(0,1,True);a.b('header',NE)
 match_bytes(0x90,'name',7,'keymatch','layout')
 for off,v in ((0xb4,260),(0xb8,ptr),(0xbc,oldlen),(0xc0,oldcrc),(0xc4,1)):cmpword(off,v,'mismatch')
 match_bytes(ptr,'olddata',oldlen,'payloadmatch','mismatch')
 a.lit(0,ptr);a.dp(4,0,9,0,True);a.mov(1,oldlen);a.b('crc',link=True);a.lit(1,oldcrc);a.cmp(0,1,True);a.b('mismatch',NE)
 # All guards have passed. Modify only the local prediction buffer.
 a.ldr(0,9,8);a.lit(1,0xffffffff);a.cmp(0,1,True);a.b('header',EQ)
 a.add(0,0,1);a.str(0,9,8)
 a.lit(0,newlen);a.str(0,9,0xbc);a.lit(0,newcrc);a.str(0,9,0xc0)
 a.lit(0,ptr);a.dp(4,0,9,0,True);a.lit(1,'newdata');a.mov(2,newlen)
 a.label('copy');a.ldr(3,1,byte=True);a.str(3,0,byte=True);a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b('copy',NE)
 a.add(0,9,4);a.reg(1,10);a.b('crc',link=True);a.str(0,9)
 # Independently verify the full predicted candidate against the
 # already dry-run-verified RAM copy. Then write payload and metadata
 # before the header; flush before and after the header.
 read_ref('candidate');compare_buffers('candidatematch','reference')
 def flush():
  a.reg(0,8);a.svc(118);a.cmp(0,0);a.b('syncfail',NE)
 for off,n in ((ptr,newlen),(hdr_off,8),(0,12)):
  if off==0:flush()
  seek(off);a.reg(0,8);a.lit(1,off);a.dp(4,1,9,1,True);a.mov(2,n);a.svc(4);a.cmp(0,n);a.b('write',NE)
 flush()
 read_full(11)
 compare_buffers('verify','verifyfail')
 a.mov(6,0);a.b('close')
 # Standard reflected CRC32, dynamic length, preserves r8-r11.
 a.label('crc');a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2)
 a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
 for lab,rc in (('mismatch',12),('io',13),('write',14),('verifyfail',15),('header',16),('layout',17),('reference',18),('syncfail',19)):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('refclose');a.reg(0,6);a.svc(6);a.b('reference')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish(strings)
