"""Read-only IPC271 ARMv5 cache and native voltage calibration selector."""
from pathlib import Path
import struct,hashlib
from arm_asm import *
DEFAULT=(4025,4000,3975,3950,3925,3887,3850,3825,3800,3775,3750,3725,3700,3650,3600,3550,3500,3450,3400,3300)
NATIVE=(3970,3955,3940,3925,3910,3895,3875,3855,3835,3815,3800,3785,3770,3755,3740,3717,3687,3642,3592,3400)
def table(values):
    return b''.join(struct.pack('<II',v,100-5*i) for i,v in enumerate(values))
def build():
    a=Asm()
    a.ldr(0,13);a.cmp(0,2);a.b('badargs',NE)
    a.ldr(0,13,8);a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
    a.sub(13,13,256);a.reg(11,13)
    def read_at(addr,off,n):
        a.lit(0,addr);a.add(1,11,off);a.mov(2,n);a.b('read_at',link=True)
    for address,word in ((0x52f44,0xe59f3010),(0x52f5c,0x2a2bd0),(0x52f80,0x2a2bd4),(0x52fa4,0x2a2bd8),(0x14fb8,0x21a3e4)):
        read_at(address,0,4);a.ldr(0,11);a.lit(1,word);a.cmp(0,1,True);a.b('signature',NE)
    read_at(0x21bf28,0,1);a.ldr(0,11,byte=True);a.cmp(0,0);a.b('signature',NE)
    read_at(0x2a2bd0,16,12)
    read_at(0x21a3e4,32,160)
    # 0 = unknown or mid-initialization; 1 = default table; 2 = callback table.
    for ident,label,next_label in ((1,'default','compare_native'),(2,'native','unknown')):
        a.add(4,11,32);a.lit(5,label);a.mov(6,40)
        a.label(label+'_loop');a.ldr(0,4);a.ldr(1,5);a.cmp(0,1,True);a.b(next_label,NE)
        a.add(4,4,4);a.add(5,5,4);a.sub(6,6,1);a.cmp(6,0);a.b(label+'_loop',NE)
        a.mov(0,ident);a.b('table_done')
        a.label(next_label)
    a.mov(0,0)
    a.label('table_done');a.str(0,11,28)
    a.reg(0,8);a.svc(6)
    for off in (16,20,24,28):
        a.ldr(0,11,off);a.b('hex',link=True)
    a.exit(0)
    a.label('read_at');a.reg(3,0);a.reg(4,1);a.reg(5,2)
    a.reg(0,8);a.reg(1,3);a.mov(2,0);a.svc(19);a.cmp(0,3,True);a.b('io',NE)
    a.reg(0,8);a.reg(1,4);a.reg(2,5);a.svc(3);a.cmp(0,5,True);a.b('io',NE);a.ret()
    a.label('hex');a.reg(4,0);a.reg(1,11);a.mov(5,8)
    a.label('hexloop');a.e(0xe1a06e24)
    a.cmp(6,9);a.add(6,6,48);a.dp(4,6,6,39,c=HI)
    a.str(6,1,byte=True);a.add(1,1,1);a.e(0xe1a04204)
    a.sub(5,5,1);a.cmp(5,0);a.b('hexloop',NE)
    a.mov(6,10);a.str(6,1,byte=True);a.reg(1,11);a.mov(0,1);a.mov(2,9);a.svc(4);a.cmp(0,9);a.b('write',NE);a.ret()
    for label,rc in (('signature',12),('io',13)):
        a.label(label);a.reg(0,8);a.svc(6);a.exit(rc)
    for label,rc in (('badargs',2),('open',10),('write',14)):
        a.label(label);a.exit(rc)
    return a.finish([('default',table(DEFAULT)),('native',table(NATIVE))])
if __name__=='__main__':
    p=Path(__file__).resolve().parents[1]/'SD/provision_probe/ipc271_battery_arm'
    p.write_bytes(build());p.chmod(0o755)
    print(hashlib.md5(p.read_bytes()).hexdigest())
