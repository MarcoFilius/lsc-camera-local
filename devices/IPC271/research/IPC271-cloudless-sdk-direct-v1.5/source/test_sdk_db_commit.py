"""Small instruction-level simulation of the generated ARM helpers.
Multiple mock filesystem handles, no physical access."""
from build_led_setting_helpers import *
import struct,zlib
MASK=0xffffffff
def simulate(binary,args,files,fail=None):
 r=[0]*16;sp=0x800000;r[13]=sp;pc=ENTRY;z=n=c=False
 # RAM includes executable and stack (1 MiB); filesystem mocked separately.
 mem=bytearray(0x900000);mem[BASE:BASE+len(binary)]=binary
 def store(a,v):struct.pack_into('<I',mem,a,v&MASK)
 def load(a):return struct.unpack_from('<I',mem,a)[0]
 store(sp,len(args)+1)
 for i,arg in enumerate(['helper']+args):
  addr=0x810000+i*0x100
  store(sp+4+4*i,addr);mem[addr:addr+len(arg)+1]=arg.encode()+b'\0'
 handles={}; seq=3;writes=[];syncs=0
 for step in range(10000000):
  w=load(pc);current=pc;pc+=4;cond=w>>28
  if not (cond==14 or cond==0 and z or cond==1 and not z or cond==4 and n or cond==8 and c and not z):continue
  if w==0xe12fff1e:pc=r[14];continue
  if w&0x0e000000==0x0a000000:
   if w&0x01000000:r[14]=pc
   off=w&0xffffff
   if off&0x800000:off-=0x1000000
   pc=current+8+off*4;continue
  if w==0xef000000:
   call=r[7]
   if call==1:return r[0],writes
   if call==5:
    path=bytes(mem[r[0]:mem.index(0,r[0])]).decode()
    assert r[1] in (0,2) and r[2]==0
    f=files.get(path)
    if f is None or fail=='open':r[0]=MASK
    else:
     handles[seq]=[f,0,r[1]];r[0]=seq;seq+=1
   elif call==19:
    h=handles[r[0]];h[1]=(len(h[0]) if r[2]==2 else 0)+r[1];r[0]=MASK if fail=='seek' else h[1]
   elif call==3:
    h=handles[r[0]];f,pos=h[0:2]
    count=0 if fail=='read' else min(r[2],max(0,len(f)-pos))
    mem[r[1]:r[1]+count]=f[pos:pos+count];h[1]+=count;r[0]=count
   elif call==4:
    h=handles[r[0]];f,pos,flags=h
    assert flags==2
    count=0 if fail=='write' else r[2]
    f[pos:pos+count]=mem[r[1]:r[1]+count];writes.append((pos,count));h[1]+=count;r[0]=count
   elif call==118:
    syncs+=1
    r[0]=MASK if fail=='sync' or (fail=='sync2' and syncs==2) else 0
   elif call==6:
    del handles[r[0]];r[0]=0
   else:raise AssertionError(call)
   continue
  if w&0x0e000000==0x04000000:
   rn=(w>>16)&15;rd=(w>>12)&15
   addr=(current+8 if rn==15 else r[rn])+(w&4095);byte=bool(w&0x400000)
   if w&0x100000:r[rd]=mem[addr] if byte else load(addr)
   elif byte:mem[addr]=r[rd]&255
   else:store(addr,r[rd])
   continue
  assert w&0x0c000000==0,hex(w)
  op=(w>>21)&15;rn=(w>>16)&15;rd=(w>>12)&15
  if w&0x02000000:
   v=w&255;rot=((w>>8)&15)*2
   if rot:v=((v>>rot)|(v<<(32-rot)))&MASK
  else:
   v=r[w&15];shift=(w>>7)&31;stype=(w>>5)&3
   if shift:
    if stype==1:v>>=shift
    elif stype==0:v=(v<<shift)&MASK
    else:raise AssertionError(hex(w))
  lhs=r[rn]
  if op==0 or op==8:res=lhs&v
  elif op==1:res=lhs^v
  elif op in (2,10):res=(lhs-v)&MASK
  elif op==4:res=(lhs+v)&MASK
  elif op==13:res=v
  elif op==15:res=(~v)&MASK
  else:raise AssertionError(hex(w))
  if w&0x100000:
   z=res==0;n=bool(res&0x80000000)
   if op in (2,10):c=lhs>=v
  if op not in (8,10):r[rd]=res
 raise AssertionError('no exit')

if __name__=='__main__':
 from pathlib import Path
 import sys
 from build_sdk_db_commit import build_commit
 from build_sdk_direct_transition import transition as candidate, committed_fixture
 root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
 from analyze_ipc271_jffs2 import reconstruct
 fs=reconstruct((root/'ipc271_post_enrollment_private/before_mtd9_USR_CONFIG.bin').read_bytes())
 key=fs['tuya_enckey.db'];db=committed_fixture(fs['tuya_user.db'],key,root)
 creds=(root/'IPC271-cloudless-wifi-v1.0/SD/ipc271_wifi.txt').read_text().splitlines()[:2]
 new,patches=candidate(db,key,creds)
 for name in ('tuya_user.db','tuya_user.db_bak'):
  b=build_commit(db,patches,name)
  def case(orig,live,predicted,rc,fail=None):
   actual=bytearray(live)
   files={'/tmp/usr_config/'+name:actual,'/tmp/ipc271_sdk_commit/original_'+name:bytearray(orig),'/tmp/ipc271_sdk_commit/candidate_'+name:bytearray(predicted)}
   status,writes=simulate(b,[],files,fail)
   assert status==rc,(status,rc)
   if rc==0:assert bytes(actual)==predicted and writes==[(0x71d4,224),(0xbc,8),(0,12)]
   if rc in (12,16,17,18,10,13):assert not writes and bytes(actual)==live
   assert bytes(files['/tmp/ipc271_sdk_commit/original_'+name])==orig
   assert bytes(files['/tmp/ipc271_sdk_commit/candidate_'+name])==predicted
  case(db,db,new,0)
  f=bytearray(db);struct.pack_into('<I',f,8,66);count=struct.unpack_from('<I',f,24)[0];struct.pack_into('<I',f,0,zlib.crc32(f[4:4+24+56*count]))
  changed,_=candidate(f,key,creds)
  case(f,f,changed,0)
  case(db,f,new,18)
  case(db,db,changed,18)
  f=bytearray(db);f[0]^=1;case(f,f,new,16)
  f=bytearray(db);f[0x71d4]^=1;case(f,f,new,12)
  for fail,rc in (('open',10),('seek',13),('read',13),('write',14),('sync',19),('sync2',19)):case(db,db,new,rc,fail)
 print('24 commit-helper cases passed: full source/candidate guards, backup/primary scoped writes and flush failures')
