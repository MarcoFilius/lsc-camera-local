"""Small instruction-level simulation of the generated ARM helpers.
Synthetic PARAM records only; no physical flash access."""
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
 curfile=None;pos=0;writes=[]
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
    assert r[1]==2 and r[2]==0
    curfile=files.get(path);r[0]=3 if curfile is not None and fail!='open' else MASK;pos=0
   elif call==19:
    assert r[0]==3
    pos=(len(curfile) if r[2]==2 else 0)+r[1];r[0]=MASK if fail=='seek' else pos
   elif call==3:
    assert r[0]==3
    count=0 if fail=='read' else min(r[2],max(0,len(curfile)-pos))
    mem[r[1]:r[1]+count]=curfile[pos:pos+count];pos+=count;r[0]=count
   elif call==4:
    assert r[0]==3
    count=0 if fail=='write' else r[2]
    curfile[pos:pos+count]=mem[r[1]:r[1]+count];writes.append((pos,count));pos+=count;r[0]=count
   elif call==6:r[0]=0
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
def fixture(value):
 f=bytearray(b'\xff'*SIZE)
 for off in (0,BACKUP):
  block=bytearray((i%251 for i in range(BLOCK)))
  struct.pack_into('<5I',block,0,0xaaaaaaaa,0xbbbbbbbb,0xcccccccc,0xdddddddd,BLOCK)
  block[LED]=value;struct.pack_into('<I',block,20,zlib.crc32(block[24:]))
  f[off:off+BLOCK]=block
 return f
def test_file(initial,wanted,corrupt=None,fail=None):
 orig=fixture(initial)
 if corrupt is not None:orig[corrupt]^=1
 f=bytearray(orig)
 result,writes=simulate(build_file(),[str(wanted)],{EXPECTED[:-1].decode():f},fail)
 if corrupt is not None:assert result==12 and not writes
 elif fail:assert result in (10,13,14)
 elif initial==wanted:assert result==0 and not writes
 else:
  assert result==1 and writes==[(0,BLOCK)]
  ref=bytearray(orig);ref[LED]=wanted;struct.pack_into('<I',ref,20,zlib.crc32(ref[24:BLOCK]))
  assert f==ref
def test_ram(initial,wanted,corrupt=None,fail=None):
 data=bytearray(0x250000)
 for off,val in ((0x2e2e4,0xe59f3010),(0x2e2e8,0xe5d33c09),(0x2e2fc,PARAM),
             (0x2e870,0xe59f3014),(0x2e874,0xe5c32c09),(0x2e88c,PARAM)):
  struct.pack_into('<I',data,off,val)
 data[LIVE_LED]=initial
 if corrupt is not None:data[corrupt]^=1
 orig=bytearray(data)
 result,writes=simulate(build_ram(),['/proc/42/mem',str(wanted)],{'/proc/42/mem':data},fail)
 if corrupt is not None or initial>1:assert result==12 and not writes
 elif fail:assert result in (10,13,14)
 elif initial==wanted:assert result==0 and not writes
 else:
  assert result==0 and writes==[(LIVE_LED,1)]
  orig[LIVE_LED]=wanted;assert data==orig
if __name__=='__main__':
 for i,w in [(1,0),(0,1),(0,0),(1,1)]:test_file(i,w);print('FILE',i,w,'passed',flush=True)
 for bad in (0,0x100,0x5000,0x5100):test_file(1,0,corrupt=bad)
 for fail in ('open','seek','read','write'):test_file(1,0,fail=fail)
 for i,w in [(1,0),(0,1),(0,0),(1,1),(3,0)]:test_ram(i,w)
 for bad in (0x2e2e8,0x2e874,0x21bf28,0x242aa4,0x21bf98,0x21d240):test_ram(1,0,corrupt=bad)
 for fail in ('open','seek','read','write'):test_ram(1,0,fail=fail)
 print('27 generated-helper simulations passed',flush=True)
