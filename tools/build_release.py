#!/usr/bin/env python3
"""Build three independently selectable assets plus a clean source snapshot."""
import argparse
import hashlib
from pathlib import Path
import zipfile
import sys
sys.dont_write_bytecode = True
from audit_release import ROOT, MANIFEST, verify

TAG = "v0.1.0-beta.1"

def archive(output, members):
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for src, name in sorted(members, key=lambda x:x[1]):
            path = ROOT / src
            info = zipfile.ZipInfo(name, (2026,12,23,0,0,0))
            info.create_system = 3
            # ARM helpers and shell scripts are executable on extraction.
            mode = 0o755 if path.stat().st_mode & 0o111 or name.endswith((".sh","_arm",".original",".v233")) else 0o644
            info.external_attr = (0o100000 | mode) << 16
            z.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    out = parser.parse_args().output.resolve()
    if out == ROOT or ROOT in out.parents:
        parser.error("output must be outside the public source checkout")
    names = verify()
    out.mkdir(parents=True, exist_ok=False)
    assets = []
    bridge = out / f"LSC-Camera-Bridge-{TAG}.zip"
    members = [(n,"HAOS/"+n) for n in names if n.startswith("lsc_camera_bridge/")]
    members += [(n,n) for n in names if n.startswith(("dashboards/","docs/")) or n in ("LICENSE","THIRD-PARTY-NOTICES.md","README.md")]
    archive(bridge,members)
    assets.append(bridge)
    for model,dash in (("IPB217","doorbell"),("IPC271","ipc271-primary")):
        prefix = f"devices/{model}/"
        members = [(n,f"{model}-device/"+n[len(prefix):]) for n in names if n.startswith(prefix) and not n.startswith(prefix+"research/")]
        members += [(n,f"{model}-device/"+n) for n in (f"dashboards/{dash}.yaml","dashboards/make_dashboards.py","docs/PRIVACY.md","docs/BINARY-PROVENANCE.md")]
        asset = out / f"{model}-device-{TAG}.zip"
        archive(asset,members)
        assets.append(asset)
    archive(out / f"lsc-camera-local-source-{TAG}.zip", [(n,"lsc-camera-local/"+n) for n in names+[MANIFEST]])
    (out/"release-SHA256SUMS.txt").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in assets),encoding="utf-8")
    print("Built:", ", ".join(p.name for p in assets))

if __name__ == "__main__":
    main()
