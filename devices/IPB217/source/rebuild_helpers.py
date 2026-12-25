#!/usr/bin/env python3
"""Rebuild Python-generated helper ELFs in an isolated temporary directory.
Compare with shipped files. Never write to a mounted SD or device.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
ref = root/"template/SD"
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    shutil.copytree(root/"source", stage/"source",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (stage/"SD").mkdir()
    shutil.copyfile(stage/"source/read_status_arm.v233", stage/"SD/read_boot_arm")
    for script, args in [
        ("build_probes.py", []), ("build_state_probes.py", []),
        ("build_hold.py", []), ("build_pref.py", []),
        ("build_battery.py", []), ("build_pir.py", []),
        ("build_visual.py", []), ("build_osd.py", []),
        *[("build_pir_set.py", [str(a),str(b)]) for a in range(3) for b in range(3) if a!=b]
    ]:
        subprocess.run([sys.executable, str(stage/"source"/script), *args],check=True)
    files=list((stage/"SD").glob("*_arm"))
    for p in files:
        if p.read_bytes() != (ref/p.name).read_bytes():
            raise SystemExit(f"Mismatch: {p.name}")
    print(f"PASS: {len(files)} helper ELFs match the template byte-for-byte.")
