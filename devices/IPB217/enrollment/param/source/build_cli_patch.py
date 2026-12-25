"""Patch only a verified temporary IPB217 param CLI copy in /tmp.
The original executable is never opened by the generated helper.
No device partition, target process memory, or SDK database writes.
"""
from pathlib import Path
import struct,hashlib,argparse
from arm_assembler import Asm,EQ,NE,MI
OFFSET=0x1248c
PATH=b'/tmp/ipb217_param_v03/param\0'
OLD=(0xe3a02006,0xe59f1310,0xe594000c,0xeb05dd78,0xe3500000,0x1a000003,0xe5940010,0xeb05f63f,0xe3a06001)
NEW=(0xe2850001,0xe594100c,0xe3a02080,0xeb05ddd8,0xe2850081,0xe5941010,0xe3a02080,0xeb05ddd4,0xea0000a0)
# Stock dispatch, native getter, native save, literal bounded string copy and flash-save path.
SIG={0x12468:0xe3a02003,0x1246c:0xe59f1330,0x12474:0xeb05dd81,0x12480:0xeb003112,0x12484:0xe2505000,0x12488:0x0a000038,0x12734:0xeb002faa,0x12738:0xe3a00000,0x189c00:0xe3520003,0x1e618:0xe59f006c,0x1e640:0xe3a01000,0x1e648:0xeb002315}
STOCK_SHA='3a736af8256e81b7fe5b1cb58d2a5bdd52b149c72e13316f49ed184982627a52'
PATCHED_MD5='79c18961f95202dd5f70b8716347df73'
def verify_elf(path):
 raw=bytearray(Path(path).read_bytes());assert hashlib.sha256(raw).hexdigest()==STOCK_SHA
 assert struct.unpack_from('<9I',raw,OFFSET)==OLD
 for off,val in SIG.items():assert struct.unpack_from('<I',raw,off)[0]==val,hex(off)
 struct.pack_into('<9I',raw,OFFSET,*NEW);assert hashlib.md5(raw).hexdigest()==PATCHED_MD5
 print('Verified exact native CLI patch and temporary copy fingerprint; no firmware bytes emitted.')
def build():
 a=Asm();a.ldr(0,13);a.cmp(0,1);a.b('badargs',NE)
 a.lit(0,'file');a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0);a.sub(13,13,64)
 def seek(off):
  a.reg(0,8);a.lit(1,off);a.mov(2,0);a.svc(19);a.lit(1,off);a.cmp(0,1,True);a.b('io',NE)
 def check(off,words,fail):
  seek(off);a.reg(0,8);a.reg(1,13);a.mov(2,len(words)*4);a.svc(3);a.cmp(0,len(words)*4);a.b('io',NE)
  for i,val in enumerate(words):a.ldr(0,13,i*4);a.lit(1,val);a.cmp(0,1,True);a.b(fail,NE)
 check(OFFSET,OLD,'signature')
 for off,val in SIG.items():check(off,(val,),'signature')
 seek(OFFSET)
 for i,val in enumerate(NEW):a.lit(0,val);a.str(0,13,i*4)
 a.reg(0,8);a.reg(1,13);a.mov(2,36);a.svc(4);a.cmp(0,36);a.b('write',NE)
 check(OFFSET,NEW,'verify');a.mov(6,0);a.b('close')
 for lab,code in [('signature',11),('io',13),('write',14),('verify',15)]:a.label(lab);a.mov(6,code);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish([('file',PATH)])
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('firmware',type=Path);args=p.parse_args();verify_elf(args.firmware)
 b=build();f=Path(__file__).resolve().parents[1]/'SD/provision_probe/ipb217_param_cli_patch_arm';f.write_bytes(b);f.chmod(0o755);print(f.name,len(b),hashlib.md5(b).hexdigest())
