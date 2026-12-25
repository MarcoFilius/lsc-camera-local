from pathlib import Path
import struct,zlib,hashlib,collections
P=Path('ipc271_post_enrollment_private')
def crc(data):return zlib.crc32(data,0xffffffff)^0xffffffff
def reconstruct(b):
 ds={};ins=collections.defaultdict(list);errors=[]
 for block in range(0,len(b),4096):
  o=block
  while o+12<=block+4096:
   m,t,n,h=struct.unpack_from('<HHII',b,o)
   if m==0xffff:break
   if m!=0x1985 or n<12 or o+n>block+4096:raise ValueError((o,m,t,n))
   if t in (0xe001,0xe002):
    assert crc(b[o:o+8])==h,(hex(o),'hdr')
   if t==0xe001:
    parent,version,ino,mtime,nsize,typ=struct.unpack_from('<IIIIBB',b,o+12)
    nc,namc=struct.unpack_from('<II',b,o+32)
    nm=b[o+40:o+40+nsize]
    assert crc(b[o:o+32])==nc and crc(nm)==namc,(hex(o),'dirent')
    key=(parent,nm)
    if key not in ds or ds[key][0]<version:ds[key]=(version,ino)
   if t==0xe002:
    ino,version,mode=struct.unpack_from('<III',b,o+12)
    isize=struct.unpack_from('<I',b,o+28)[0]
    offset,csize,dsize=struct.unpack_from('<III',b,o+44)
    comp=b[o+56];dc,nc=struct.unpack_from('<II',b,o+60)
    data=b[o+68:o+68+csize]
    assert crc(b[o:o+60])==nc and crc(data)==dc,(hex(o),'inode')
    if comp==0:raw=data
    elif comp==1:raw=bytes(dsize)
    elif comp==6:raw=zlib.decompress(data)
    else:raise ValueError(('compression',comp))
    assert len(raw)==dsize
    ins[ino].append((version,isize,offset,raw))
   o+=(n+3)&~3
 files={}
 for (parent,name),(version,ino) in ds.items():
  if not ino:continue
  assert parent==1
  data=bytearray()
  for ver,isize,off,raw in sorted(ins[ino]):
   if len(data)<isize:data.extend(bytes(isize-len(data)))
   elif len(data)>isize:del data[isize:]
   if raw and off<isize:data[off:min(off+len(raw),isize)]=raw[:max(0,isize-off)]
  files[name.decode()]=bytes(data)
 return files
if __name__=='__main__':
 for part in ('mtd8_CONFIG','mtd9_USR_CONFIG'):
  a=reconstruct((P/('before_'+part+'.bin')).read_bytes())
  b=reconstruct((P/(part+'.bin')).read_bytes())
  print(part)
  for n in sorted(set(a)|set(b)):
   x,y=a.get(n),b.get(n)
   if x is None:s='ADDED'
   elif y is None:s='REMOVED'
   elif x==y:s='IDENTICAL'
   else:s='CHANGED'
   print(n, len(x) if x is not None else '-', len(y) if y is not None else '-',s)
