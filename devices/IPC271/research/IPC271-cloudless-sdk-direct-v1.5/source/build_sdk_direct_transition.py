"""One-field native Wi-Fi direct-connection method candidate.
Only nc_tp changes from 2 to 6. Input is v1.3 committed WLAN record."""
import json,re,struct,zlib
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from build_sdk_db_dryrun import derive_key,candidate
def committed_fixture(db,key,root):
 creds=(root/'IPC271-cloudless-wifi-v1.0/SD/ipc271_wifi.txt').read_text().splitlines()[:2]
 return candidate(db,key,creds)[0]
def transition(original,key,creds=None):
 d=bytes(original);o=d.find(b'gw_wsm\0')
 assert o==0x90 and d.count(b'gw_wsm\0')==1
 count=struct.unpack_from('<I',d,24)[0];header_len=24+56*count
 assert struct.unpack_from('<I',d,4)[0]==2
 assert (o-32)%56==0 and o+56<=4+header_len
 assert zlib.crc32(d[4:4+header_len])==struct.unpack_from('<I',d,0)[0]
 cap,ptr,length,crc,valid=struct.unpack_from('<5I',d,o+36)
 assert (cap,ptr,length,valid)==(260,0x71d4,224,1)
 old=d[ptr:ptr+length];assert zlib.crc32(old)==crc
 cipher=Cipher(algorithms.AES(derive_key(key)),modes.ECB())
 dec=cipher.decryptor();plain=dec.update(old)+dec.finalize()
 pad=plain[-1];assert 1<=pad<=16 and plain[-pad:]==bytes([pad])*pad
 old_text=plain[:-pad];old_obj=json.loads(old_text)
 assert old_obj['nc_tp']==2 and old_obj['md']==old_obj['stat']==0
 assert old_obj['is_auto_recover'] is False and old_obj['is_auto_connect'] is False
 assert old_obj['ssid'] and old_obj['passwd'] and old_obj['wfb64']==1
 # Exactly one JSON field changes; preserve original serialization.
 text,n=re.subn(rb'("nc_tp"\s*:\s*)2(?=\s*[,}])',lambda m:m.group(1)+b'6',old_text)
 assert n==1 and len(text)==len(old_text)
 new_obj=json.loads(text);expected=dict(old_obj);expected['nc_tp']=6
 assert new_obj==expected
 enc=cipher.encryptor();new=enc.update(text+bytes([pad])*pad)+enc.finalize()
 assert len(new)==len(old)==224
 result=bytearray(d);result[ptr:ptr+length]=new
 struct.pack_into('<II',result,o+44,len(new),zlib.crc32(new))
 struct.pack_into('<I',result,8,struct.unpack_from('<I',d,8)[0]+1)
 struct.pack_into('<I',result,0,zlib.crc32(result[4:4+header_len]))
 patches=[(0,d[:12],bytes(result[:12])),(o+44,d[o+44:o+52],bytes(result[o+44:o+52])),(ptr,old,new)]
 assert all(d[i]==result[i] or any(off<=i<off+len(n) for off,old,n in patches) for i in range(len(d)))
 assert zlib.crc32(result[4:4+header_len])==struct.unpack_from('<I',result,0)[0]
 assert zlib.crc32(result[ptr:ptr+length])==struct.unpack_from('<I',result,o+48)[0]
 return bytes(result),patches
