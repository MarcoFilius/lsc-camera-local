"""Read-only probe for IPC271-style SDK database geometry on IPB217.
Reports validated structure/CRC only. Does not read the encryption key or decrypt records.
"""
from build_probe import *

def build_db():
 a=Asm();start(a)
 a.sub(13,13,0x2000);a.sub(13,13,32);a.reg(11,13);a.add(9,11,32);a.add(10,9,4096)
 a.reg(0,8);a.mov(1,0);a.mov(2,2);a.svc(19);a.cmp(0,32);a.b('io',MI);a.lit(1,0x20000);a.cmp(0,1,True);a.b('signature',HI);a.str(0,11,16)
 read_at(a,0,9,32)
 for off,val in ((4,2),(12,0x701c),(16,0x55aa55aa),(20,512)):
  a.ldr(0,9,off);a.lit(1,val);a.cmp(0,1,True);a.b('signature',NE)
 a.ldr(2,9,24);a.cmp(2,64);a.b('signature',HI);a.str(2,11,20)
 # Read table bytes = 32+56*n, bounded 32..3616; native CRC excludes first and final four bytes.
 a.e(0xe1a03282) # mov r3, r2, lsl #5
 a.e(0xe0833202) # add r3, r3, r2, lsl #4
 a.e(0xe0833182) # add r3, r3, r2, lsl #3
 a.add(3,3,32);a.ldr(0,11,16);a.cmp(3,0,True);a.b('signature',HI);a.str(3,11,24)
 def read_dynamic(offreg,nreg,ptr):
  a.reg(0,8);a.reg(1,offreg);a.mov(2,0);a.svc(19);a.cmp(0,offreg,True);a.b('io',NE)
  a.reg(0,8);a.reg(1,ptr);a.reg(2,nreg);a.svc(3);a.cmp(0,nreg,True);a.b('io',NE)
 # The table begins at offset 32; for count==0 the stored CRC covers only 24 bytes after offset 4.
 a.mov(4,0);a.ldr(6,11,24);read_dynamic(4,6,9)
 a.add(0,9,4);a.sub(1,6,8);a.b('crc',link=True);a.ldr(1,9);a.cmp(0,1,True);a.b('signature',NE)
 # Search exactly one aligned gw_wsm key, no search of ciphertext or other records.
 a.ldr(5,11,20);a.add(4,9,32);a.mov(6,0);a.mov(12,0)
 a.label('tableloop');a.cmp(5,0);a.b('tableend',EQ)
 a.ldr(0,4);a.lit(1,0x775f7767);a.cmp(0,1,True);a.b('next',NE)
 a.ldr(0,4,4);a.lit(1,0x00ffffff);a.dp(0,0,0,1,True);a.lit(1,0x00006d73);a.cmp(0,1,True);a.b('next',NE)
 a.add(6,6,1);a.reg(12,4)
 a.label('next');a.add(4,4,56);a.sub(5,5,1);a.b('tableloop')
 a.label('tableend');a.cmp(6,1);a.b('signature',HI);a.str(6,11,20);a.cmp(6,0);a.b('empty',EQ)
 # Capacity +36, payload offset +40, ciphertext length +44, CRC +48, validity +52.
 a.ldr(0,12,52);a.cmp(0,1);a.b('signature',NE)
 a.ldr(4,12,40);a.ldr(6,12,44);a.ldr(3,12,36);a.ldr(0,12,48);a.str(0,11,28)
 a.cmp(6,0);a.b('signature',EQ);a.cmp(6,3,True);a.b('signature',HI);a.dp(8,0,6,15,s=True);a.b('signature',NE)
 a.lit(1,4096);a.cmp(6,1,True);a.b('signature',HI)
 a.ldr(0,11,24);a.cmp(0,4,True);a.b('signature',HI);a.ldr(0,11,16);a.cmp(4,0,True);a.b('signature',HI);a.dp(2,0,0,4,True);a.cmp(3,0,True);a.b('signature',HI)
 read_dynamic(4,6,10);a.reg(0,10);a.reg(1,6);a.b('crc',link=True);a.ldr(1,11,28);a.cmp(0,1,True);a.b('signature',NE)
 a.label('empty');close(a)
 label,value,presence,match,finish=formatters(a)
 label('DB_HEADER_CRC_VALID');a.mov(0,1);a.b('hex',link=True);value('GW_WSM_PRESENT',11,20,4)
 a.ldr(0,11,20);a.cmp(0,0);a.b('finish_ok',EQ)
 label('GW_WSM_ENTRY_AND_CIPHERTEXT_CRC_VALID');a.mov(0,1);a.b('hex',link=True)
 a.label('finish_ok');a.exit(0)
 a.label('crc');a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2);a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
 return finish()

if __name__=='__main__':
 b=build_db();f=Path(__file__).resolve().parents[1]/'SD/provision_probe/ipb217_db_state_arm';f.write_bytes(b);f.chmod(0o755);print(f.name,len(b),hashlib.md5(b).hexdigest())
