"""Generate the project's MIT IPB217 V30-derived IPC271 speaker helper.
Patch exactly the four checked source-IPv4 comparison immediates, retaining
the original bounds, UDP 8557 / native UDP 5002 and all other instructions.
"""
import argparse,hashlib,ipaddress,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REFERENCE_SHA256="90d1e8d7f618b9938a5737fbb9fe47403415f3967c78ff9d05abb4e09462dec5"
OFFSETS=(0x32c,0x334,0x340,0x348)
WORDS=(0xe35000c0,0x035000a8,0xe3500032,0x0350000a)
def build_receiver(host,raw):
    if hashlib.sha256(raw).hexdigest()!=REFERENCE_SHA256 or raw[0x144:0x148]!=b"\x02\x00\x21\x6d":
        raise ValueError("MIT receiver reference fingerprint mismatch")
    data=bytearray(raw)
    for off,word,octet in zip(OFFSETS,WORDS,ipaddress.IPv4Address(host).packed):
        if struct.unpack_from("<I",data,off)[0]!=word:
            raise ValueError("receiver instruction mismatch")
        struct.pack_into("<I",data,off,(word&~0xff)|octet)
    return bytes(data)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host",default="192.168.50.10")
    args=p.parse_args()
    data=build_receiver(args.host,(ROOT/"source/receiver_v30_arm.original").read_bytes())
    out=ROOT/"SD/provision_probe/ipc271_speaker_arm"
    out.write_bytes(data);out.chmod(0o755)
    print(hashlib.sha256(data).hexdigest())
