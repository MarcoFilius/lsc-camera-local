"""Wake-time PIR sensitivity requests; command state differs from observed native RAM."""
import json, re, threading, os
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit,parse_qs

LABEL={0:"High",1:"Medium",2:"Low"}
CODES={v:k for k,v in LABEL.items()}
OPTIONS=["Low","Medium","High"]
def safe(values):
    return tuple(values[:5])==(1,15,0,3,0) and values[5] in LABEL and tuple(values[6:])==(1,0)

def parse(path):
    u=urlsplit(path)
    if u.path not in ("/pir","/pir_result"):raise ValueError("path")
    q=parse_qs(u.query,strict_parsing=True,max_num_fields=3)
    if set(q)!={"run","bytes","uptime"} or any(len(v)!=1 for v in q.values()):raise ValueError("fields")
    s={k:v[0] for k,v in q.items()}
    if not re.fullmatch(r"[0-9]{1,10}",s["run"]) or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?",s["uptime"]):raise ValueError("syntax")
    if not re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{1,3}){7}",s["bytes"]):raise ValueError("bytes")
    run=int(s["run"]); up=float(s["uptime"]); values=tuple(map(int,s["bytes"].split(",")))
    if not (0<run<=2**31 and 0<=up<1e8 and all(0<=v<=255 for v in values)):raise ValueError("range")
    return run,up,values

def discovery(base):
    return [
        ("select","pir_sensitivity",{"name":"PIR sensitivity","icon":"mdi:motion-sensor","options":OPTIONS,
          "command_topic":base+"/pir/set","state_topic":base+"/pir/selected","optimistic":False,"retain":False}),
        ("sensor","pir_reported",{"name":"PIR reported sensitivity","icon":"mdi:motion-sensor",
          "state_topic":base+"/pir/state","value_template":"{{ value_json.reported }}"}),
        ("sensor","pir_status",{"name":"PIR setting status","icon":"mdi:sync",
          "state_topic":base+"/pir/state","value_template":"{{ value_json.status }}",
          "json_attributes_topic":base+"/pir/state"}),
    ]

class Control:
    def __init__(self,base,publish,log,path):
        self.base=base;self.publish=publish;self.log=log;self.path=Path(path)
        self.lock=threading.Lock();self.desired=None;self.reported=None
        self.status="Waiting for wake";self.last_run=None;self.updated=None;self.values=None;self.phase=None
        try:
            v=json.loads(self.path.read_text())["desired"]
            if v in CODES:self.desired=v
        except FileNotFoundError:pass
        except (OSError,ValueError,KeyError,TypeError) as e:self.log("PIR saved selection unavailable:",e)
    def _emit(self):
        selected=self.desired or self.reported
        if selected in CODES:self.publish(self.base+"/pir/selected",selected,True)
        self.publish(self.base+"/pir/state",dict(desired=self.desired,reported=self.reported or "Unknown",
            status=self.status,run=self.last_run,updated_at=self.updated,native_bytes=self.values),True)
    def announce(self):
        with self.lock:self._emit()
    def select(self,value):
        if value not in CODES:return False
        with self.lock:
            try:
                temp=self.path.with_suffix(".tmp")
                with temp.open("w") as f:
                    json.dump({"desired":value},f);f.flush();os.fsync(f.fileno())
                os.replace(temp,self.path)
            except OSError as e:
                self.log("PIR selection storage failed:",e);return False
            self.desired=value
            # A previous read is not proof of application of a new command.
            self.status="Queued for next wake"
            self._emit()
            self.log("PIR requested",value,"(next wake)")
            return True
    def observe(self,run,up,values,result=False):
        with self.lock:
            # Result is informational only. Ignore unmatched results.
            if result and self.last_run!=run:return b"KEEP\n"
            self.last_run=run;self.values=list(values)
            self.reported=LABEL.get(values[5]) if values[0]==1 else None
            self.updated=datetime.now(timezone.utc).isoformat(timespec="seconds")
            command=b"KEEP\n"
            if not safe(values):
                self.status="Unexpected native settings - no write"
            elif self.desired is None:self.status="Observed on wake"
            elif self.desired!=self.reported:
                self.status="Pending / next wake"
                if not result and up<15:command=(str(CODES[self.desired])+"\n").encode()
            elif result:self.status="RAM verified; next wake checks"
            else:self.status="Matches on wake"
            self.phase="result" if result else "wake"
            self._emit()
            self.log("PIR",self.phase,"run",run,"reported",self.reported,"desired",self.desired,"status",self.status)
            return command
