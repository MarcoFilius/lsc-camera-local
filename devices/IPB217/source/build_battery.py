"""Generate standalone ARMv5 EABI read-only battery cache reader.
Usage: helper /proc/<verified-app_boot-pid>/mem
Read exactly three 32-bit battery words from the firmware's OSLINK cache.
Output unsigned decimal: voltage, secondary battery field, power flags.
No target-memory write or ptrace; only stdout receives data.
"""
from pathlib import Path
import hashlib
src=Path(__file__).with_name('arm_assembler_reference.py').read_text()
exec(src.split('# Entry ABI:')[0])
load(0,13);cmp(0,2);b('bad',NE)
load(0,13,8);sub(13,13,80)
# open read-only
mov(1,0);mov(2,0);svc(5);cmp(0,0);b('bad',MI);movreg(8,0)
# _llseek fixed address, verify returned 64-bit position
movreg(0,8);mov(1,0);lit(2,0x2bdc30);add(3,13,16);mov(4,0);svc(140)
cmp(0,0);b('closebad',NE)
load(0,13,16);lit(1,0x2bdc30);cmp(0,1,False);b('closebad',NE)
load(0,13,20);cmp(0,0);b('closebad',NE)
movreg(0,8);movreg(1,13);mov(2,12);svc(3);cmp(0,12);b('closebad',NE)
movreg(0,8);svc(6);cmp(0,0);b('bad',NE)
# Output buffer starts at sp+24 with room for 3*10 digits plus separators.
add(6,13,24)
def putchar(r): # STRB, then increment
    emit(0xe5c60000 | (r<<12))
    add(6,6,1)
for off in (0,4,8):
    load(5,13,off);b('decimal',link=True)
    mov(0,10 if off==8 else 32);putchar(0)
mov(0,1);add(1,13,24);sub(2,6,1,False);movreg(9,2);svc(4);cmp(0,9,False);b('bad',NE)
exit_(0)
label('closebad');movreg(0,8);svc(6)
label('bad');exit_(255)
# decimal conversion without division instructions, no leading zeroes.
label('decimal');mov(10,0)
for i,power in enumerate((1000000000,100000000,10000000,1000000,100000,10000,1000,100,10,1)):
    lit(3,power);mov(4,0)
    label('digit'+str(i));cmp(5,3,False);b('digit_ready'+str(i),CC)
    sub(5,5,3,False);add(4,4,1);b('digit'+str(i))
    label('digit_ready'+str(i))
    if power!=1:
        cmp(4,0);b('emit'+str(i),NE)
        cmp(10,0);b('skip'+str(i),EQ)
    label('emit'+str(i));mov(10,1);add(0,4,48);putchar(0)
    label('skip'+str(i))
emit(0xe12fff1e) # bx lr
suffix=src[src.index('for idx,lab,c,link in branches:'):src.index('if __name__==')]
exec(suffix)
out=Path(__file__).resolve().parent.parent/'SD/v33_battery_arm'
out.write_bytes(elf);out.chmod(0o755)
print('ELF',len(elf),'SHA256',hashlib.sha256(elf).hexdigest())
