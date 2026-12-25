"""Generate exact-address, read-only 1-byte ARM probes from tested V26 probe.
Each returns low byte (0-254), 255 on read error. No writes to target.
"""
from pathlib import Path
import hashlib,struct
root=Path(__file__).resolve().parent.parent
old=(root/'SD/ring_byte_arm').read_bytes()
assert hashlib.sha256(old).hexdigest()=='78cb5b1c163512c2094d2085cacc8a71a4997724b6f3a6d6563ed38e672d2a64'
assert struct.unpack_from('<I',old,0x190)[0]==0x21df28
for name,addr in [('ready',0x23828c),('client',0x21e910),('deep',0x21df8c),('sleep',0x21df4c)]:
    b=bytearray(old)
    struct.pack_into('<I',b,0x190,addr)
    p=root/'SD'/('v28_'+name+'_arm')
    p.write_bytes(b);p.chmod(0o755)
