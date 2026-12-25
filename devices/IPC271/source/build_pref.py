"""Read-only prefilter for the exact expected monitor stack.
Inputs: /proc/<pid>/mem, hexadecimal SP, expected old limit.
Exact match returns monitor start (0..15); other match categories >=32.
Only exit-code matches; no memory values or credentials are exported.
"""
from pathlib import Path
import struct,hashlib
# Reuse tested encoding and ELF layout, not the ptrace program.
src=Path(__file__).with_name('build_hold.py').read_text()
exec(src.split('# Entry ABI:')[0])
# argc=4; r8=mem path, r1=SP string. Parse exactly 1..8 hex digits.
load(0,13);cmp(0,4);b('bad',NE)
# Parse expected limit (25..120) using an independent decimal loop.
load(1,13,16);mov(10,0);mov(9,0)
label('old_digit')
load(0,1,byte=True);cmp(0,0);b('old_parsed',EQ)
cmp(0,48);b('bad',CC);cmp(0,57);b('bad',HI);sub(0,0,48)
add(2,10,10,False);add(3,2,2,False);add(3,3,3,False);add(3,3,2,False);add(10,3,0,False)
add(1,1,1);add(9,9,1);cmp(9,3);b('bad',HI);b('old_digit')
label('old_parsed');cmp(10,25);b('bad',CC);cmp(10,120);b('bad',HI)
load(8,13,8);load(1,13,12)
load(0,1,byte=True);cmp(0,48);b('bad',NE)
load(0,1,1,byte=True);cmp(0,120);b('bad',NE)
add(1,1,2);mov(5,0);mov(9,0)
label('digit')
load(0,1,byte=True);cmp(0,0);b('parsed',EQ)
cmp(0,48);b('bad',CC);cmp(0,57);b('dec',LS)
cmp(0,97);b('bad',CC);cmp(0,102);b('bad',HI)
sub(0,0,87);b('accum')
label('dec');sub(0,0,48)
label('accum')
# mov r5,r5,lsl #4; add r5,r5,r0
emit(0xe1a05205);add(5,5,0,False)
add(9,9,1);cmp(9,8);b('bad',HI)
add(1,1,1);b('digit')
label('parsed');cmp(9,0);b('bad',EQ)
and_(0,5,3);cmp(0,0);b('bad',NE)
lit(0,0x10000);cmp(5,0,False);b('bad',CC)
lit(0,0xbfffff80);cmp(5,0,False);b('bad',HI)
sub(13,13,128)
# O_RDONLY open, then _llseek with unsigned 32-bit offset in a 64-bit value.
movreg(0,8);mov(1,0);mov(2,0);svc(5);cmp(0,0);b('bad',MI)
movreg(8,0)
movreg(0,8);mov(1,0);movreg(2,5);add(3,13,96);mov(4,0);svc(140)
cmp(0,0);b('closebad',NE)
load(0,13,96);cmp(0,5,False);b('closebad',NE)
load(0,13,100);cmp(0,0);b('closebad',NE)
movreg(0,8);movreg(1,13);mov(2,96);svc(3);cmp(0,96);b('closebad',NE)
movreg(0,8);svc(6);cmp(0,0);b('bad',NE)
# Match caller LR first. If exact offset differs, report its word index,
# not the stack contents. If absent, nonmatch=200.
load(0,13,68);lit(1,0x11c2c);cmp(0,1,False);b('exactlr',EQ)
mov(6,0);movreg(2,13)
label('scan');load(0,2);cmp(0,1,False);b('shifted',EQ)
add(6,6,1);add(2,2,4);cmp(6,24);b('scan',CC);exit_(200)
label('shifted');add(0,6,100);svc(1)
label('exactlr')
# Bit mask: expected other LR=1, r5=2, r6 range=4, r7=8, r8=16.
mov(6,0)
for off,value,bit in ((20,0x19f840,1),(12,0x21a3d0,8),(16,0x21d240,16)):
    load(0,13,off);lit(1,value);cmp(0,1,False);dp(4,6,6,bit,c=NE)
load(0,13,4);cmp(0,10,False);dp(4,6,6,2,c=NE)
load(0,13,8);cmp(0,15);dp(4,6,6,4,c=HI)
cmp(6,0);b('exact',EQ);add(0,6,32);svc(1)
label('exact');load(0,13,8);svc(1)
label('closebad');movreg(0,8);svc(6)
label('bad');exit_(255)
# Same independent assembler fixups and ELF layout.
suffix=src[src.index('for idx,lab,c,link in branches:'):src.index('if __name__==')]
exec(suffix)
out=Path(__file__).resolve().parent.parent/'SD/provision_probe/ipc271_hold_pref_arm'
out.write_bytes(elf);out.chmod(0o755)
print('prefilter ELF',len(elf),hashlib.sha256(elf).hexdigest())
