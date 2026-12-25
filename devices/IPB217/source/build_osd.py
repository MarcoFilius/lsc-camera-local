"""Read media's timestamp flag, or send one native OSD request over loopback.
No process-memory writes. Fixed port, fixed message, binary on/off only.
"""
from pathlib import Path
import hashlib
src=Path(__file__).with_name('arm_assembler_reference.py').read_text()
exec(src.split('# Entry ABI:')[0])
# argv: read <proc mem> (R), or send 0/1 (no path read).
load(0,13);cmp(0,3);b('bad',NE)
load(1,13,8);load(0,1,byte=True);load(2,1,1,byte=True);cmp(2,0);b('bad',NE)
load(1,13,12);sub(13,13,80)
cmp(0,82);b('read',EQ)
cmp(0,83);b('send',EQ)
b('bad')
label('read')
movreg(0,1);mov(1,0);mov(2,0);svc(5);cmp(0,0);b('bad',MI);movreg(8,0)
movreg(0,8);mov(1,0);lit(2,0x14bf04);add(3,13,8);mov(4,0);svc(140)
cmp(0,0);b('closebad',NE)
load(0,13,8);lit(1,0x14bf04);cmp(0,1,False);b('closebad',NE)
load(0,13,12);cmp(0,0);b('closebad',NE)
movreg(0,8);movreg(1,13);mov(2,1);svc(3);cmp(0,1);b('closebad',NE)
movreg(0,8);svc(6);cmp(0,0);b('bad',NE)
load(0,13,byte=True);cmp(0,1);b('bad',HI);svc(1)
label('send')
load(0,1,byte=True);load(2,1,1,byte=True);cmp(2,0);b('bad',NE)
cmp(0,48);b('bad',CC);cmp(0,49);b('bad',HI);sub(9,0,48)
# Native IPC envelope: magic, sequence, total length, fragment 1/1, length.
# Inner command: reserved=0, type=0x1000, subtype=16, pic=1, time=0/1.
# Datagram 32 bytes. Socket address 127.0.0.1:5002.
for off,value in [(0,0x00006868),(4,0x00100000),(8,0x00010000),(12,0x00100001),
                  (16,0),(20,0x00101000),(24,1),
                  (32,0x8a130002),(36,0x0100007f),(40,0),(44,0)]:
    lit(0,value);store(0,13,off)
store(9,13,28)
mov(0,2);mov(1,2);mov(2,0);lit(7,281);emit(0xef000000)
cmp(0,0);b('bad',MI);movreg(8,0)
movreg(0,8);movreg(1,13);mov(2,32);mov(3,0);add(4,13,32);mov(5,16)
lit(7,290);emit(0xef000000)
cmp(0,32);b('closebad',NE)
movreg(0,8);svc(6);cmp(0,0);b('bad',NE)
exit_(0)
label('closebad');movreg(0,8);svc(6)
label('bad');exit_(255)
exec(src[src.index('for idx,lab,c,link in branches:'):src.index('if __name__==')])
out=Path(__file__).resolve().parent.parent/'SD/v371_osd_arm'
out.write_bytes(elf);out.chmod(0o755)
print('ELF',len(elf),'SHA256',hashlib.sha256(elf).hexdigest())
