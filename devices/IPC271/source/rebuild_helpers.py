"""Rebuild supplied ARM helpers in a disposable directory and compare bytes."""
from pathlib import Path
import shutil,subprocess,sys,tempfile
root=Path(__file__).resolve().parents[1]
ref=root/"SD/provision_probe"
with tempfile.TemporaryDirectory() as tmp:
    stage=Path(tmp)
    shutil.copytree(root/"source",stage/"source",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    out=stage/"SD/provision_probe";out.mkdir(parents=True)
    for name in ("build_probes","build_camera_probe","build_config","build_hold","build_pref","build_battery","build_stream","build_speaker"):
        subprocess.run([sys.executable,str(stage/"source"/(name+".py"))],check=True)
    for file in sorted(ref.iterdir()):
        if not (out/file.name).is_file() or file.read_bytes()!=(out/file.name).read_bytes():
            raise SystemExit("Mismatch: "+file.name)
    print("PASS:",len(list(ref.iterdir())),"project helpers reproduced byte-for-byte")
