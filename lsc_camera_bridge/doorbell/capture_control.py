"""Requested minimum PIR awake window, granted only for a natural live wake."""
import json,os,re,threading
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
OPTIONS=(25,30,45,60,90)
def parse(path):
    u=urlsplit(path)
    result=u.path=="/capture_result"
    if u.path not in ("/capture","/capture_result"):raise ValueError("path")
    q=parse_qs(u.query,strict_parsing=True,max_num_fields=4)
    if set(q)!=({"run","uptime","limit","result"} if result else {"run","uptime"}) or any(len(v)!=1 for v in q.values()):raise ValueError("fields")
    v={k:x[0] for k,x in q.items()}
    if not re.fullmatch(r"[0-9]{1,10}",v["run"]) or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?",v["uptime"]):raise ValueError("syntax")
    run=int(v["run"]);up=float(v["uptime"])
    if not (0<run<=2**31 and 0<=up<120):raise ValueError("range")
    if not result:return run,up,None,None
    if not re.fullmatch(r"[0-9]{1,3}",v["limit"]) or not 25<=int(v["limit"])<=120 or v["result"] not in ("applied","default","covered","failed"):raise ValueError("result")
    return run,up,int(v["limit"]),v["result"]

def discovery(base):
    return [
        ("select","capture_window",{"name":"PIR recording window","icon":"mdi:timer-outline","options":[str(x) for x in OPTIONS],
          "state_topic":base+"/capture/selected","command_topic":base+"/capture/set","optimistic":False,"retain":False}),
        ("sensor","capture_applied",{"name":"Last PIR awake window","icon":"mdi:timer-check","unit_of_measurement":"s",
          "state_topic":base+"/capture/state","value_template":"{{ value_json.applied if value_json.applied is not none else 'unknown' }}"}),
        ("sensor","capture_status",{"name":"PIR recording window status","icon":"mdi:sync",
          "state_topic":base+"/capture/state","value_template":"{{ value_json.status }}",
          "json_attributes_topic":base+"/capture/state"}),
    ]

class Control:
    def __init__(self,base,publish,log,path):
        self.base=base;self.publish=publish;self.log=log;self.path=Path(path);self.lock=threading.Lock()
        self.desired=25;self.applied=None;self.last_run=None;self.granted=None;self.key=None
        self.status="Waiting for PIR wake"
        try:
            n=json.loads(self.path.read_text())["desired"]
            if type(n) is int and n in OPTIONS:self.desired=n
        except FileNotFoundError:pass
        except (OSError,ValueError,KeyError,TypeError) as e:self.log("Capture saved selection unavailable:",e)
    def _emit(self):
        self.publish(self.base+"/capture/selected",str(self.desired),True)
        self.publish(self.base+"/capture/state",dict(desired=self.desired,applied=self.applied,
              status=self.status,run=self.last_run,granted=self.granted),True)
    def announce(self):
        with self.lock:self._emit()
    def select(self,value):
        if value not in OPTIONS:return False
        with self.lock:
            try:
                p=self.path.with_suffix(".tmp")
                with p.open("w") as f:json.dump({"desired":value},f);f.flush();os.fsync(f.fileno())
                os.replace(p,self.path)
            except OSError as e:self.log("Capture selection storage failed:",e);return False
            self.desired=value;self.status="Queued for next PIR wake";self._emit()
            self.log("CAPTURE requested",value,"seconds (next PIR wake)")
            return True
    def grant(self,key):
        # key is the bridge's immutable boot record, not just the SD run number.
        with self.lock:
            if key!=self.key:
                self.key=key;self.last_run=key[0];self.granted=self.desired
                self.status="Granted; awaiting result"
                self._emit()
                self.log("CAPTURE granted",self.granted,"seconds run",self.last_run)
            return (str(self.granted)+"\n").encode()
    def result(self,key,limit,result):
        with self.lock:
            if key!=self.key or self.granted is None:return False
            if result=="applied" and limit!=self.granted:return False
            if result=="default" and (self.granted!=25 or limit!=25):return False
            if result=="covered" and limit<self.granted:return False
            if result=="failed":
                self.status="Extension not confirmed"
                self.applied=None
            else:
                self.applied=limit
                self.status=("Queued for next PIR wake" if self.desired!=self.granted else
                  {"applied":"Window committed","default":"Native default","covered":"Covered by ring / viewing"}[result])
            self._emit()
            self.log("CAPTURE result",result,"limit",limit,"run",self.last_run)
            return True
