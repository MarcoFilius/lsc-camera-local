"""Derive a fixed-address, read-only 1-byte probe from V23.3.
Exit status = sampled byte; 255 = read error (also reserved value).
No modifications to app_boot or its memory."""
from pathlib import Path
import hashlib,struct
p=Path(__file__).resolve().parent
old=(p/'read_status_arm.v233').read_bytes()
assert hashlib.sha256(old).hexdigest()=='20cf329fa33fcdba1b1e60be0fd63fdac7d6f8ce00d2d28a35f021879de32b20'
for name,addr in [('ring_byte_arm',0x21df28),('boot_byte_arm',0x2bdc1c)]:
    data=bytearray(old)
    for off,before,after in [
        (0xf4,0xe3a03001,0xe3a030ff), # default error status
        (0x140,0xe3a02020,0xe3a02001), # read one byte
        (0x148,0xe3500020,0xe3500001), # require exactly one
        (0x150,0xe3a00001,0xe5dd3000), # ldrb r3,[sp]
        (0x154,0xe3a07004,0xea000002), # branch to existing close
        (0x190,0x2bdc08,addr),
    ]:
        assert struct.unpack_from('<I',data,off)[0]==before
        struct.pack_into('<I',data,off,after)
    (p.parent/"SD"/name).write_bytes(data)
