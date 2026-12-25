"""Reproduce the IPC271 capture helper from the MIT IPB217 V30 ELF.
Only destination TCP port differs; 2 MiB optional ring is the earlier
IPC271 ring experiment with the same 135 s cap and transport.
"""
import hashlib,struct
from pathlib import Path
src=Path(__file__).resolve().parent
raw=(src/"stream_v30_arm.original").read_bytes()
assert hashlib.sha256(raw).hexdigest()=="a2193382d478f82216061ebd6bb287c1c935098befebd101284f1e23417b281a"
assert raw[0x484:0x488]==bytes.fromhex("0200216c")
assert struct.unpack_from("<4I",raw,0x494)==(262144,4,65536,16)
assert all(struct.unpack_from("<I",raw,i)[0]==v for i,v in [(0x9e8,0xe3510086),(0x10d0,0xe3510086),(0x11fc,0xe3510087)])
base=bytearray(raw);base[0x486:0x488]=struct.pack(">H",8557)
changes=[(0x498,4,8),(0x4a0,16,32),(0x674,0xe3a01601,0xe3a01602),(0xb40,0xe3a01601,0xe3a01602),(0x11c8,0xe200900f,0xe200901f)]
large=bytearray(base)
for off,old,new in changes:
    assert struct.unpack_from("<I",large,off)[0]==old
    struct.pack_into("<I",large,off,new)
for name,data in [("ipc271_stream_arm",base),("ipc271_stream_2m_arm",large)]:
    p=src.parent/"SD/provision_probe"/name
    p.write_bytes(data);p.chmod(0o755)
    print(name,hashlib.md5(data).hexdigest(),hashlib.sha256(data).hexdigest())
