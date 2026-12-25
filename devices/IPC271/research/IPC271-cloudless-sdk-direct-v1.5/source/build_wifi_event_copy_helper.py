"""Generate a fixed ARMv5 EABI helper that prepares only the temporary Wi-Fi-success iot copy.
No CLI address, path or value arguments. It checks the original five words,
writes the fixed CLI and optional ACK recognition changes, and verifies readback.
Firmware is not included. Shell verifies full copy hash before and after.
"""
from pathlib import Path
import struct,hashlib
BASE=0x10000
ENTRY=0x10080
OFFSET=82000
PATH=b'/tmp/ipc271_wifi_event_trial/iot\0'
OLD=(0xeb05eb2d,0xe3a02001,0xe28d1008,0xe5cd0008,0xe3a00040)
NEW=(3818913808, 3942696897, 3925868740, 3855417352, 3818913856)
ACK_OFFSET=77640
ACK_OLD=(0xe3530040,)
ACK_NEW=(0xe3530030,)
def build():
    words=[];labels={};branches=[];literals=[]
    def emit(w):words.append(w)
    def mark(n):labels[n]=len(words)
    def mov(rd,n):assert 0<=n<256;emit(0xe3a00000|rd<<12|n)
    def reg(rd,rs):emit(0xe1a00000|rd<<12|rs)
    def cmp(rn,n):emit(0xe3500000|rn<<16|n)
    def cmpr(rn,rs):emit(0xe1500000|rn<<16|rs)
    def ldr(rd,rn,off=0):emit(0xe5900000|rn<<16|rd<<12|off)
    def store(rd,rn,off=0):emit(0xe5800000|rn<<16|rd<<12|off)
    def lit(rd,n):literals.append((len(words),rd,n));emit(0)
    def b(n,cond=14):branches.append((len(words),n,cond));emit(0)
    def svc(n):mov(7,n);emit(0xef000000)
    def exit_(n):mov(0,n);svc(1)
    def seek(offset):
        reg(0,4);lit(1,offset);mov(2,0);svc(19)
        lit(1,offset);cmpr(0,1);b('io',1)
    def read_check(offset,expected,fail):
        seek(offset);reg(0,4);reg(1,13);mov(2,len(expected)*4);svc(3)
        cmp(0,len(expected)*4);b('io',1)
        for i,v in enumerate(expected):
            ldr(0,13,i*4);lit(1,v);cmpr(0,1);b(fail,1)
    def write_fixed(offset,words):
        seek(offset)
        for i,v in enumerate(words):lit(0,v);store(0,13,i*4)
        reg(0,4);reg(1,13);mov(2,len(words)*4);svc(4);cmp(0,len(words)*4);b('write',1)
    ldr(0,13);cmp(0,1);b('badargs',1)
    lit(0,'PATH');mov(1,2);mov(2,0);svc(5)
    cmp(0,0);b('open_fail',4);reg(4,0)
    emit(0xe24dd018) # 24-byte local stack frame
    # Both original signatures must match before the first write.
    read_check(OFFSET,OLD,'signature')
    read_check(ACK_OFFSET,ACK_OLD,'signature')
    write_fixed(OFFSET,NEW)
    write_fixed(ACK_OFFSET,ACK_NEW)
    read_check(OFFSET,NEW,'verify')
    read_check(ACK_OFFSET,ACK_NEW,'verify')
    mov(5,0);b('close')
    for n,rc in (('signature',11),('io',13),('write',14),('verify',15)):
        mark(n);mov(5,rc);b('close')
    mark('close');reg(0,4);svc(6);reg(0,5);svc(1)
    mark('badargs');exit_(2)
    mark('open_fail');exit_(10)
    for idx,n,cond in branches:
        words[idx]=(cond<<28)|0xa000000|((labels[n]-idx-2)&0xffffff)
    pool={}
    for idx,rd,v in literals:
        if v not in pool:pool[v]=len(words);words.append(0 if v=='PATH' else v)
        delta=(pool[v]-idx-2)*4
        assert 0<=delta<4096
        words[idx]=0xe59f0000|rd<<12|delta
    words[pool['PATH']]=ENTRY+len(words)*4
    code=struct.pack('<%dI'%len(words),*words)+PATH
    size=ENTRY-BASE+len(code)
    eh=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01'+b'\0'*9,2,40,1,ENTRY,52,0,0x05000000,52,32,2,0,0,0)
    ph=struct.pack('<8I',1,0,BASE,BASE,size,size,5,4096)+struct.pack('<8I',0x6474e551,0,0,0,0,0,6,16)
    return (eh+ph).ljust(ENTRY-BASE,b'\0')+code
if __name__=='__main__':
    dest=Path(__file__).resolve().parent.parent/'SD/provision_probe/ipc271_wifi_event_copy_arm'
    data=build();dest.write_bytes(data);dest.chmod(0o755)
    print(hashlib.md5(data).hexdigest())
