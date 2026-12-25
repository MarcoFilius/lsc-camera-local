"""Common bounded argument and WLAN RAM comparison routines."""
from arm_assembler import EQ,NE,MI,HI
LIVE=0x25ea81
def args(a,ram=False):
 argc=4 if ram else 3
 a.ldr(0,13);a.cmp(0,argc);a.b('badargs',NE)
 if ram:a.ldr(6,13,8)
 a.reg(12,13);a.sub(13,13,256);a.reg(11,13)
 for tag,idx,offset,minimum,maximum in [('ssid',3 if ram else 2,0,1,32),('pwd',4 if ram else 3,128,8,63)]:
  a.ldr(0,12,idx*4);a.add(1,11,offset);a.mov(2,0)
  a.label('copy_'+tag);a.ldr(3,0,byte=True);a.cmp(3,0);a.b('end_'+tag,EQ)
  a.cmp(2,maximum);a.b('badargs',EQ)
  a.cmp(3,32);a.b('badargs',MI);a.cmp(3,126);a.b('badargs',HI)
  a.str(3,1,byte=True);a.add(0,0,1);a.add(1,1,1);a.add(2,2,1);a.b('copy_'+tag)
  a.label('end_'+tag);a.mov(4,minimum);a.cmp(4,2,True);a.b('badargs',HI)
  a.label('pad_'+tag);a.cmp(2,128);a.b('done_'+tag,EQ)
  a.str(3,1,byte=True);a.add(1,1,1);a.add(2,2,1);a.b('pad_'+tag)
  a.label('done_'+tag)

def compare(a,ptr,tag,changed,same):
 # ptr points to actual bytes; r11 to desired fields.
 a.reg(0,ptr);a.reg(1,11);a.mov(2,256)
 a.label('compare_'+tag);a.ldr(3,0,byte=True);a.ldr(4,1,byte=True)
 a.cmp(3,4,True);a.b(changed,NE)
 a.add(0,0,1);a.add(1,1,1);a.sub(2,2,1);a.cmp(2,0);a.b('compare_'+tag,NE);a.b(same)

