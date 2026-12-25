"""Pure local synthetic testing; optional original backup is read only."""
from pathlib import Path
import sys,struct,zlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'PC'))
from prepare_dryrun import *
from build_sdk_db_dynamic import build_dynamic
from build_sdk_db_commit import build_commit
from build_ram_match import build_match
from ram_fields import LIVE
from simulate import simulate

def synthetic():
    # Fake device key and synthetic records, reproducing the observed layout.
    key=bytes(range(16));d=bytearray(DB_SIZE)
    struct.pack_into('<7I',d,0,0,2,14,0x701c,0x55aa55aa,512,5)
    obj={'nc_tp':2,'md':0,'stat':0,'wfb64':1,'is_auto_recover':False,'is_auto_connect':False,'ssid':None,'passwd':None,'test_padding':''}
    t=json.dumps(obj,separators=(',',':')).encode()
    obj['test_padding']='x'*(188-len(t))
    t=json.dumps(obj,separators=(',',':')).encode();assert len(t)==188
    enc=Cipher(algorithms.AES(derive_key(key)),modes.ECB()).encryptor();payload=enc.update(t+b'\x04'*4)+enc.finalize()
    for i,(name,cap,ptr) in enumerate([(b'fake1',100,0x500),(b'fake2',100,0x600),(b'gw_wsm',260,0x71d4),(b'fake3',100,0x700),(b'fake4',100,0x800)]):
        pos=32+56*i;d[pos:pos+len(name)]=name
        data=payload if name==b'gw_wsm' else b'0123456789abcdef'
        d[ptr:ptr+len(data)]=data;struct.pack_into('<5I',d,pos+36,cap,ptr,len(data),crc(data),1)
    struct.pack_into('<I',d,0,crc(d[4:308]));return bytes(d),key

def exercise(db,key,full=True):
    creds=(b'TestAP',b'TestPassword')
    new,n,_=db_candidate(db,key,*creds)
    patches=[(0,db[:12],new[:12]),(0xbc,db[0xbc:0xc4],new[0xbc:0xc4]),(0x71d4,db[0x71d4:0x71d4+n],new[0x71d4:0x71d4+n])]
    dynamic=build_dynamic(db,patches)
    def dry(live,expected,rc):
        actual=bytearray(live)
        status,writes=simulate(dynamic,[],{'/tmp/ipb217_sdk_v04/dry.bin':actual})
        assert status==rc,(status,rc)
        if rc==0:assert bytes(actual)==expected and writes==[(0,12),(0xbc,8),(0x71d4,n)]
        else:assert not writes and bytes(actual)==live
    f=bytearray(db);struct.pack_into('<I',f,8,66);struct.pack_into('<I',f,0,crc(f[4:308]));f=bytes(f)
    changed,_,_=db_candidate(f,key,*creds)
    dry(db,new,0);dry(f,changed,0)
    corrupt=bytearray(db);corrupt[0x71d4]^=1;dry(corrupt,None,12)
    corrupt=bytearray(db);corrupt[0]^=1;dry(corrupt,None,16)
    corrupt=bytearray(db);corrupt[32+40]^=1;dry(corrupt,None,17)
    for name in DB_NAMES:
        b=build_commit(db,patches,name)
        def case(orig,live,predicted,rc,fail=None):
            actual=bytearray(live)
            files={'/tmp/usr_config/'+name:actual,'/tmp/ipb217_sdk_v04/original_'+name:bytearray(orig),'/tmp/ipb217_sdk_v04/candidate_'+name:bytearray(predicted)}
            status,writes=simulate(b,[],files,fail)
            assert status==rc,(status,rc)
            if rc==0:assert bytes(actual)==predicted and writes==[(0x71d4,n),(0xbc,8),(0,12)]
            if rc in (12,16,17,18,10,13):assert not writes and bytes(actual)==live
            assert bytes(files['/tmp/ipb217_sdk_v04/original_'+name])==orig
            assert bytes(files['/tmp/ipb217_sdk_v04/candidate_'+name])==predicted
        case(db,db,new,0);case(f,f,changed,0)
        if full:
            case(db,f,new,18);case(db,db,changed,18)
            corrupt=bytearray(db);corrupt[0]^=1;case(corrupt,corrupt,new,16)
            corrupt=bytearray(db);corrupt[0x71d4]^=1;case(corrupt,corrupt,new,12)
            for fail,rc in (('open',10),('seek',13),('read',13),('write',14),('sync',19),('sync2',19)):case(db,db,new,rc,fail)

if __name__=='__main__':
    exercise(*synthetic())
    p=bytearray(LIVE+256);p[LIVE:]=b'TestAP'.ljust(128,b'\0')+b'TestPassword'.ljust(128,b'\0')
    h=build_match();file={'/proc/42/mem':p}
    assert simulate(h,['/proc/42/mem','TestAP','TestPassword'],file)==(0,[])
    assert simulate(h,['/proc/42/mem','TestAP','WrongPassword'],file)==(12,[])
    assert simulate(h,['/proc/42/mem','TestAP','short'],file)==(2,[])
    assert simulate(h,['/proc/42/mem','TestAP','TestPassword'],file,'read')==(13,[])
    print('Synthetic: 33 helper test cases passed.')
    if len(sys.argv)>1:
        root=Path(sys.argv[1]);exercise((root/'tuya_user.db').read_bytes(),(root/'tuya_enckey.db').read_bytes(),False)
        print('Actual reference: 9 read-only simulator test cases passed with fictional credentials.')
