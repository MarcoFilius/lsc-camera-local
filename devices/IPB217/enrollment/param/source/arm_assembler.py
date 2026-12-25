"""Read-only probe build dependency: ARMv5 ELF emitter derived from the owner's MIT-licensed source.
Only the generic assembler is retained.
"""
import struct
BASE,ENTRY=0x10000,0x10080
EQ,NE,MI,HI,AL=0,1,4,8,14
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

