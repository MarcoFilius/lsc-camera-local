"""Owner-only offline IPB217 candidate preparation. No device or network I/O.
Only redacted status is written to the report. Never print DB/key/credentials.
Do not use the generated files as an SD installation or raw flash image.
"""
import argparse, base64, getpass, hashlib, json, os, re, struct, sys, zlib
from pathlib import Path
try:
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
except ImportError:
    Cipher = None

GEOMETRY = ((0,0x10000,'SPL'),(1,0x1000,'ENV'),(2,0x1000,'ENVBK'),(3,0x10000,'DTB'),(4,0x24b000,'KERNEL'),(5,0xc8000,'ROOTFS'),(6,0x4000,'FACTORY'),(7,0x20000,'PARAM'),(8,0x10000,'CONFIG'),(9,0x20000,'USR_CONFIG'),(10,0x44f000,'APP2'),(11,0x28000,'FASTSYS'))
BLOCK=0x4000; BACKUP=0x5000; MAGIC=(0xaaaaaaaa,0xbbbbbbbb,0xcccccccc,0xdddddddd,BLOCK)
DB_SIZE=30560
DB_NAMES=('tuya_user.db','tuya_user.db_bak')
FINGERPRINT='3a736af8256e81b7fe5b1cb58d2a5bdd52b149c72e13316f49ed184982627a52'
class Refused(Exception): pass

def require(ok,stage):
    if not ok: raise Refused(stage)

def u32(d,o): return struct.unpack_from('<I',d,o)[0]
def crc(d): return zlib.crc32(d)&0xffffffff

def checked_file(p,n):
    require(p.is_file() and not p.is_symlink() and p.stat().st_size==n,'BACKUP_FILE_SIZE_OR_TYPE_REFUSED')
    b=p.read_bytes();require(len(b)==n,'BACKUP_FILE_READ_LENGTH_REFUSED');return b

def derive_key(raw):
    require(len(raw)==16,'KEY_SIZE_REFUSED');s=raw[8:]+raw[:8]
    return b''.join(s[i:i+2][::-1] for i in range(0,16,2))

def json_object(text):
    def pairs(xs):
        d={}
        for k,v in xs:
            require(k not in d,'DUPLICATE_JSON_FIELD_REFUSED');d[k]=v
        return d
    try: obj=json.loads(text,object_pairs_hook=pairs)
    except (UnicodeError,ValueError): raise Refused('WSM_JSON_REFUSED') from None
    require(type(obj) is dict,'WSM_JSON_TYPE_REFUSED');return obj

def inspect_db(d,key):
    require(len(d)==DB_SIZE,'DB_SIZE_REFUSED')
    require((u32(d,4),u32(d,12),u32(d,16),u32(d,20))==(2,0x701c,0x55aa55aa,512),'DB_HEADER_FORMAT_REFUSED')
    count=u32(d,24);end=28+56*count;table_end=32+56*count
    require(0<count<=64 and table_end<=len(d),'DB_RECORD_COUNT_REFUSED')
    require(crc(d[4:end])==u32(d,0),'DB_HEADER_CRC_REFUSED')
    entries=[];targets=[]
    for o in range(32,table_end,56):
        name=d[o:o+36].split(b'\0',1)[0]
        cap,ptr,n,checksum,valid=struct.unpack_from('<5I',d,o+36)
        if name==b'gw_wsm':targets.append((o,cap,ptr,n,checksum,valid))
        if valid==1:
            require(0<n<=cap and table_end<=ptr<=len(d) and cap<=len(d)-ptr,'DB_ACTIVE_ENTRY_BOUNDS_REFUSED')
            entries.append((o,ptr,ptr+cap))
    require(len(targets)==1,'WSM_ENTRY_COUNT_REFUSED')
    o,cap,ptr,n,checksum,valid=targets[0]
    require(valid==1 and 0<n<=cap and n%16==0 and table_end<=ptr<=len(d) and cap<=len(d)-ptr,'WSM_ENTRY_BOUNDS_REFUSED')
    require(all(i==o or hi<=ptr or lo>=ptr+cap for i,lo,hi in entries),'WSM_RECORD_OVERLAP_REFUSED')
    payload=d[ptr:ptr+n];require(crc(payload)==checksum,'WSM_CIPHERTEXT_CRC_REFUSED')
    cipher=Cipher(algorithms.AES(derive_key(key)),modes.ECB())
    dec=cipher.decryptor();plain=dec.update(payload)+dec.finalize()
    pad=plain[-1];require(1<=pad<=16 and plain[-pad:]==bytes([pad])*pad,'WSM_DECRYPT_PADDING_REFUSED')
    text=plain[:-pad];obj=json_object(text)
    return obj,text,(o,cap,ptr,n,end)

def verify_factory(obj):
    for k,v in [('nc_tp',2),('md',0),('stat',0),('wfb64',1)]:
        require(type(obj.get(k)) is int and obj[k]==v,'FACTORY_'+k.upper()+'_REFUSED')
    for k in ('is_auto_recover','is_auto_connect'):
        require(obj.get(k) is False,'FACTORY_'+k.upper()+'_REFUSED')
    for k in ('ssid','passwd'):
        require(k in obj and (obj[k] is None or obj[k]==''),'FACTORY_'+k.upper()+'_NOT_EMPTY')

def check_creds(ssid,password):
    require(1<=len(ssid)<=32 and 8<=len(password)<=63,'WLAN_LENGTH_REFUSED')
    require(all(32<=ord(c)<=126 for c in ssid+password),'WLAN_NONPRINTABLE_OR_NONASCII_REFUSED')
    return ssid.encode('ascii'),password.encode('ascii')

def db_candidate(d,key,ssid,password):
    prior,text,(o,cap,ptr,n,end)=inspect_db(d,key);verify_factory(prior)
    expected=dict(prior)
    for field,value in [('ssid',ssid),('passwd',password)]:
        val=base64.b64encode(value);expected[field]=val.decode('ascii')
        text,matched=re.subn(rb'("'+field.encode()+rb'"\s*:\s*)(null|"")(?=\s*[,}])',lambda m:m.group(1)+b'"'+val+b'"',text)
        require(matched==1,'WSM_CREDENTIAL_SERIALIZATION_REFUSED')
    text,matched=re.subn(rb'("nc_tp"\s*:\s*)2(?=\s*[,}])',lambda m:m.group(1)+b'6',text)
    require(matched==1,'WSM_POLICY_SERIALIZATION_REFUSED');expected['nc_tp']=6
    require(json_object(text)==expected,'WSM_JSON_ALLOWED_FIELDS_REFUSED')
    pad=16-len(text)%16;enc=Cipher(algorithms.AES(derive_key(key)),modes.ECB()).encryptor();new=enc.update(text+bytes([pad])*pad)+enc.finalize()
    require(len(new)<=cap,'WSM_CANDIDATE_CAPACITY_REFUSED')
    counter=u32(d,8);require(counter<0xffffffff,'DB_WRITE_COUNTER_OVERFLOW_REFUSED')
    r=bytearray(d);r[ptr:ptr+len(new)]=new;struct.pack_into('<II',r,o+44,len(new),crc(new));struct.pack_into('<I',r,8,counter+1);struct.pack_into('<I',r,0,crc(r[4:end]))
    allow=((0,4),(8,12),(o+44,o+52),(ptr,ptr+len(new)))
    require(len(r)==len(d) and all(a==b or any(lo<=i<hi for lo,hi in allow) for i,(a,b) in enumerate(zip(d,r))),'WSM_BINARY_DELTA_REFUSED')
    observed,_,_=inspect_db(bytes(r),key)
    require(observed==expected and base64.b64decode(observed['ssid'],validate=True)==ssid and base64.b64decode(observed['passwd'],validate=True)==password,'WSM_CANDIDATE_READBACK_REFUSED')
    return bytes(r),len(new),cap

def inspect_param(d):
    require(len(d)==0x20000,'PARAM_SIZE_REFUSED')
    for base in (0,BACKUP):
        r=d[base:base+BLOCK];require(struct.unpack_from('<5I',r)==MAGIC,'PARAM_MAGIC_REFUSED')
        require(crc(r[24:])==u32(r,20),'PARAM_CRC_REFUSED')
        require(r[0x401]==0 and r[0x481]==0,'PARAM_FACTORY_WLAN_NOT_EMPTY')

def param_candidate(d,ssid,password):
    inspect_param(d);r=bytearray(d)
    r[0x401:0x481]=ssid.ljust(128,b'\0');r[0x481:0x501]=password.ljust(128,b'\0');struct.pack_into('<I',r,20,crc(r[24:BLOCK]))
    allow=((20,24),(0x401,0x501))
    require(len(r)==len(d) and all(a==b or any(lo<=i<hi for lo,hi in allow) for i,(a,b) in enumerate(zip(d,r))),'PARAM_BINARY_DELTA_REFUSED')
    require(crc(r[24:BLOCK])==u32(r,20) and r[0x401:0x481].split(b'\0',1)[0]==ssid and r[0x481:0x501].split(b'\0',1)[0]==password and r[BACKUP:BACKUP+BLOCK]==d[BACKUP:BACKUP+BLOCK],'PARAM_EXPECTED_READBACK_REFUSED')
    return bytes(r)

def private_write(p,b):
    with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(b);f.flush();os.fsync(f.fileno())

def main():
    ap=argparse.ArgumentParser(description='Offline IPB217 read-only validation and candidate preparation; no device access.')
    ap.add_argument('backup',type=Path);ap.add_argument('--validate-only',action='store_true');args=ap.parse_args()
    backup=args.backup.resolve();report=backup.parent/'ipb217-dryrun-status.txt';lines=['IPB217 CLOUDLESS PRIVATE OFFLINE DRY-RUN v0.2']
    def log(s):lines.append(s);print(s)
    try:
        require(Cipher is not None,'PYTHON_CRYPTOGRAPHY_REQUIRED')
        require((backup/'backup.complete').is_file(),'BACKUP_COMPLETE_MARKER_MISSING')
        for n,size,name in GEOMETRY:
            p=backup/f'mtd{n}_{name}.bin';require(p.is_file() and not p.is_symlink() and p.stat().st_size==size,'PARTITION_BACKUP_INCOMPLETE')
        log('FULL_PARTITION_BACKUP_LENGTHS_VALID=1')
        # The exact private executable was verified separately; the backup is intentionally not parsed for identity or secrets.
        param=checked_file(backup/'mtd7_PARAM.bin',0x20000);inspect_param(param);log('PARAM_BOTH_RECORDS_CRC_AND_EMPTY_WLAN_VALID=1')
        key=checked_file(backup/'tuya_enckey.db',16);log('DEVICE_LOCAL_KEY_FORMAT_VALID=1')
        originals={name:checked_file(backup/name,DB_SIZE) for name in DB_NAMES};observed=[]
        for name,d in originals.items():
            obj,_,_=inspect_db(d,key);verify_factory(obj);observed.append(obj)
            log(name+': HEADER_ENTRY_CRC_DECRYPT_JSON_FACTORY_STATE_VALID=1')
        require(observed[0]==observed[1],'SDK_WSM_COPIES_DIFFER_REFUSED');log('SDK_WSM_COPIES_EQUAL=1');log('FACTORY_NC_TYPE=2 MODE=0 STATUS=0 WLAN_EMPTY=1')
        if args.validate_only:log('VALIDATION_ONLY_COMPLETE');return 0
        require(sys.stdin.isatty(),'INTERACTIVE_TERMINAL_REQUIRED')
        dest=backup.parent/'ipb217-dryrun-private';require(not dest.exists(),'DRYRUN_OUTPUT_EXISTS_REFUSED')
        print('Enter the intended 2.4 GHz WPA2 test network. Do not send these values to chat.')
        ssid,password=check_creds(input('Wi-Fi SSID: '),getpass.getpass('Wi-Fi password: '))
        db_results={}
        for name,d in originals.items():
            b,n,cap=db_candidate(d,key,ssid,password);db_results[name]=b;log(name+': CANDIDATE_CRC_DECRYPT_AND_ALLOWED_DELTA_VALID=1');log(f'{name}: CANDIDATE_CIPHERTEXT_FITS={int(n<=cap)}')
        p=param_candidate(param,ssid,password);log('PARAM_PRIMARY_NATIVE_SAVE_REFERENCE_VALID=1')
        # Candidate files are PC-only private comparison data, never an installer.
        dest.mkdir(mode=0o700)
        private_write(dest/'PARAM-primary-expected.bin',p)
        for name,b in db_results.items():private_write(dest/(name+'.candidate'),b)
        private_write(dest/'NOT_AN_INSTALLER.txt',b'PRIVATE OFFLINE CANDIDATES. Do not copy to an SD card or write to flash. Await explicit approved device-specific commit design.\n')
        log('CANDIDATE_NC_TYPE=6 MODE=0 STATUS=0');log('ONLY_WLAN_FIELDS_AND_NATIVE_POLICY_CHANGED=1');log('DRY_RUN_COMPLETE');return 0
    except Refused as e:
        log('REFUSED='+str(e));return 1
    except (OSError,ValueError,TypeError,KeyError,struct.error):
        log('REFUSED=LOCAL_IO_OR_FORMAT_ERROR');return 1
    except (KeyboardInterrupt,EOFError):
        log('REFUSED=CANCELLED');return 1
    finally:
        try:report.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        except OSError:print('STATUS_REPORT_WRITE_FAILED')

if __name__=='__main__':raise SystemExit(main())
