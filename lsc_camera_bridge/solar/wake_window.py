"""One automatic per-PIR native timer derived from the verified native duration.
No independent awake setting and no flash write in the runtime window path.
"""
import json,os,re,threading
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

# Startup loss measured ~6–7s. Add 10s; never shorten stock 25s.
POLICY={15:25,20:30,30:40,45:55,60:70,90:100}
CHOICES=tuple(str(n) for n in POLICY.values())
RESULTS=("applied","native","refused")
def parse(path):
    u=urlsplit(path)
    if u.path not in ("/ipc271/window_probe","/ipc271/window_result"):raise ValueError("path")
    result=u.path.endswith("_result")
    keys={"run","uptime","limit","result"} if result else {"run","uptime","cause","start"}
    q=parse_qs(u.query,strict_parsing=True,max_num_fields=4)
    if set(q)!=keys or any(len(v)!=1 for v in q.values()):raise ValueError("fields")
    q={k:v[0] for k,v in q.items()}
    if not re.fullmatch(r"[1-9][0-9]{0,8}",q["run"]) or not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,6})?",q["uptime"]):raise ValueError("syntax")
    run,up=int(q["run"]),float(q["uptime"])
    if not 0<=up<120:raise ValueError("uptime")
    if result:
        if q["limit"] not in CHOICES or q["result"] not in RESULTS:raise ValueError("result")
        return "result",run,up,int(q["limit"]),q["result"]
    if q["cause"] not in ("0","129","147") or not re.fullmatch(r"(?:[0-9]|1[0-5])",q["start"]):raise ValueError("probe")
    return "probe",run,up,int(q["cause"]),int(q["start"])

def discovery(base):
    state=base+"/window/state"
    yield "sensor","motion_window_reported",{"name":"Last verified motion monitor limit","unit_of_measurement":"s","state_topic":state,"value_template":"{{ value_json.reported if value_json.reported is not none else 'unknown' }}"}
    yield "sensor","motion_window_status",{"name":"Recording timing status","state_topic":state,"value_template":"{{ value_json.status }}","json_attributes_topic":state}

class Window:
    def __init__(self,base,publish,log,path,control=None):
        self.base=base;self.publish=publish;self.log=log;self.path=Path(path);self.lock=threading.Lock();self.control=control
        self.last_run=0;self.grant=None;self.reported=None;self.requested=None;self.status="Automatic timing — awaiting PIR";self.disabled=False
        try:
            q=json.loads(self.path.read_text())
            if type(q["last_run"]) is not int or not 0<=q["last_run"]<=999999999:raise ValueError("state")
            # Retain anti-replay high-water mark across upgrades; ignore old manual selection.
            self.last_run=q["last_run"]
        except FileNotFoundError:pass
        except (ValueError,TypeError,KeyError,OSError) as exc:
            self.disabled=True;self.status="Invalid timing policy — no extension";self.log("Window state refused",exc)
    def high_water(self):
        with self.lock:return self.last_run
    def _save(self):
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            t=self.path.with_suffix(".tmp")
            with t.open("w") as f:
                # Keep a native 25s fallback selection for rollback to v0.5.0.
                json.dump({"selection":"25","last_run":self.last_run},f);f.flush();os.fsync(f.fileno())
            os.replace(t,self.path)
            fd=os.open(str(self.path.parent),os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
            return True
        except OSError as exc:
            self.disabled=True;self.status="Timing policy storage failed — no extension";self.log("Window state save failed",exc);return False
    def _emit(self):
        self.publish(self.base+"/window/state",{"requested":self.requested,"reported":self.reported,"status":self.status,"wake_run":self.last_run,"grant":self.grant},True)
    def announce(self):
        with self.lock:self._emit()
    def observe(self,run,up,cause,start):
        context=self.control.wake_context(run) if self.control is not None else None
        with self.lock:
            if self.disabled or cause!=147 or not 0<=start<=15 or not start<=up<min(23,start+23):
                return b"KEEP\n"
            if run<=self.last_run:
                if run<self.last_run:
                    self.status="Wake counter stale — no extension";self._emit()
                self.log("IPC271 window refused",run,"duplicate/stale counter; must exceed",self.last_run)
                return b"KEEP\n"
            self.last_run=run;self.grant=None;self.reported=None;self.requested=None
            if context is not None and context["cause"]==147:self.requested=context["duration"]
            target=POLICY.get(self.requested)
            if target is None or start+target>120:
                self.status=("120 s recording not yet supported; choose 15–90 s" if self.requested==120
                    else "No verified supported native recording duration — no extension")
                self._save();self._emit()
                self.log("IPC271 window refused",run,self.status);return b"KEEP\n"
            self.grant={"run":run,"up":up,"start":start,"limit":target,"recording_seconds":self.requested}
            self.status="Native limit verified" if target==25 else "Automatic extension granted; awaiting readback"
            if target==25:self.reported=25
            ok=self._save();self._emit()
            reply=f"WINDOW {run} {target}\n".encode() if ok else b"KEEP\n"
            self.log("IPC271 window",run,"start",start,"uptime",up,"recording",self.requested,"limit",target,"reply",reply.decode().strip())
            return reply
    def result(self,run,up,limit,status):
        with self.lock:
            g=self.grant
            if not g or g.get("result") or run!=g["run"] or not g["up"]<=up<min(25,g["start"]+25):return False
            if status=="applied" and (limit!=g["limit"] or limit==25):return False
            if status=="native" and (limit!=25 or g["limit"]!=25):return False
            if status=="refused" and limit!=25:return False
            g["result"]=status
            if status=="refused":self.reported=None;self.status="Extension refused — no retry on this wake"
            else:self.reported=limit;self.status="Native limit verified" if status=="native" else "Automatic runtime extension verified"
            self._emit();self.log("IPC271 window result",run,status,"limit",limit,"uptime",up)
            return True
