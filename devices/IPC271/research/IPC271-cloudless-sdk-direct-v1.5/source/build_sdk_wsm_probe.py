"""Read-only, firmware-specific SDK WLAN metadata probe.
Only numeric fields and credential presence/equality booleans go to stdout.
No credential bytes, hashes, tokens, database contents, or writes to inputs.
"""
from pathlib import Path
import hashlib
from build_led_setting_helpers import Asm,EQ,NE,MI,HI
from build_wifi_setting_helpers import LIVE
WSM=0x2adfdc
SIG={
 0xc2cc8:0xe59f0004,0xc2ccc:0xe08f0000,0xc2cd0:0xe12fff1e,
 0xc2cd4:0x001eb17c,0xea918:0xe2800f63,0xc0b78:0xe2845002,
 0xc0b94:0xe2845023,0xc0c78:0xe2841068,0xc0ce0:0xe2841080,
 0xc0d18:0xe2842084,0xc13e8:0xe3a01001,0xc13f0:0xe3a01000,
}
def build_probe():
 a=Asm();strings=[]
 a.ldr(0,13);a.cmp(0,2);a.b('badargs',NE)
 a.ldr(0,13,8);a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 # 16-byte output/sig scratch, 144-byte WSM buffer, 256-byte PARAM fields.
 a.sub(13,13,416);a.reg(11,13);a.add(9,11,16);a.add(10,9,144)
 def read_at(addr,buf,n):
  a.reg(0,8);a.lit(1,addr);a.mov(2,0);a.svc(19);a.lit(1,addr);a.cmp(0,1,True);a.b('io',NE)
  a.reg(0,8);a.reg(1,buf);a.mov(2,n);a.svc(3);a.cmp(0,n);a.b('io',NE)
 for address,value in SIG.items():
  read_at(address,11,4);a.ldr(0,11);a.lit(1,value);a.cmp(0,1,True);a.b('signature',NE)
 read_at(WSM,9,136);read_at(LIVE,10,256)
 a.reg(0,8);a.svc(6)
 def label(name):
  key='name'+str(len(strings));s=(name+'=').encode();strings.append((key,s))
  a.lit(1,key);a.mov(0,1);a.mov(2,len(s));a.svc(4);a.cmp(0,len(s));a.b('write',NE)
 for name,offset,size in [
  ('SDK_NC_TYPE',0,1),('SDK_MODE',1,1),('SDK_STATUS',104,1),
  ('SDK_AUTO_RECOVER',128,4),('SDK_AUTO_CONNECT',132,4)]:
  label(name);a.ldr(0,9,offset,byte=size==1);a.b('hex',link=True)
 for name,off,param_off,limit in [('SSID',2,0,33),('PASSWORD',35,128,65)]:
  label('SDK_'+name+'_PRESENT')
  a.ldr(0,9,off,True);a.cmp(0,0);a.dp(13,0,0,0,c=EQ);a.dp(13,0,0,1,c=NE);a.b('hex',link=True)
  label('SDK_'+name+'_MATCH_PARAM')
  a.add(0,9,off);a.add(1,10,param_off);a.mov(2,limit)
  a.ldr(3,0,byte=True);a.cmp(3,0);a.b('no_'+name,EQ)
  a.label('loop_'+name);a.ldr(3,0,byte=True);a.ldr(4,1,byte=True)
  a.cmp(3,4,True);a.b('no_'+name,NE)
  a.cmp(3,0);a.b('yes_'+name,EQ)
  a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b('loop_'+name,NE)
  a.label('no_'+name);a.mov(0,0);a.b('emit_'+name)
  a.label('yes_'+name);a.mov(0,1)
  a.label('emit_'+name);a.b('hex',link=True)
 a.exit(0)
 # Format exactly eight hex digits + new line; no input bytes except
 # explicitly enumerated metadata and booleans are ever emitted.
 a.label('hex');a.reg(4,0);a.reg(1,11);a.mov(5,8)
 a.label('hexloop');a.e(0xe1a06e24) # mov r6,r4,lsr #28
 a.cmp(6,9);a.add(6,6,48);a.dp(4,6,6,39,c=HI)
 a.str(6,1,byte=True);a.add(1,1,1);a.e(0xe1a04204) # mov r4,r4,lsl #4
 a.sub(5,5,1);a.cmp(5,0);a.b('hexloop',NE)
 a.mov(6,10);a.str(6,1,byte=True);a.reg(1,11);a.mov(0,1);a.mov(2,9);a.svc(4);a.cmp(0,9);a.b('write',NE);a.ret()
 for lab,rc in (('signature',12),('io',13)):
  a.label(lab);a.reg(0,8);a.svc(6);a.exit(rc)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10);a.label('write');a.exit(14)
 return a.finish(strings)
if __name__=='__main__':
 p=Path(__file__).resolve().parents[1]/'SD/provision_probe/ipc271_sdk_wsm_probe_arm'
 data=build_probe();p.write_bytes(data);p.chmod(0o755)
 print(p.name,len(data),hashlib.md5(data).hexdigest())
