#!/usr/bin/env python3
"""Verify the frozen bridge-only public file set; fail closed on unknown files."""
import hashlib
from pathlib import Path, PurePosixPath
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
MANIFEST="PUBLIC_FILES.sha256"
TONE="lsc_camera_bridge/doorbell/test.alaw"
def digest(b):
    return hashlib.sha256(b).hexdigest()
def verify(root=ROOT):
    files={}
    for line in (root/MANIFEST).read_text().splitlines():
        h,n=line.split("  ",1)
        p=PurePosixPath(n)
        if p.is_absolute() or ".." in p.parts or n!=p.as_posix() or n==MANIFEST or n in files or not re.fullmatch(r"[a-f0-9]{64}",h):
            raise ValueError(f"Bad manifest entry: {n}")
        if p.parts[0] not in {"lsc_camera_bridge","dashboards","docs","devices","tests","tools","repository.yaml","README.md","LICENSE","THIRD-PARTY-NOTICES.md",".gitignore",".gitattributes"}:
            raise ValueError(f"Unapproved path: {n}")
        if p.parts[0]=="devices" and (len(p.parts)!=3 or p.parts[1] not in {"IPB217","IPC271"} or p.name!="README.md"):
            raise ValueError(f"Device-side material is excluded: {n}")
        files[n]=h
    actual=set()
    for p in root.rglob("*"):
        rel=p.relative_to(root)
        if rel.parts[0]==".git":continue
        if p.is_symlink():raise ValueError(f"Symlink refused: {rel}")
        if p.is_file() and rel.as_posix()!=MANIFEST:actual.add(rel.as_posix())
    if actual!=set(files):
        raise ValueError(f"Unexpected: {sorted(actual-set(files))}; missing: {sorted(set(files)-actual)}")
    for n,h in files.items():
        data=(root/n).read_bytes()
        if digest(data)!=h:raise ValueError(f"Checksum mismatch: {n}")
        if n!=TONE:
            if b"\x00" in data or data.startswith(b"\x7fELF"):raise ValueError(f"Unapproved binary: {n}")
            data.decode("utf-8")
    config=(root/"lsc_camera_bridge/config.yaml").read_text()
    for field in ("mqtt_username","mqtt_password"):
        if not re.search(r'^  '+field+r':\s*""\s*$',config,re.M):raise ValueError(f"Nonempty {field}")
    print(f"PASS: {len(files)} reviewed bridge files, one approved synthetic tone, no device firmware or camera-side binaries")
    return sorted(files)
if __name__=="__main__":
    try:verify()
    except Exception as exc:sys.exit(f"FAIL: {exc}")
