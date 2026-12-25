"""Fixed-purpose ARM helpers for the hardware-specific V35.1 test.
Only permitted target write: one byte at 0x25f285, after exact full
8-byte baseline comparison. No flash, MCU, ptrace, or arbitrary values.
Six fixed transitions between Low, Medium and High. Off not supported.
"""
from pathlib import Path
import hashlib,sys
old,new=map(int,sys.argv[1:])
assert old in (0,1,2) and new in (0,1,2) and old!=new
target=f'{old}_{new}'
src=Path(__file__).with_name('arm_assembler_reference.py').read_text()
exec(src.split('# Entry ABI:')[0])
load(0,13);cmp(0,2);b('badargs',NE)
load(0,13,8);sub(13,13,64)
# O_RDWR, no creation flags; same fd for compare, write and verification.
mov(1,2);mov(2,0);svc(5);cmp(0,0);b('badopen',MI);movreg(8,0)
def seek(addr,fail):
    movreg(0,8);mov(1,0);lit(2,addr);add(3,13,16);mov(4,0);svc(140)
    cmp(0,0);b(fail,NE)
    load(0,13,16);lit(1,addr);cmp(0,1,False);b(fail,NE)
    load(0,13,20);cmp(0,0);b(fail,NE)
def snapshot(fail):
    seek(0x25f280,fail)
    movreg(0,8);movreg(1,13);mov(2,8);svc(3);cmp(0,8);b(fail,NE)
def check(value,fail):
    for i,v in enumerate((1,15,0,3,0,value,1,0)):
        load(0,13,i,byte=True);cmp(0,v);b(fail,NE)
snapshot('readfail')
check(old,'mismatch')
# Fixed byte only, preserving surrounding bytes (not word write).
seek(0x25f285,'readfail')
mov(0,new);store(0,13,32)
movreg(0,8);add(1,13,32);mov(2,1);svc(4);cmp(0,1);b('writefail',NE)
snapshot('verifyfail')
check(new,'verifyfail')
mov(9,0);b('close')
label('mismatch');mov(9,12);b('close')
label('readfail');mov(9,13);b('close')
label('writefail');mov(9,14);b('close')
label('verifyfail');mov(9,15)
label('close');movreg(0,8);svc(6);cmp(0,0);b('badclose',NE)
movreg(0,9);svc(1)
label('badargs');exit_(10)
label('badopen');exit_(11)
label('badclose');exit_(16)
suffix=src[src.index('for idx,lab,c,link in branches:'):src.index('if __name__==')]
exec(suffix)
out=Path(__file__).resolve().parent.parent/'SD'/('v352_'+target+'_arm')
out.write_bytes(elf);out.chmod(0o755)
print(target,len(elf),hashlib.sha256(elf).hexdigest())
