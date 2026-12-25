"""Portable offline regression using wholly invented database, WLAN and key.

No actual SDK data, device encryption key, filesystem write or device access.
Reuses the original candidate builders and mocked ARM helper simulators.
The synthetic geometry is the old IPC271 geometry, not an IPB217 claim.
"""
import base64,json,struct,zlib
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from build_sdk_db_dryrun import candidate,derive_key,build_patch,RAMFILE
from build_sdk_direct_transition import transition
from build_sdk_db_dynamic import build_dynamic
from build_sdk_db_commit import build_commit
from test_led_setting_helpers import simulate as simulate_ram
from test_sdk_db_commit import simulate as simulate_commit

# Deliberately public synthetic key and fake credentials, unrelated to user.
KEY=bytes(range(16))
CREDS=("Synthetic lab WLAN","Example-only-passphrase")
def encode(obj):
    s=json.dumps(obj,separators=(',',':')).encode()
    pad=16-len(s)%16
    enc=Cipher(algorithms.AES(derive_key(KEY)),modes.ECB()).encryptor()
    return enc.update(s+bytes([pad])*pad)+enc.finalize()
def decode(db):
    n=struct.unpack_from('<I',db,0xbc)[0]
    raw=db[0x71d4:0x71d4+n]
    dec=Cipher(algorithms.AES(derive_key(KEY)),modes.ECB()).decryptor()
    s=dec.update(raw)+dec.finalize()
    assert 1<=s[-1]<=16 and s[-s[-1]:]==bytes([s[-1]])*s[-1]
    return json.loads(s[:-s[-1]])
def fixture():
    # Build unrelated fake records and one factory/unbound gw_wsm.
    # Pad the invented object so populated record length matches 224.
    obj=dict(nc_tp=2,md=0,stat=0,ssid=None,passwd=None,wfb64=1,is_auto_recover=False,is_auto_connect=False,synthetic_padding='')
    populated=dict(obj,ssid=base64.b64encode(CREDS[0].encode()).decode(),passwd=base64.b64encode(CREDS[1].encode()).decode())
    n=len(json.dumps(populated,separators=(',',':')).encode())
    assert n<=218
    obj['synthetic_padding']='x'*(218-n)
    d=bytearray(0x8000)
    struct.pack_into('<6I',d,4,2,1,0x701c,0x55aa55aa,512,4)
    records=[(32,b'synthetic_record',0x7000,64,b'fictional'),(88,b'gw_bi',0x7040,64,b'fictional'),(144,b'gw_wsm',0x71d4,260,encode(obj)),(200,b'fixture_end',0x7080,64,b'fictional')]
    for off,key,ptr,cap,payload in records:
        d[off:off+len(key)]=key
        struct.pack_into('<5I',d,off+36,cap,ptr,len(payload),zlib.crc32(payload),1)
        d[ptr:ptr+len(payload)]=payload
    struct.pack_into('<I',d,0,zlib.crc32(d[4:4+24+56*4]))
    return bytes(d)
def check():
    orig=fixture()
    populated,cp=candidate(orig,KEY,CREDS)
    assert decode(orig)['ssid'] is None
    assert decode(populated)['nc_tp']==2
    assert struct.unpack_from('<I',populated,0xbc)[0]==224
    final,patches=transition(populated,KEY,CREDS)
    assert decode(final)==dict(decode(populated),nc_tp=6)
    p=RAMFILE[:-1].decode()
    for before,after,helper in ((orig,populated,build_patch(len(orig),cp)),(populated,final,build_dynamic(populated,patches))):
        f=bytearray(before)
        rc,writes=simulate_ram(helper,[],{p:f})
        assert rc==0 and writes and bytes(f)==after
        f=bytearray(before);f[0]^=1
        snapshot=bytes(f);rc,writes=simulate_ram(helper,[],{p:f})
        assert rc!=0 and not writes and bytes(f)==snapshot
    for target in ('tuya_user.db_bak','tuya_user.db'):
        prefix='/tmp/ipc271_sdk_commit/'
        live='/tmp/usr_config/'+target
        def fake_files(predicted):
            return {live:bytearray(populated),prefix+'original_'+target:bytearray(populated),prefix+'candidate_'+target:bytearray(predicted)}
        b=build_commit(populated,patches,target)
        files=fake_files(final)
        rc,writes=simulate_commit(b,[],files)
        assert rc==0 and bytes(files[live])==final
        assert writes==[(0x71d4,224),(0xbc,8),(0,12)]
        files=fake_files(populated)
        rc,writes=simulate_commit(b,[],files)
        assert rc==18 and not writes and bytes(files[live])==populated
    print('PASS: entirely synthetic credential candidate, direct-mode candidate, mocked ARM dry-run and backup/primary commit; damaged/incorrect reference refusal.')
if __name__=='__main__':check()
