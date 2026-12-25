"""Validate all camera identities and listener assignments before opening sockets."""
import ipaddress
import re
from pathlib import Path
from urllib.parse import urlsplit

def validate(o):
    host=ipaddress.IPv4Address(o["listen_ip"])
    net=ipaddress.IPv4Network(o["lan_cidr"],strict=True)
    private=tuple(ipaddress.IPv4Network(c) for c in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))
    if not any(net.subnet_of(n) for n in private) or host not in net or host in (net.network_address,net.broadcast_address):
        raise ValueError("listen_ip and lan_cidr must be on the same private LAN")
    origin=urlsplit(o["ha_frontend_origin"])
    if origin.scheme not in ("http","https") or not origin.hostname or origin.username or origin.password or origin.path or origin.query or origin.fragment:
        raise ValueError("ha_frontend_origin must be the exact HA web origin, no path or trailing slash")
    prefix=o["discovery_prefix"].strip("/")
    if not prefix or any(c in prefix for c in "+#\x00"):raise ValueError("invalid discovery prefix")
    reserve=int(o["recording_min_free_mb"])
    if not 512<=reserve<=1048576:raise ValueError("recording reserve")
    common={**o,"listen_ip":str(host),"lan_cidr":str(net),"discovery_prefix":prefix,"webrtc_enabled":True}
    # Fixed TCP camera ports, plus doorbell viewer's loopback API.
    ports={8556,8557,8560,8561,29997}
    ips={str(host)}
    ids=set()
    def ip(value):
        addr=ipaddress.IPv4Address(value)
        if addr not in net or addr in (net.network_address,net.broadcast_address) or str(addr) in ips:
            raise ValueError("camera IP must be a distinct usable address on the configured LAN")
        ips.add(str(addr))
        return str(addr)
    def port(value):
        n=int(value)
        if not 1024<=n<=65535 or n in ports:raise ValueError(f"duplicate/reserved/invalid port {n}")
        ports.add(n)
        return n
    door=None
    if o["doorbell_enabled"]:
        door={**common,"camera_ip":ip(o.get("doorbell_ip") or "0.0.0.0"),"rtsp_port":port(o["doorbell_rtsp_port"]),
              "webrtc_port":port(o["doorbell_webrtc_port"]),"webrtc_ice_port":port(o["doorbell_ice_port"]),
              "state_dir":"/data/doorbell","live_audio_codec":"opus"}
        # Existing IPC271 bridge rejects these doorbell defaults, reserve even if disabled.
    # Never allocate a camera media port that the reference IPC271 rejects.
    ports.update((28554,28889,28189))
    solar=[]
    for c in o["ipc271_cameras"]:
        key=c["id"]
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}",key) or key in ids:
            raise ValueError("each IPC271 id must be unique, stable, lowercase; use primary for original registry")
        ids.add(key)
        legacy=key=="primary"
        solar.append({**common,"id":key,"camera_ip":ip(c["ip"]),"probe_port":8561,
                      "rtsp_port":port(c["rtsp_port"]),"webrtc_port":port(c["webrtc_port"]),
                      "webrtc_ice_port":port(c["ice_port"]),"state_dir":f"/data/solar/{key}",
                      "runtime_config":f"/tmp/lsc-ipc271-{key}.yml",
                      "recording_folder":"lsc_ipc271" if legacy else f"lsc_ipc271_{key}",
                      "base":"lsc/ipc271/config_probe" if legacy else f"lsc/ipc271/{key}",
                      "uid_prefix":"lsc_ipc271_probe_" if legacy else f"lsc_ipc271_{key}_",
                      "client_id":"lsc-ipc271-config-probe" if legacy else f"lsc-ipc271-{key}",
                      "device_id":"lsc_ipc271_config_probe" if legacy else f"lsc_ipc271_{key}",
                      "device_name":"LSC IPC271 Camera" if legacy else f"LSC IPC271 {key.replace('_',' ').title()}"})
    if not door and not solar:raise ValueError("enable at least one device")
    return door,solar
