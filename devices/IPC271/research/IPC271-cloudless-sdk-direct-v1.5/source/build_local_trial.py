"""Generate two constrained ARMv5 EABI executables for the IPC271 local
pairing experiment. Each executable verifies firmware code and live state,
then writes and verifies exactly one aligned 32-bit local mode word.
No command-line address/value, cloud flag write, instruction or flash write.
"""
from pathlib import Path
import struct
import hashlib

BASE, ENTRY = 0x10000, 0x10080
AL, NE, MI = 14, 1, 4
ROOT = Path(__file__).resolve().parent.parent

def build(stage):
    words, labels, branches, literals = [], {}, [], []
    def emit(w): words.append(w)
    def mark(name): labels[name] = len(words)
    def mov(rd, n): assert 0 <= n < 256; emit(0xe3a00000 | rd << 12 | n)
    def reg(rd, rs): emit(0xe1a00000 | rd << 12 | rs)
    def cmp(rn, n): assert 0 <= n < 256; emit(0xe3500000 | rn << 16 | n)
    def cmpr(rn, rs): emit(0xe1500000 | rn << 16 | rs)
    def ldr(rd, rn, off=0): emit(0xe5900000 | rn << 16 | rd << 12 | off)
    def str_(rd, rn): emit(0xe5800000 | rn << 16 | rd << 12)
    def lit(rd, n): literals.append((len(words),rd,n)); emit(0)
    def b(name, cond=AL): branches.append((len(words),name,cond)); emit(0)
    def syscall(n): mov(7,n); emit(0xef000000)
    def exit_(n): mov(0,n); syscall(1)
    def seek(addr):
        reg(0,4); lit(1,addr); mov(2,0); syscall(19)
        lit(1,addr); cmpr(0,1); b('io_error',NE)
    def check(addr, expect, fail):
        seek(addr)
        reg(0,4); reg(1,13); mov(2,4); syscall(3)
        cmp(0,4); b('io_error',NE)
        ldr(0,13); lit(1,expect); cmpr(0,1); b(fail,NE)

    ldr(0,13); cmp(0,2); b('badargs',NE)
    ldr(0,13,8); mov(1,2); mov(2,0); syscall(5)  # O_RDWR, no create
    cmp(0,0); b('open_error',MI); reg(4,0)
    emit(0xe24dd008)  # sub sp,sp,#8
    # Signature of the native QR stop routine and the local AP-start store.
    for a,v in ((0x140d0,0xe59f3010),(0x140d4,0xe3a02000),
                (0x140d8,0xe5832000),(0x1f71c,0xe59f305c),
                (0x1f720,0xe3a02001),(0x1f724,0xe5832000)):
        check(a,v,'signature_error')
    # Both stages require actual unbound local state; only these native
    # pairing control words are changed. All expected values are full words.
    for a,v in ((0x21bf28,0),(0x21d240,0),(0x21bf90,0),
                (0x242aa4,1),(0x21bf98,1 if stage=='qr' else 0)):
        check(a,v,'state_error')
    target = 0x21bf98 if stage=='qr' else 0x242aa4
    # One write only; the verified data word is cleared, never code.
    seek(target); mov(0,0); str_(0,13)
    reg(0,4); reg(1,13); mov(2,4); syscall(4)
    cmp(0,4); b('write_error',NE)
    check(target,0,'verify_error')
    mov(5,0); b('close')
    for label,rc in (('signature_error',11),('state_error',12),
                     ('io_error',13),('write_error',14),('verify_error',15)):
        mark(label); mov(5,rc); b('close')
    mark('close'); reg(0,4); syscall(6); reg(0,5); syscall(1)
    mark('badargs'); exit_(2)
    mark('open_error'); exit_(10)
    for idx, name, cond in branches:
        delta = labels[name]-idx-2
        words[idx] = cond<<28 | 0x0a000000 | (delta & 0xffffff)
    pool={}
    for idx, rd, value in literals:
        if value not in pool: pool[value]=len(words); words.append(value)
        delta=(pool[value]-idx-2)*4
        assert 0<=delta<4096
        words[idx]=0xe59f0000 | rd<<12 | delta
    code=struct.pack('<%dI'%len(words),*words)
    size=ENTRY-BASE+len(code)
    eh=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01'+b'\0'*9,2,40,1,ENTRY,52,0,0x05000000,52,32,2,0,0,0)
    ph=struct.pack('<8I',1,0,BASE,BASE,size,size,5,4096)+struct.pack('<8I',0x6474e551,0,0,0,0,0,6,16)
    return (eh+ph).ljust(ENTRY-BASE,b'\0')+code

if __name__=='__main__':
    for stage in ('qr','bind'):
        dest=ROOT/'SD/provision_probe'/f'ipc271_local_{stage}_arm'
        dest.write_bytes(build(stage)); dest.chmod(0o755)
        print(dest.name, hashlib.md5(dest.read_bytes()).hexdigest())
