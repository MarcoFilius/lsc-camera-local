"""Synthetic tests for actual generated ARM instructions, no physical access."""
from build_probe import *
from simulator import simulate
import zlib

def record(ssid=b'',password=b''):
 b=bytearray(BLOCK)
 for off,val in MAGIC:struct.pack_into('<I',b,off,val)
 b[0x401:0x401+len(ssid)]=ssid;b[0x481:0x481+len(password)]=password
 struct.pack_into('<I',b,20,zlib.crc32(b[24:]))
 return b

def ram(sdk=(b'',b''),param=(b'',b''),valid=True):
 b=bytearray(0x2d0000)
 for addr,v in SIG.items():struct.pack_into('<I',b,addr,v)
 b[WSM]=2;b[WSM+1]=0;b[WSM+104]=0
 for off,val in [(2,sdk[0]),(35,sdk[1])]:b[WSM+off:WSM+off+len(val)]=val
 b[PARAM:PARAM+BLOCK]=record(*param)
 if not valid:b[PARAM]^=1
 return b

def run(build,data,expected,rc=0,fail=None):
 before=bytes(data);result,out,writes=simulate(build(),['fixture'],{'fixture':data},fail)
 assert result==rc,(result,rc,out);assert not writes and bytes(data)==before
 if expected is not None:
  assert all(len(line.split(b'='))==2 for line in out.splitlines()),out
  actual={k.decode():int(v,16) for k,v in (line.split(b'=') for line in out.splitlines())}
  assert actual==expected,(actual,expected)
 assert b'SyntheticSSID' not in out and b'SyntheticPass1' not in out
 return out

def expect(sp,pp,valid,match):
 out=dict(SDK_NC_TYPE=2,SDK_MODE=0,SDK_STATUS=0,SDK_AUTO_RECOVER=0,SDK_AUTO_CONNECT=0,SDK_SSID_PRESENT=sp,SDK_PASSWORD_PRESENT=sp,PARAM_LIVE_HEADER_VALID=valid)
 if valid:out.update(PARAM_LIVE_SSID_PRESENT=pp,PARAM_LIVE_PASSWORD_PRESENT=pp,SDK_SSID_MATCH_PARAM=match,SDK_PASSWORD_MATCH_PARAM=match)
 return out
secret=(b'SyntheticSSID',b'SyntheticPass1');other=(b'OtherSSID',b'OtherPass1')
run(build_ram,ram(),expect(0,0,1,0));run(build_ram,ram(secret,secret),expect(1,1,1,1));run(build_ram,ram(secret,other),expect(1,1,1,0));run(build_ram,ram(secret,secret,False),expect(1,1,0,0));run(build_ram,ram(secret),expect(1,0,1,0))
for addr in SIG:
 b=ram();b[addr]^=1;assert not run(build_ram,b,None,rc=12)
for test,rc in [('open',10),('seek',13),('read',13),('write',14)]:run(build_ram,ram(),None,rc,fail=test)

def flash(p,b):
 f=bytearray(0x20000);f[:BLOCK]=p;f[BACKUP:BACKUP+BLOCK]=b;return f

def pexpect(p,b,pp=1,bp=1,match=1):
 d={'PARAM_PRIMARY_VALID':p,'PARAM_BACKUP_VALID':b}
 if p:d.update(PARAM_PRIMARY_SSID_PRESENT=pp,PARAM_PRIMARY_PASSWORD_PRESENT=pp)
 if b:d.update(PARAM_BACKUP_SSID_PRESENT=bp,PARAM_BACKUP_PASSWORD_PRESENT=bp)
 if p and b:d.update(PARAM_COPIES_SSID_NONEMPTY_MATCH=match,PARAM_COPIES_PASSWORD_NONEMPTY_MATCH=match)
 return d
run(build_param,flash(record(),record()),pexpect(1,1,0,0,0));run(build_param,flash(record(*secret),record(*secret)),pexpect(1,1));run(build_param,flash(record(*secret),record(*other)),pexpect(1,1,1,1,0))
for off in [0,0x100,BACKUP,BACKUP+0x100]:
 f=flash(record(*secret),record(*secret));f[off]^=1;run(build_param,f,pexpect(int(off>=BACKUP),int(off<BACKUP)))
for test,rc in [('open',10),('seek',13),('read',13),('write',14)]:run(build_param,flash(record(),record()),None,rc,fail=test)
print('PASS: synthetic RAM/signature/mismatch/I/O and independent PARAM magic/CRC/match tests; no input writes; no credentials printed.')
