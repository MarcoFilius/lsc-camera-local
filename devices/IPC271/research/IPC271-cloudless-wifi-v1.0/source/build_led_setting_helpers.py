"""Generate ARMv5 EABI helpers. The file helper modifies only a fixed
temporary regular file as a predicted readback; it never opens flash.
The RAM helper changes one native indicator byte, after signature and
state checks. The stock param CLI performs the actual setting save.
"""
from pathlib import Path
import struct,hashlib
BASE,ENTRY=0x10000,0x10080
EQ,NE,MI,HI,AL=0,1,4,8,14
EXPECTED=b'/tmp/ipc271_led_param_trial/expected.bin\0'
SIZE=0x20000; BLOCK=0x4000; BACKUP=0x5000; LED=0xc09
PARAM=0x24361c; LIVE_LED=PARAM+LED

class Asm:
 def __init__(self): self.words=[];self.labels={};self.br=[];self.lits=[]
 def e(self,w):self.words.append(w)
 def label(self,n):assert n not in self.labels;self.labels[n]=len(self.words)
 def imm(self,n):
  for r in range(16):
   v=((n<<(2*r))|(n>>(32-2*r)))&0xffffffff if r else n
   if v<256:return r<<8|v
  raise ValueError(hex(n))
 def dp(self,op,d,n,v,reg=False,s=False,c=AL):
  self.e(c<<28|int(not reg)<<25|op<<21|int(s)<<20|n<<16|d<<12|(v if reg else self.imm(v)))
 def mov(self,d,v): self.dp(13,d,0,v)
 def reg(self,d,v): self.dp(13,d,0,v,True)
 def cmp(self,n,v,reg=False):self.dp(10,0,n,v,reg,True)
 def add(self,d,n,v):self.dp(4,d,n,v)
 def sub(self,d,n,v):self.dp(2,d,n,v)
 def ldr(self,d,n,o=0,byte=False):self.e(0xe5900000|int(byte)<<22|n<<16|d<<12|o)
 def str(self,d,n,o=0,byte=False):self.e(0xe5800000|int(byte)<<22|n<<16|d<<12|o)
 def lit(self,d,v):self.lits.append((len(self.words),d,v));self.e(0)
 def b(self,n,c=AL,link=False):self.br.append((len(self.words),n,c,link));self.e(0)
 def svc(self,n):self.mov(7,n);self.e(0xef000000)
 def exit(self,n):self.mov(0,n);self.svc(1)
 def ret(self):self.e(0xe12fff1e)
 def finish(self,strings=()):
  for i,l,c,link in self.br:self.words[i]=c<<28|0xa000000|int(link)<<24|((self.labels[l]-i-2)&0xffffff)
  pool={}
  for i,d,v in self.lits:
   if v not in pool:pool[v]=len(self.words);self.words.append(0 if isinstance(v,str) else v)
   delta=(pool[v]-i-2)*4;assert 0<=delta<4096
   self.words[i]=0xe59f0000|d<<12|delta
  extra=b''
  for label,value in strings:
   self.words[pool[label]]=ENTRY+len(self.words)*4+len(extra);extra+=value
  raw=struct.pack('<%dI'%len(self.words),*self.words)+extra
  size=ENTRY-BASE+len(raw)
  eh=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01'+b'\0'*9,2,40,1,ENTRY,52,0,0x05000000,52,32,2,0,0,0)
  ph=struct.pack('<8I',1,0,BASE,BASE,size,size,5,4096)+struct.pack('<8I',0x6474e551,0,0,0,0,0,6,16)
  return (eh+ph).ljust(ENTRY-BASE,b'\0')+raw

def desired(a,argc,reg,index):
 a.ldr(0,13);a.cmp(0,argc);a.b('badargs',NE)
 a.ldr(0,13,index*4);a.ldr(reg,0,byte=True);a.ldr(1,0,1,True);a.cmp(1,0);a.b('badargs',NE)
 a.sub(reg,reg,48);a.cmp(reg,1);a.b('badargs',HI)

def build_file():
 a=Asm()
 desired(a,2,11,2)
 a.lit(0,'file');a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 # Exact regular-file size. No read or write to any MTD node.
 a.reg(0,8);a.mov(1,0);a.mov(2,2);a.svc(19);a.cmp(0,SIZE);a.b('io',NE)
 a.sub(13,13,0x8000);a.reg(9,13);a.add(10,9,BLOCK)
 def seek(n):
  a.reg(0,8);a.mov(1,n);a.mov(2,0);a.svc(19);a.cmp(0,n);a.b('io',NE)
 def read(ptr):
  a.reg(0,8);a.reg(1,ptr);a.mov(2,BLOCK);a.svc(3);a.cmp(0,BLOCK);a.b('io',NE)
 seek(0);read(9);seek(BACKUP);read(10)
 for ptr in (9,10):
  for off,val in ((0,0xaaaaaaaa),(4,0xbbbbbbbb),(8,0xcccccccc),(12,0xdddddddd),(16,BLOCK)):
   a.ldr(0,ptr,off);a.lit(1,val);a.cmp(0,1,True);a.b('invalid',NE)
  a.add(0,ptr,24);a.b('crc',link=True);a.ldr(1,ptr,20);a.cmp(0,1,True);a.b('invalid',NE)
  a.ldr(0,ptr,LED,True);a.cmp(0,1);a.b('invalid',HI)
 a.ldr(0,9,LED,True);a.cmp(0,11,True);a.b('same',EQ)
 a.str(11,9,LED,True);a.add(0,9,24);a.b('crc',link=True);a.str(0,9,20)
 seek(0);a.reg(0,8);a.reg(1,9);a.mov(2,BLOCK);a.svc(4);a.cmp(0,BLOCK);a.b('write',NE)
 a.mov(6,1);a.b('close')
 # Standard reflected CRC32, initial and final XOR all ones.
 a.label('crc');a.lit(1,0x3fe8);a.lit(2,0xffffffff);a.lit(5,0xedb88320)
 a.label('byte');a.ldr(3,0,byte=True);a.add(0,0,1);a.dp(1,2,2,3,True);a.mov(4,8)
 a.label('bit');a.dp(8,0,2,1,s=True);a.e(0xe1a020a2) # mov r2,r2,lsr #1
 a.dp(1,2,2,5,True,c=NE);a.sub(4,4,1);a.cmp(4,0);a.b('bit',NE)
 a.sub(1,1,1);a.cmp(1,0);a.b('byte',NE);a.dp(15,0,0,2,True);a.ret()
 for lab,rc in (('same',0),('io',13),('invalid',12),('write',14)):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish([('file',EXPECTED)])

def build_ram():
 a=Asm();desired(a,3,11,3)
 a.ldr(0,13,8);a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0);a.sub(13,13,8)
 def seek(n):
  a.reg(0,8);a.lit(1,n);a.mov(2,0);a.svc(19);a.lit(1,n);a.cmp(0,1,True);a.b('io',NE)
 def read(n,size):
  seek(n);a.reg(0,8);a.reg(1,13);a.mov(2,size);a.svc(3);a.cmp(0,size);a.b('io',NE);a.ldr(0,13,byte=size==1)
 def check(n,v):
  read(n,4);a.lit(1,v);a.cmp(0,1,True);a.b('invalid',NE)
 for n,v in ((0x2e2e4,0xe59f3010),(0x2e2e8,0xe5d33c09),(0x2e2fc,PARAM),
             (0x2e870,0xe59f3014),(0x2e874,0xe5c32c09),(0x2e88c,PARAM),
             (0x21bf28,0),(0x242aa4,0),(0x21bf98,0),(0x21d240,0)):check(n,v)
 read(LIVE_LED,1);a.cmp(0,1);a.b('invalid',HI);a.cmp(0,11,True);a.b('same',EQ)
 seek(LIVE_LED);a.str(11,13,byte=True);a.reg(0,8);a.reg(1,13);a.mov(2,1);a.svc(4);a.cmp(0,1);a.b('write',NE)
 read(LIVE_LED,1);a.cmp(0,11,True);a.b('verify',NE)
 for lab,rc in (('same',0),('io',13),('invalid',12),('write',14),('verify',15)):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish()

if __name__=='__main__':
 root=Path(__file__).resolve().parent.parent/'SD/provision_probe'
 for name,build in [('ipc271_led_expected_arm',build_file),('ipc271_led_ram_arm',build_ram)]:
  data=build();p=root/name;p.write_bytes(data);p.chmod(0o755)
  print(name,len(data),hashlib.md5(data).hexdigest())
