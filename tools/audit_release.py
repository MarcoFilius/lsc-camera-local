#!/usr/bin/env python3
"""Verify the frozen public release. Refuse unreviewed additions, not a generic secret scanner."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "PUBLIC_FILES.sha256"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def allowed_path(name):
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "." in p.parts or "\\" in name:
        return False
    if p.as_posix() != name:
        return False
    forbidden_suffix = {".bin", ".img", ".dump", ".db", ".log", ".pcap", ".pem", ".key", ".sqlite", ".zip", ".7z", ".tar", ".gz", ".mp4", ".jpg", ".jpeg", ".png", ".webp", ".wav"}
    forbidden_names = {"wifi.txt", "ipc271_wifi.txt", "options.json", "secrets.yaml", ".env", "config_wake_run.txt"}
    for part in p.parts:
        lower = part.lower()
        if lower == "private-backup.enabled" and name == "devices/IPB217/enrollment/capture/SD/private-backup.enabled":
            continue
        if lower in forbidden_names or lower.startswith(("app_boot", "app_media", ".env.", "private_")) or "recovery" in lower or "flash_dump" in lower or lower in {"recordings", "snapshots", "generated", "backup", "backups", "output", "dist"}:
            return False
    return p.suffix.lower() not in forbidden_suffix

def verify(root=ROOT):
    manifest = {}
    for line in (root / MANIFEST).read_text(encoding="utf-8").splitlines():
        content_hash, name = line.split("  ", 1)
        if not re.fullmatch(r"[a-f0-9]{64}", content_hash) or not allowed_path(name) or name in manifest or name == MANIFEST:
            raise ValueError(f"Invalid manifest entry: {name}")
        manifest[name] = content_hash
    actual = set()
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if rel.parts[0] == ".git":
            continue
        if path.is_symlink():
            raise ValueError(f"Symlink refused: {rel}")
        if path.is_file() and rel.as_posix() != MANIFEST:
            actual.add(rel.as_posix())
    if actual != set(manifest):
        raise ValueError(f"Missing: {sorted(set(manifest)-actual)}; unexpected: {sorted(actual-set(manifest))}")
    binaries = json.loads((root / "PUBLIC_BINARIES.json").read_text(encoding="utf-8"))
    seen = set()
    for name, expected in manifest.items():
        data = (root / name).read_bytes()
        if sha(data) != expected:
            raise ValueError(f"Checksum mismatch: {name}")
        if name in binaries:
            seen.add(name)
            item = binaries[name]
            if item["sha256"] != expected:
                raise ValueError(f"Binary checksum mismatch: {name}")
            if item["kind"] == "ARM helper":
                if data[:6] != b"\x7fELF\x01\x01" or int.from_bytes(data[18:20],"little") != 40 or len(data)>65536:
                    raise ValueError(f"Unexpected ELF: {name}")
            elif item["kind"] != "Synthetic A-law test tone":
                raise ValueError(f"Unrecognized binary: {name}")
        else:
            if b"\x00" in data or data.startswith(b"\x7fELF"):
                raise ValueError(f"Unapproved binary: {name}")
            data.decode("utf-8")
    if seen != set(binaries):
        raise ValueError("Binary inventory does not match manifest")
    config = (root / "lsc_camera_bridge/config.yaml").read_text()
    for key in ["mqtt_username", "mqtt_password"]:
        if not re.search(r'^  '+key+r':\s*(?:""|\'\')\s*$', config, re.M):
            raise ValueError(f"Default {key} must be empty")
    print(f"PASS: {len(manifest)} reviewed files, {len(binaries)} approved binary files, full SHA-256 verification")
    return sorted(manifest)

if __name__ == "__main__":
    try:
        verify()
    except Exception as e:
        sys.exit(f"FAIL: {e}")
