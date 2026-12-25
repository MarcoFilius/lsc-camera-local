"""Private offline candidate generator and RAM-copy patch helper.
The only write target is a fixed temporary regular file. The build inputs
are the owner's original database, encryption key and proven WLAN file.
No original records/credentials are printed or redistributed.
"""
import base64,hashlib,json,re,struct,zlib
from pathlib import Path
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from build_led_setting_helpers import Asm,EQ,NE,MI
RAMFILE=b'/tmp/ipc271_sdk_db_dryrun/db.bin\0'

def derive_key(raw):
 assert len(raw)==16
 swapped=raw[8:]+raw[:8]
 return b''.join(swapped[i:i+2][::-1] for i in range(0,16,2))

def candidate(original,key_bytes,creds):
 d=bytes(original);o=d.find(b'gw_wsm\0')
 assert o>=0 and d.count(b'gw_wsm\0')==1
 count=struct.unpack_from('<I',d,24)[0];header_len=24+56*count
 assert struct.unpack_from('<I',d,4)[0]==2
 assert (o-32)%56==0 and o+56<=4+header_len
 assert zlib.crc32(d[4:4+header_len])==struct.unpack_from('<I',d,0)[0]
 cap,ptr,length,crc,valid=struct.unpack_from('<5I',d,o+36)
 assert valid==1 and 0<length<=cap and ptr+cap<=len(d)
 old=d[ptr:ptr+length];assert zlib.crc32(old)==crc
 cipher=Cipher(algorithms.AES(derive_key(key_bytes)),modes.ECB())
 dec=cipher.decryptor();plain=dec.update(old)+dec.finalize()
 pad=plain[-1];assert 1<=pad<=16 and plain[-pad:]==bytes([pad])*pad
 old_text=plain[:-pad];old_obj=json.loads(old_text)
 assert old_obj['ssid'] is None and old_obj['passwd'] is None and old_obj['wfb64']==1
 # Preserve exact representation and values of every other field.
 text=old_text
 for k,value in zip(('ssid','passwd'),creds):
  val=base64.b64encode(value.encode())
  text,n=re.subn(rb'("'+k.encode()+rb'"\s*:\s*)null',lambda m:m.group(1)+b'"'+val+b'"',text)
  assert n==1
 new_obj=json.loads(text)
 for k,v in old_obj.items():
  if k not in ('ssid','passwd'):assert new_obj[k]==v
 assert set(new_obj)==set(old_obj) and [base64.b64decode(new_obj[k]).decode() for k in ('ssid','passwd')]==list(creds)
 pad=16-len(text)%16;enc=cipher.encryptor();new=enc.update(text+bytes([pad])*pad)+enc.finalize()
 assert len(new)<=cap and len(new)%16==0
 result=bytearray(d);result[ptr:ptr+len(new)]=new
 struct.pack_into('<II',result,o+44,len(new),zlib.crc32(new))
 struct.pack_into('<I',result,8,struct.unpack_from('<I',d,8)[0]+1)
 struct.pack_into('<I',result,0,zlib.crc32(result[4:4+header_len]))
 patches=[(0,d[:12],bytes(result[:12])),(o+44,d[o+44:o+52],bytes(result[o+44:o+52])),(ptr,d[ptr:ptr+len(new)],new)]
 assert len(result)==len(d)
 assert all(d[i]==result[i] or any(off<=i<off+len(n) for off,old,n in patches) for i in range(len(d)))
 assert zlib.crc32(result[4:4+header_len])==struct.unpack_from('<I',result,0)[0]
 assert zlib.crc32(result[ptr:ptr+len(new)])==struct.unpack_from('<I',result,o+48)[0]
 return bytes(result),patches

def build_patch(size,patches):
 a=Asm();strings=[('file',RAMFILE)]
 a.ldr(0,13);a.cmp(0,1);a.b('badargs',NE)
 a.lit(0,'file');a.mov(1,2);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 a.reg(0,8);a.mov(1,0);a.mov(2,2);a.svc(19);a.lit(1,size);a.cmp(0,1,True);a.b('io',NE)
 a.sub(13,13,256);a.reg(9,13)
 def seek(off):
  a.reg(0,8);a.lit(1,off);a.mov(2,0);a.svc(19);a.lit(1,off);a.cmp(0,1,True);a.b('io',NE)
 for i,(off,old,new) in enumerate(patches):
  assert len(old)==len(new)<=256
  strings.extend([(f'old{i}',old),(f'new{i}',new)])
  seek(off);a.reg(0,8);a.reg(1,9);a.mov(2,len(old));a.svc(3);a.cmp(0,len(old));a.b('io',NE)
  a.reg(0,9);a.lit(1,f'old{i}');a.mov(2,len(old))
  a.label(f'check{i}');a.ldr(3,0,byte=True);a.ldr(4,1,byte=True);a.cmp(3,4,True);a.b('mismatch',NE)
  a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b(f'check{i}',NE)
 for i,(off,old,new) in enumerate(patches):
  seek(off);a.reg(0,8);a.lit(1,f'new{i}');a.mov(2,len(new));a.svc(4);a.cmp(0,len(new));a.b('write',NE)
 a.mov(6,0);a.b('close')
 for lab,rc in (('mismatch',12),('io',13),('write',14)):
  a.label(lab);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish(strings)

if __name__=='__main__':
 # Rebuild only with the owner's local private prerequisites.
 import sys
 root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root))
 from analyze_ipc271_jffs2 import reconstruct
 fs=reconstruct((root/'ipc271_post_enrollment_private/before_mtd9_USR_CONFIG.bin').read_bytes())
 db=fs['tuya_user.db'];key=fs['tuya_enckey.db'];assert db==fs['tuya_user.db_bak']
 creds=(root/'IPC271-cloudless-wifi-v1.0/SD/ipc271_wifi.txt').read_text().splitlines()[:2]
 new,patches=candidate(db,key,creds)
 binary=build_patch(len(db),patches)
 p=Path(__file__).resolve().parents[1]/'SD/provision_probe/ipc271_sdk_db_dryrun_arm';p.write_bytes(binary);p.chmod(0o755)
 # Private fingerprint manifest for the script; no plaintext or key.
 meta={'original':hashlib.md5(db).hexdigest(),'key':hashlib.md5(key).hexdigest(),'predicted':hashlib.md5(new).hexdigest(),'helper':hashlib.md5(binary).hexdigest()}
 (Path(__file__).resolve().parents[1]/'source/dryrun_hashes.json').write_text(json.dumps(meta,indent=2)+'\n')
 print('Offline candidate verified; two WLAN fields only, same record allocation and file size.')
