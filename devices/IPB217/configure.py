#!/usr/bin/env python3
"""Generate an installation for one owner's private /24 LAN. No network or secrets."""
import argparse
import hashlib
import ipaddress
from pathlib import Path
import re
import shutil
import struct
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
TEMPLATE = ROOT / "template"
EXAMPLE_HA = "192.168.50.10"
EXAMPLE_DEVICE = "192.168.50.20"
EXAMPLE_PREFIX = "192.168.50."
EXAMPLE_ORIGIN = "http://homeassistant.local"
PRIVATE = tuple(ipaddress.ip_network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
TZ = {"utc": "UTC0", "cet": "CET-1CEST,M3.5.0/2,M10.5.0/3"}
RECEIVERS = {
    "receiver_arm": "54dabde6f1b24ae3b136871384d9673b0b226348d8d7a28c580e8ece0a085dad",
    "receiver_v30_arm": "90d1e8d7f618b9938a5737fbb9fe47403415f3967c78ff9d05abb4e09462dec5",
}
COMPARES = (0x32c, 0x334, 0x340, 0x348)
WORDS = (0xe35000c0, 0x035000a8, 0xe3500032, 0x0350000a)

def validate(ha, device, origin):
    ha, device = ipaddress.IPv4Address(ha), ipaddress.IPv4Address(device)
    network = ipaddress.ip_network(f"{ha}/24", strict=False)
    if not any(network.subnet_of(block) for block in PRIVATE):
        raise ValueError("Use an RFC1918 private /24 LAN.")
    if ha == device or device not in network or any(
        ip in (network.network_address, network.broadcast_address) for ip in (ha, device)
    ):
        raise ValueError("HA and doorbell must have distinct usable addresses on the same private /24.")
    u = urlsplit(origin)
    if not (u.scheme in ("http", "https") and u.hostname and not u.username and not u.password
            and not u.query and not u.fragment and not u.path
            and re.fullmatch(r"https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin)):
        raise ValueError("HA origin must be scheme + host + optional port, without path or trailing slash.")
    if u.port is not None and not 1 <= u.port <= 65535:
        raise ValueError("Invalid origin port.")
    return ha, device, network

def patch_receiver(raw, name, address):
    if hashlib.sha256(raw).hexdigest() != RECEIVERS[name]:
        raise ValueError(f"{name}: template fingerprint mismatch. Restore the published template.")
    data = bytearray(raw)
    for offset, word, octet in zip(COMPARES, WORDS, address.packed):
        if struct.unpack_from("<I", data, offset)[0] != word:
            raise ValueError(f"{name}: unexpected ARM instruction at {offset:#x}")
        struct.pack_into("<I", data, offset, (word & ~0xff) | octet)
    return bytes(data)

def generate(ha, device, origin, zone, out):
    ha, device, network = validate(ha, device, origin)
    out = Path(out).resolve()
    if out.exists():
        raise ValueError(f"Output already exists: {out}. Choose a new directory.")
    if out.is_relative_to(TEMPLATE):
        raise ValueError("Do not generate inside the source template.")
    prefix = str(network.network_address).rsplit(".", 1)[0] + "."
    # Replace address literals and the /24 prefix atomically, even when the
    # selected network overlaps the example network.
    mapping = {EXAMPLE_HA: str(ha), EXAMPLE_DEVICE: str(device),
               EXAMPLE_PREFIX: prefix, EXAMPLE_ORIGIN: origin}
    pattern = re.compile("|".join(re.escape(x) for x in sorted(mapping, key=len, reverse=True)))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".lsc-install-", dir=out.parent) as temp:
        target = Path(temp) / "install"
        for folder in ("SD",):
            shutil.copytree(TEMPLATE / folder, target / folder,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for p in target.rglob("*"):
            if not p.is_file():
                continue
            if p.name in RECEIVERS:
                p.write_bytes(patch_receiver(p.read_bytes(), p.name, ha))
            elif p.name == "v271_timezone.txt":
                p.write_text(TZ[zone] + "\n", encoding="ascii", newline="\n")
            elif p.suffix in (".py", ".sh", ".yaml", ".yml", ".txt"):
                s = p.read_text(encoding="utf-8")
                p.write_text(pattern.sub(lambda m: mapping[m.group(0)], s),
                             encoding="utf-8", newline="\n")
        (target / "INSTALL-INFO.txt").write_text(
            f"HA: {ha}\nDoorbell: {device}\nLAN: {network}\n"
            f"HA origin: {origin}\nClock: {zone}\n"
            "No credentials are required here. Enter MQTT credentials only in HA.\n"
            "Copy SD contents to SD root; install the separate unified LSC Camera Bridge in HA.\n"
            "See this device package README.md and docs/INSTALL.md. Do not publish this generated folder.\n",
            encoding="utf-8", newline="\n")
        target.rename(out)
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ha-ip", required=True, help="Reserved IP of Home Assistant OS")
    parser.add_argument("--doorbell-ip", required=True, help="Reserved IP of the doorbell")
    parser.add_argument("--ha-origin", default=EXAMPLE_ORIGIN,
                        help="Exact HA browser origin for optional extended-view iframe")
    parser.add_argument("--timezone", choices=TZ, default="utc")
    parser.add_argument("--output", type=Path, default=ROOT/"install")
    args = parser.parse_args()
    try:
        print("Installation generated:", generate(args.ha_ip, args.doorbell_ip,
              args.ha_origin, args.timezone, args.output))
    except (OSError, ValueError) as e:
        parser.error(str(e))

if __name__ == "__main__":
    main()
