"""Build a small static ARMv5 EABI V29 helper, without an ARM toolchain.
Only target mutation: PTRACE_POKEDATA of a verified saved r5 word on the
specific native sleep monitor stack. Validated increasing limit with
absolute monotonic boot hard cap of 120s.
No code, flash, cloud flags or native safety/shutdown modifications.
"""
from pathlib import Path
import struct, hashlib
BASE=0x10000
ENTRY=0x10080
AL=14; EQ=0; NE=1; CS=2; CC=3; MI=4; PL=5; HI=8; LS=9
words=[]; labels={}; branches=[]; literals=[]
def emit(x): words.append(x)
def label(n): assert n not in labels; labels[n]=len(words)
def imm(x):
    for r in range(16):
        a=((x << (2*r))|(x >> (32-2*r))) & 0xffffffff if r else x
        if a<=255:return (r<<8)|a
    raise ValueError(hex(x))
def dp(op,rd,rn,value,im=True,s=False,c=AL):
    emit(c<<28|int(im)<<25|op<<21|int(s)<<20|rn<<16|rd<<12|(imm(value) if im else value))
def mov(rd,x,im=True,c=AL): dp(13,rd,0,x,im,c=c)
def cmp(rn,x,im=True):dp(10,0,rn,x,im,s=True)
def add(rd,rn,x,im=True):dp(4,rd,rn,x,im)
def sub(rd,rn,x,im=True):dp(2,rd,rn,x,im)
def and_(rd,rn,x):dp(0,rd,rn,x)
def load(rd,rn,off=0,byte=False):emit(0xe5900000|int(byte)<<22|rn<<16|rd<<12|off)
def store(rd,rn,off=0):emit(0xe5800000|rn<<16|rd<<12|off)
def lit(rd,x):
    literals.append((len(words),rd,x));emit(0)
def b(n,c=AL,link=False):
    branches.append((len(words),n,c,link));emit(0)
def svc(n):
    mov(7,n);emit(0xef000000)
def ptr(req,addr=None,data=None):
    if req>255: lit(0,req)
    else:mov(0,req)
    mov(1,4,False)
    if addr is None:mov(2,0)
    else:addr()
    if data is None:mov(3,0)
    else:data()
    svc(26)
def movreg(rd,rn):mov(rd,rn,False)
def exit_(n):
    mov(0,n);svc(1)
def guardreg(off,value,reason):
    load(0,13,off);lit(1,value);cmp(0,1,False);b('m'+str(reason),NE)
def peek_abs(addr):
    lit(2,addr);b('peek',link=True)
def peek_stack(off):
    add(2,5,off);b('peek',link=True)
def must_equal(x,labelname='nomatch'):
    lit(1,x);cmp(0,1,False);b(labelname,NE)
def saved(off,value,reason):
    peek_stack(off);must_equal(value,'m'+str(reason))

# Entry ABI: argv[1]=TID, argv[2]=expected old limit,
# argv[3]=new limit, argv[4]=verified monitor start.
# Local slots: 88 tid, 92 old, 96 new, 100 start, 104 time.
load(0,13);cmp(0,5);b('badargs',NE)
movreg(10,13);sub(13,13,128)
for i,off in enumerate((88,92,96,100)):
    tag=str(i)
    load(1,10,8+i*4);mov(4,0);mov(8,0)
    label('digit'+tag)
    load(0,1,byte=True);cmp(0,0);b('parsed'+tag,EQ)
    cmp(0,48);b('badargs',CC);cmp(0,57);b('badargs',HI)
    sub(0,0,48)
    add(2,4,4,False);add(3,2,2,False);add(3,3,3,False);add(3,3,2,False);add(4,3,0,False)
    add(1,1,1);add(8,8,1);cmp(8,6 if i==0 else 3);b('badargs',HI);b('digit'+tag)
    label('parsed'+tag);cmp(8,0);b('badargs',EQ);store(4,13,off)
load(4,13,88);cmp(4,1);b('badargs',LS)
load(0,13,92);cmp(0,25);b('badargs',CC);cmp(0,120);b('badargs',HI)
load(1,13,96);cmp(1,0,False);b('badargs',LS);cmp(1,120);b('badargs',HI)
load(2,13,100);cmp(2,15);b('badargs',HI)
add(3,1,2,False);cmp(3,120);b('badargs',HI)
mov(9,0)
# Seize exactly one TID (no SIGSTOP or EXITKILL); obtain a bounded stop.
ptr(0x4206);cmp(0,0);b('seizefail',NE)
ptr(0x4207);cmp(0,0);b('interruptfail',NE)
mov(8,40)
mov(0,0);store(0,13,80);lit(0,5000000);store(0,13,84)
label('wait')
movreg(0,4);add(1,13,72);lit(2,0x40000001);mov(3,0);svc(114)
cmp(0,4,False);b('stopped',EQ)
cmp(0,0);b('waitfail',MI)
sub(8,8,1);cmp(8,0);b('waitfail',EQ)
add(0,13,80);mov(1,0);svc(162);b('wait')
label('stopped')
load(0,13,72);and_(1,0,255);cmp(1,127);b('waitfail',NE)
lit(1,0x80057f);cmp(0,1,False);b('expectedstop',EQ)
# Preserve an unexpected signal-delivery stop when detaching. If the
# kernel gave an event stop rather than a signal-delivery stop, inject 0.
# mov r1,r0,lsr #16 ; cmp r1,0 ; moveq r9,r0,lsr #8 ; and r9,#255
emit(0xe1a01820);cmp(1,0);emit(0x01a09420);and_(9,9,255)
mov(6,23);b('detach')
label('expectedstop')
ptr(12,data=lambda:add(3,13,0));cmp(0,0);b('getfail',NE)
# Exact sleep syscall PCs in native static libc nanosleep (before/after svc).
load(0,13,60)
for addr in (0x1921ec,0x1921f0,0x192238,0x19223c):
    lit(1,addr);cmp(0,1,False);b('pcok',EQ)
b('m40')
label('pcok')
guardreg(32,0x21d240,41) # r8: monitor's cloud-readiness pointer
guardreg(36,0x21a3d0,42) # r9: monitor's normal inactivity limit pointer
load(5,13,52) # stopped SP
and_(0,5,3);cmp(0,0);b('m43',NE)
lit(0,0x10000);cmp(5,0,False);b('m43',CC)
lit(0,0xbfffff80);cmp(5,0,False);b('m43',HI)
# Validate both stack frames and monitor locals. 1921d0 pushes 6 words;
# sleep at 19f7e0 pushes r4/lr and reserves 40 bytes.
peek_stack(4);load(1,13,92);cmp(0,1,False);b('m44',NE) # exact expected previous limit
peek_stack(8);load(1,13,100);cmp(0,1,False);b('m45',NE) # exact verified monitor start
saved(12,0x21a3d0,46) # saved r7
saved(16,0x21d240,47) # saved r8
saved(20,0x19f840,48) # nanosleep caller return address
saved(68,0x11c2c,49)  # sleep caller must be monitor OFFLINE branch
# Refuse if other path has become active; never modify any global.
for reason,addr in enumerate((0x21d240,0x242aa4,0x21bf28,0x21bf08,0x21bf50),50):
    peek_abs(addr)
    if addr==0x21bf50: cmp(0,0);b('m54',EQ) # PIR flag must be set
    else:must_equal(0,'m'+str(reason))
peek_abs(0x21bf0c);must_equal(0,"m53")
# Check monotonic time with the target stopped, before any mutation.
# Refuse at/within one second of the existing native deadline.
mov(0,1);add(1,13,104);lit(7,263);emit(0xef000000);cmp(0,0);b('m55',NE)
load(0,13,104);load(1,13,100);cmp(0,1,False);b('m55',CC)
load(2,13,92);add(1,1,2,False);sub(1,1,1);cmp(0,1,False);b('m55',CS)
# Only mutation; known saved r5 stack word, while correct TID stopped.
ptr(5,addr=lambda:add(2,5,4),data=lambda:load(3,13,96));cmp(0,0);b('writefail',NE)
# Read back. On a failed read or mismatch, restore the old value.
add(2,5,4);b('peek_verify',link=True);load(1,13,96);cmp(0,1,False);b('restore',NE)
mov(6,0);b('detach')
label('restore')
ptr(5,addr=lambda:add(2,5,4),data=lambda:load(3,13,92));cmp(0,0);b('restorefailed',NE)
mov(6,31);b('detach')
label('restorefailed');mov(6,32);b('detach')
label('writefail');mov(6,30);b('detach')
label('getfail');mov(6,12);b('detach')
for reason in range(40,56):
    label('m'+str(reason));mov(6,reason);b('detach')
label('peek')
# raw Linux PTRACE_PEEKDATA copies a word to the user pointer in r3
mov(0,2);movreg(1,4);add(3,13,76);svc(26);cmp(0,0);b('getfail',NE)
load(0,13,76);emit(0xe12fff1e) # bx lr
label('peek_verify')
mov(0,2);movreg(1,4);add(3,13,76);svc(26);cmp(0,0);b('restore',NE)
load(0,13,76);emit(0xe12fff1e)
label('detach')
ptr(17,data=lambda:movreg(3,9));cmp(0,0);b('detachfail',NE)
movreg(0,6);svc(1)
# Any failed wait/interrupt exits without EXITKILL; kernel releases tracee.
# No mutation occurs before a verified stop and stack signature.
for name,rc in [('badargs',2),('seizefail',20),('interruptfail',21),('waitfail',22),('detachfail',24)]:
    label(name);exit_(rc)
for idx,lab,c,link in branches:
    delta=labels[lab]-idx-2
    assert -(1<<23)<=delta<(1<<23)
    words[idx]=(c<<28)|0x0a000000|int(link)<<24|(delta&0xffffff)
literal_map={}
for idx,rd,value in literals:
    if value not in literal_map:
        literal_map[value]=len(words);words.append(value)
    delta=(literal_map[value]-idx-2)*4
    assert 0<=delta<4096
    words[idx]=0xe59f0000|rd<<12|delta
code=struct.pack('<%dI'%len(words),*words)
# ELF32 ARM EABI5, single read/execute LOAD, non-executable stack.
eh=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01'+b'\0'*9,2,40,1,ENTRY,52,0,0x05000000,52,32,2,0,0,0)
size=ENTRY-BASE+len(code)
ph=struct.pack('<8I',1,0,BASE,BASE,size,size,5,4096)+struct.pack('<8I',0x6474e551,0,0,0,0,0,6,16)
elf=(eh+ph).ljust(ENTRY-BASE,b'\0')+code
root=Path(__file__).resolve().parent.parent
out=root/'SD/provision_probe/ipc271_hold_arm'
if __name__=='__main__':
    out.write_bytes(elf);out.chmod(0o755)
    print('ELF bytes',len(elf),'SHA256',hashlib.sha256(elf).hexdigest())
    print('labels:',{x:hex(ENTRY+4*y) for x,y in labels.items()})
