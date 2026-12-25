#!/usr/bin/env python3
"""Offline full SD personalization for an already-LAN-connected IPC271.
Only checked network guards, receiver source-IP compares, its checksum and
timezone change. Output must be a NEW folder outside this repo/card.
"""
import argparse,hashlib,ipaddress,shutil,tempfile,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"source"))
from build_speaker import build_receiver
NAMES=("wake_config.sh","wake_window.sh","wake_media.sh","wake_battery.sh","wake_speaker.sh","wake_timer.sh")
EXAMPLE_HOST="192.168.50.10"; EXAMPLE_CAMERA="192.168.50.21"
TZ={"utc":"UTC0","cet":"CET-1CEST,M3.5.0/2,M10.5.0/3"}
def exact(s,old,new,name):
    if s.count(old)!=1:raise ValueError(f"{name}: checked template field missing/duplicated")
    return s.replace(old,new)
def prepare(host,camera,destination,timezone="utc"):
    host=ipaddress.IPv4Address(host);camera=ipaddress.IPv4Address(camera)
    net=ipaddress.IPv4Network(f"{host}/24",strict=False)
    private=[ipaddress.IPv4Network(x) for x in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
    if not any(net.subnet_of(n) for n in private) or camera not in net or camera==host or any(x in (net.network_address,net.broadcast_address) for x in (host,camera)):
        raise ValueError("use distinct RFC1918 host and camera addresses on a private /24")
    dest=Path(destination).resolve()
    if dest.exists() or dest.is_relative_to(ROOT/"SD"):
        raise ValueError("new output directory required, never the existing card/template")
    new_cam="[.]".join(str(camera).split("."))
    prefix=".".join(str(host).split(".")[:3]);cam_last=str(camera).split(".")[-1]
    raw=(ROOT/"source/receiver_v30_arm.original").read_bytes()
    example=build_receiver(EXAMPLE_HOST,raw)
    if (ROOT/"SD/provision_probe/ipc271_speaker_arm").read_bytes()!=example:
        raise ValueError("template speaker receiver mismatch")
    new_receiver=build_receiver(host,raw)
    changes={}
    for name in NAMES:
        s=(ROOT/"SD"/name).read_text()
        s=exact(s,"192[.]168[.]50[.]21",new_cam,name)
        if name=="wake_config.sh":
            for old,new in (("192.168.50.*",prefix+".*"),("192.168.50.}",prefix+".}"),('"$host" -ne 21',f'"$host" -ne {cam_last}')):
                s=exact(s,old,new,name)
            # Explicitly tie the configuration writer to the intended HA IP,
            # in addition to the pre-existing subnet/device/firmware guards.
            anchor='case "$receiver" in '
            s=exact(s,anchor,f'[ "$receiver" = {host} ] || {{ echo COMMIT_RECEIVER_REFUSED; exit 1; }}\n'+anchor,name)
        else:
            s=exact(s,EXAMPLE_HOST,str(host),name)
        if name=="wake_speaker.sh":
            s=exact(s,hashlib.md5(example).hexdigest(),hashlib.md5(new_receiver).hexdigest(),name)
        changes[name]=s
    # Stage in a new directory and rename after all writes succeed.
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ipc271-sd-",dir=dest.parent) as tmp:
        target=Path(tmp)/"SD"
        shutil.copytree(ROOT/"SD",target,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        for name,s in changes.items():(target/name).write_text(s,encoding="utf-8",newline="\n")
        (target/"provision_probe/ipc271_speaker_arm").write_bytes(new_receiver)
        (target/"receiver_ip.txt").write_text(str(host)+"\n",encoding="ascii")
        (target/"ipc271_timezone.txt").write_text(TZ[timezone]+"\n",encoding="ascii")
        (target/"README.txt").write_text("Personalized IPC271 integration program files.\n"
          f"HA: {host}\nCamera: {camera}\nPreserve private recovery folders and wake counter.\n"
          "Already locally connected matching firmware only. Do not publish this generated folder.\n")
        target.rename(dest)
    return dest
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host",required=True);p.add_argument("--camera",required=True)
    p.add_argument("--timezone",choices=TZ,default="utc");p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    try:print("Full SD directory:",prepare(a.host,a.camera,a.output,a.timezone))
    except (OSError,ValueError) as e:p.error(str(e))
