"""Small instruction-level simulation of the generated ARM helpers.
Multiple mock filesystem handles, no physical access."""
from arm_assembler import *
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

