#!/usr/bin/env python3
"""Build a bridge-only manual HA installation archive from reviewed source."""
import argparse,hashlib,sys,zipfile
from pathlib import Path
sys.dont_write_bytecode=True
from audit_release import verify,ROOT
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",required=True,type=Path)
    out=parser.parse_args().output.resolve()
    if out==ROOT or ROOT in out.parents:parser.error("Use an external output directory")
    names=verify()
    out.mkdir(parents=True,exist_ok=False)
    archive=out/"LSC-Camera-Bridge-v0.1.0-beta.1.zip"
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n in names:
            if n.startswith(("lsc_camera_bridge/","dashboards/","docs/","devices/")) or n in {"README.md","LICENSE","THIRD-PARTY-NOTICES.md"}:
                z.write(ROOT/n,"HAOS/"+n if n.startswith("lsc_camera_bridge/") else n)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
    (out/"release-SHA256SUMS.txt").write_text(f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n")
    print("Built",archive.name)
if __name__=="__main__":main()
