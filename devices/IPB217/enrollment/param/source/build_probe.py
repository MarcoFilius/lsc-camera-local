"""Generate read-only ARMv5 probes for the verified IPB217 app_boot.
Neither probe opens a writable file, sends a network event, or writes target RAM.
The only write syscall writes enumerated metadata or booleans to stdout.
"""
from arm_assembler import Asm, EQ, NE, MI, HI
from pathlib import Path
import hashlib, struct, argparse
WSM=0x2c91e8
PARAM=0x25e680
LIVE=PARAM+0x401
BLOCK=0x4000
BACKUP=0x5000
SIG={
 0xc88cc:0xe59f0004,0xc88d0:0xe08f0000,0xc88d4:0xe12fff1e,0xc88d8:0x00200784,
 0xf081c:0xe3a02088,0xf0828:0xe2800f63,0xc677c:0xe2845002,0xc6798:0xe2845023,
 0xc687c:0xe2841068,0xc68e4:0xe2841080,0xc691c:0xe2842084,
 0xf6b50:0xe2806f63,0xf6b60:0xe2860002,0xf6b9c:0xe3a03006,0xf6ba0:0xe5c4318c,
 0x2e8d8:0xe59f300c,0x2e8ec:0x0025ea80,0x13e24:0xe2841001,0x13e34:0xe2841081,
 0x2d1b8:PARAM,0x2e160:LIVE,0x2e168:LIVE+128,
}
MAGIC=((0,0xaaaaaaaa),(4,0xbbbbbbbb),(8,0xcccccccc),(12,0xdddddddd),(16,BLOCK))

def check_firmware(path):
 raw=Path(path).read_bytes()
 assert hashlib.sha256(raw).hexdigest()=='3a736af8256e81b7fe5b1cb58d2a5bdd52b149c72e13316f49ed184982627a52'
 for addr,val in SIG.items(): assert struct.unpack_from('<I',raw,addr-0x10000)[0]==val,hex(addr)

def start(a):
 a.ldr(0,13);a.cmp(0,2);a.b('badargs',NE)
 a.ldr(0,13,8);a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)

def read_at(a,addr,buf,n):
 a.reg(0,8);a.lit(1,addr);a.mov(2,0);a.svc(19);a.lit(1,addr);a.cmp(0,1,True);a.b('io',NE)
 a.reg(0,8);a.reg(1,buf);a.mov(2,n);a.svc(3);a.cmp(0,n);a.b('io',NE)

def close(a): a.reg(0,8);a.svc(6)

def formatters(a):
 strings=[]
 def label(name):
  key='name'+str(len(strings));s=(name+'=').encode();strings.append((key,s))
  a.lit(1,key);a.mov(0,1);a.mov(2,len(s));a.svc(4);a.cmp(0,len(s));a.b('write',NE)
 def value(name,ptr,off,size=1):
  label(name);a.ldr(0,ptr,off,byte=size==1);a.b('hex',link=True)
 def presence(name,ptr,off):
  label(name);a.ldr(0,ptr,off,True);a.cmp(0,0);a.dp(13,0,0,0,c=EQ);a.dp(13,0,0,1,c=NE);a.b('hex',link=True)
 def match(name,ptr1,off1,ptr2,off2,n):
  label(name);a.add(0,ptr1,off1) if off1<256 else (a.lit(0,off1),a.dp(4,0,ptr1,0,True))
  a.add(1,ptr2,off2) if off2<256 else (a.lit(1,off2),a.dp(4,1,ptr2,1,True))
  a.mov(2,n); a.ldr(3,0,byte=True);a.cmp(3,0);a.b(name+'_no',EQ)
  a.label(name+'_loop');a.ldr(3,0,byte=True);a.ldr(4,1,byte=True);a.cmp(3,4,True);a.b(name+'_no',NE)
  a.cmp(3,0);a.b(name+'_yes',EQ);a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b(name+'_loop',NE)
  a.label(name+'_no');a.mov(0,0);a.b(name+'_emit');a.label(name+'_yes');a.mov(0,1);a.label(name+'_emit');a.b('hex',link=True)
 def finish():
  a.label('hex');a.reg(4,0);a.reg(1,11);a.mov(5,8)
  a.label('hexloop');a.e(0xe1a06e24);a.cmp(6,9);a.add(6,6,48);a.dp(4,6,6,39,c=HI)
  a.str(6,1,byte=True);a.add(1,1,1);a.e(0xe1a04204);a.sub(5,5,1);a.cmp(5,0);a.b('hexloop',NE)
  a.mov(6,10);a.str(6,1,byte=True);a.reg(1,11);a.mov(0,1);a.mov(2,9);a.svc(4);a.cmp(0,9);a.b('write',NE);a.ret()
  for lab,rc in (('signature',12),('io',13)):
   a.label(lab);close(a);a.exit(rc)
  a.label('badargs');a.exit(2);a.label('open');a.exit(10);a.label('write');a.exit(14)
  return a.finish(strings)
 return label,value,presence,match,finish

def build_ram():
 a=Asm();start(a)
 a.sub(13,13,448);a.reg(11,13);a.add(9,11,32);a.add(10,9,144)
 for addr,val in SIG.items():
  read_at(a,addr,11,4);a.ldr(0,11);a.lit(1,val);a.cmp(0,1,True);a.b('signature',NE)
 read_at(a,WSM,9,136);read_at(a,PARAM,11,24);read_at(a,LIVE,10,256);close(a)
 a.mov(12,0)
 for off,val in MAGIC:
  a.ldr(0,11,off);a.lit(1,val);a.cmp(0,1,True);a.b('param_flag_done',NE)
 a.mov(12,1)
 a.label('param_flag_done')
 label,value,presence,match,finish=formatters(a)
 for name,off,size in [('SDK_NC_TYPE',0,1),('SDK_MODE',1,1),('SDK_STATUS',104,1),('SDK_AUTO_RECOVER',128,4),('SDK_AUTO_CONNECT',132,4)]:value(name,9,off,size)
 for name,off in [('SSID',2),('PASSWORD',35)]:presence('SDK_'+name+'_PRESENT',9,off)
 label('PARAM_LIVE_HEADER_VALID');a.reg(0,12);a.b('hex',link=True)
 a.cmp(12,0);a.b('end',EQ)
 for name,off,poff,n in [('SSID',2,0,33),('PASSWORD',35,128,65)]:
  presence('PARAM_LIVE_'+name+'_PRESENT',10,poff);match('SDK_'+name+'_MATCH_PARAM',9,off,10,poff,n)
 a.label('end');a.exit(0)
 return finish()

def build_param():
 a=Asm();start(a);a.sub(13,13,0x8000);a.sub(13,13,32);a.reg(11,13);a.add(9,11,32);a.add(10,9,BLOCK)
 read_at(a,0,9,BLOCK);read_at(a,BACKUP,10,BLOCK);close(a)
 # Two independent validity flags, stored in scratch after CRC validation.
 for ptr,offs,name in [(9,16,'primary'),(10,20,'backup')]:
  a.mov(12,0)
  for off,val in MAGIC:
   a.ldr(0,ptr,off);a.lit(1,val);a.cmp(0,1,True);a.b(name+'_done',NE)
  a.add(0,ptr,24);a.b('crc',link=True);a.ldr(1,ptr,20);a.cmp(0,1,True);a.b(name+'_done',NE);a.mov(12,1)
  a.label(name+'_done');a.str(12,11,offs)
 label,value,presence,match,finish=formatters(a)
 for ptr,offs,name in [(9,16,'PARAM_PRIMARY'),(10,20,'PARAM_BACKUP')]:
  value(name+'_VALID',11,offs,4);a.ldr(0,11,offs);a.cmp(0,0);a.b(name+'_done',EQ)
  presence(name+'_SSID_PRESENT',ptr,0x401);presence(name+'_PASSWORD_PRESENT',ptr,0x481)
  a.label(name+'_done')
 a.ldr(0,11,16);a.cmp(0,1);a.b('end',NE);a.ldr(0,11,20);a.cmp(0,1);a.b('end',NE)
 for name,off,n in [('SSID',0x401,128),('PASSWORD',0x481,128)]:match('PARAM_COPIES_'+name+'_NONEMPTY_MATCH',9,off,10,off,n)
 a.label('end');a.exit(0)
 a.label('crc');a.lit(1,0x3fe8);a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2);a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
 return finish()

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('firmware',type=Path);args=p.parse_args();check_firmware(args.firmware)
 out=Path(__file__).resolve().parents[1]/'SD/provision_probe';out.mkdir(parents=True,exist_ok=True)
 for name,build in [('ipb217_ram_state_arm',build_ram),('ipb217_param_state_arm',build_param)]:
  b=build();f=out/name;f.write_bytes(b);f.chmod(0o755);print(name,len(b),hashlib.md5(b).hexdigest())
