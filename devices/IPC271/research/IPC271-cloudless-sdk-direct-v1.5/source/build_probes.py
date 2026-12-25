"""Generate read-only one-byte probes from the existing IPB217 V23.3 helper."""
from pathlib import Path
import struct,hashlib
here=Path(__file__).resolve().parent
old=(here/'read_status_arm.v233').read_bytes()
assert hashlib.sha256(old).hexdigest()=='20cf329fa33fcdba1b1e60be0fd63fdac7d6f8ce00d2d28a35f021879de32b20'
addresses={'ipc271':{'bind':0x242aa4,'qr':0x21bf98,'wifi':0x21bf90,'ble':0x21c0dc,'sleep':0x21bf28,'mcu_mode':0x2a2bbc},
           'ipb217':{'bind':0x25daec,'qr':0x21dfd4,'wifi':0x21dfcc,'ble':0x21e118}}
out=here.parent/'SD/provision_probe'
out.mkdir(parents=True,exist_ok=True)
for model,fields in addresses.items():
 for name,addr in fields.items():
  data=bytearray(old)
  for off,before,after in [(0xf4,0xe3a03001,0xe3a030ff),
                           (0x140,0xe3a02020,0xe3a02001),
                           (0x148,0xe3500020,0xe3500001),
                           (0x150,0xe3a00001,0xe5dd3000),
                           (0x154,0xe3a07004,0xea000002),
                           (0x190,0x2bdc08,addr)]:
   assert struct.unpack_from('<I',data,off)[0]==before
   struct.pack_into('<I',data,off,after)
  # MCU mode is a native 32-bit enum: read the complete word, saturate
  # unknown values above 255 to 255 rather than truncating to 0 or 2.
  if name=='mcu_mode':
   for off,before,after in [(0x140,0xe3a02001,0xe3a02004),(0x148,0xe3500001,0xe3500004),
                            (0x150,0xe5dd3000,0xe59d3000),(0x154,0xea000002,0xe35300ff),
                            (0x158,0xef000000,0x83a030ff),(0x15c,0xe2503020,0xea000000)]:
    assert struct.unpack_from('<I',data,off)[0]==before
    struct.pack_into('<I',data,off,after)
  p=out/f'{model}_{name}_arm'
  p.write_bytes(data);p.chmod(0o755)
print('Generated fixed-address read-only probes.')
