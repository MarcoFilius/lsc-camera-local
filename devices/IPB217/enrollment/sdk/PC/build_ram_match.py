"""Read-only comparison of the running native WLAN configuration."""
from arm_assembler import Asm,NE,MI
from ram_fields import args,compare,LIVE
def build_match():
 a=Asm();args(a,ram=True)
 a.reg(0,6);a.mov(1,0);a.mov(2,0);a.svc(5);a.cmp(0,0);a.b('open',MI);a.reg(8,0)
 a.reg(0,8);a.lit(1,LIVE);a.mov(2,0);a.svc(19);a.lit(1,LIVE);a.cmp(0,1,True);a.b('io',NE)
 a.sub(13,13,256);a.reg(9,13)
 a.reg(0,8);a.reg(1,9);a.mov(2,256);a.svc(3);a.cmp(0,256);a.b('io',NE)
 compare(a,9,'live','mismatch','same')
 for name,rc in (('same',0),('mismatch',12),('io',13)):
  a.label(name);a.mov(6,rc);a.b('close')
 a.label('close');a.reg(0,8);a.svc(6);a.reg(0,6);a.svc(1)
 a.label('badargs');a.exit(2);a.label('open');a.exit(10)
 return a.finish()
