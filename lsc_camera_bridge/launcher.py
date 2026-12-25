"""One add-on, isolated model processes. Fail closed on bad configuration."""
import json,os,signal,subprocess,sys,time
from pathlib import Path
from settings import validate

def main():
    options=json.loads(Path("/data/options.json").read_text())
    door,solar=validate(options)
    children=[]
    stopping=False
    def stop(*_):
        nonlocal stopping
        stopping=True
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,stop)
    def launch(kind,script,config):
        # Pass private generated options via a mode-0600 file, not arguments/logs.
        path=Path(f"/data/{kind}_runtime.json")
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        os.fchmod(fd,0o600)
        with os.fdopen(fd,"w") as f:json.dump(config,f)
        env={**os.environ,"LSC_OPTIONS":str(path)}
        children.append((kind,subprocess.Popen([sys.executable,"-u",str(Path(__file__).parent/script)],env=env,start_new_session=True)))
        print("Started",kind,flush=True)
    try:
        if door:launch("doorbell","doorbell/bridge.py",door)
        if solar:launch("solar","solar/multi.py",solar)
        print("LSC Camera Bridge 0.1.0:",int(bool(door)),"doorbell,",len(solar),"IPC271 camera(s)",flush=True)
        while not stopping:
            for name,p in children:
                if p.poll() is not None:raise RuntimeError(f"{name} worker exited ({p.returncode}); stopping bridge; check preceding logs")
            time.sleep(.25)
    finally:
        for _,p in children:
            if p.poll() is None:p.terminate()
        deadline=time.monotonic()+25
        for _,p in children:
            try:p.wait(timeout=max(0,deadline-time.monotonic()))
            except subprocess.TimeoutExpired:pass
        # Regardless of worker exit, stop any orphaned FFmpeg/MediaMTX in its own group.
        for _,p in children:
            try:os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            p.wait()
if __name__=="__main__":main()
