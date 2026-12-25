"""V37.1 native visual observations and wake-time timestamp requests."""
import json, os, re, threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

OPTIONS=("Native","On","Off")
CODE={"On":1,"Off":0}
LED={0:"Off",1:"On"}
NIGHT={1:"Auto",3:"Off",4:"On"}
FLICKER={0:"Off",1:"50 Hz",2:"60 Hz"}
IR={0:"Day",1:"Infrared night",2:"White-light night",3:"Transition"}

def parse(path):
    u=urlsplit(path)
    result=u.path=="/visual_result"
    if u.path not in ("/visual","/visual_result"):raise ValueError("path")
    fields={"run","uptime","actual","outcome"} if result else {"run","uptime","values"}
    q=parse_qs(u.query,strict_parsing=True,max_num_fields=4)
    if set(q)!=fields or any(len(v)!=1 for v in q.values()):raise ValueError("fields")
    q={k:v[0] for k,v in q.items()}
    if not re.fullmatch(r"[0-9]{1,10}",q["run"]) or not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,6})?",q["uptime"]):raise ValueError("syntax")
    run=int(q["run"]);up=float(q["uptime"])
    if not (0<run<=2**31 and 0<=up<120):raise ValueError("range")
    if result:
        if q["actual"] not in ("0","1","2") or q["outcome"] not in ("verified","failed"):raise ValueError("result")
        return run,up,int(q["actual"]),q["outcome"]
    if not re.fullmatch(r"[0-9]{1,10}(?:,[0-9]{1,10}){7}",q["values"]):raise ValueError("values")
    values=tuple(map(int,q["values"].split(",")))
    if any(v>255 for v in values[:4]) or any(v>4294967295 for v in values[4:7]) or values[7] not in (0,1,2):raise ValueError("range")
    return run,up,values,None

def discovery(base):
    entries=[("select","watermark_mode",{"name":"Timestamp watermark request","icon":"mdi:clock-outline","options":list(OPTIONS),
         "state_topic":base+"/visual/selected","command_topic":base+"/visual/set","optimistic":False,"retain":False})]
    for key,name,field,icon in (
      ("status_led_reported","Status LED preference","status_led","mdi:led-on"),
      ("night_mode_reported","Night vision preference","night_mode","mdi:weather-night"),
      ("ir_state","Last observed night vision","ir_state","mdi:weather-night"),
      ("watermark_reported","Last observed timestamp overlay","watermark","mdi:clock-outline"),
      ("anti_flicker_reported","Anti-flicker preference","anti_flicker","mdi:lightbulb-outline"),
      ("visual_status","Visual setting status","status","mdi:sync")):
        cfg={"name":name,"icon":icon,"state_topic":base+"/visual/state","value_template":"{{ value_json."+field+" }}"}
        if key=="visual_status":cfg["json_attributes_topic"]=base+"/visual/state"
        entries.append(("sensor",key,cfg))
    return entries

class Control:
    def __init__(self,base,publish,log,path):
        self.base=base;self.publish=publish;self.log=log;self.path=Path(path);self.lock=threading.Lock()
        self.desired="Native";self.values=None;self.actual=2;self.key=None;self.granted=None;self.updated=None
        self.status="Waiting for wake"
        try:
            val=json.loads(self.path.read_text())["desired"]
            if val in OPTIONS:self.desired=val
        except FileNotFoundError:pass
        except (OSError,ValueError,KeyError,TypeError) as e:self.log("Visual saved selection unavailable:",e)
    def _emit(self):
        v=self.values
        data=dict(status=self.status,desired=self.desired,run=self.key[0] if self.key else None,updated_at=self.updated,
            native_values=v,status_led=LED.get(v[0],"Unknown") if v else "Unknown",
            night_mode=NIGHT.get(v[1],"Unknown") if v else "Unknown",
            ir_state=IR.get(v[5],"Unknown") if v else "Unknown",
            watermark=LED.get(self.actual,"Unknown"),
            watermark_preference=LED.get(v[2],"Unknown") if v else "Unknown",
            anti_flicker=FLICKER.get(v[3],"Unknown") if v else "Unknown",
            active_night_mode=NIGHT.get(v[4],"Unknown") if v else "Unknown",
            light_sensor_raw=v[6] if v else None)
        self.publish(self.base+"/visual/selected",self.desired,True)
        self.publish(self.base+"/visual/state",data,True)
    def announce(self):
        with self.lock:self._emit()
    def select(self,value):
        if value not in OPTIONS:return False
        with self.lock:
            try:
                p=self.path.with_suffix(".tmp")
                with p.open("w") as f:json.dump({"desired":value},f);f.flush();os.fsync(f.fileno())
                os.replace(p,self.path)
            except OSError as e:
                self.log("Visual selection storage failed:",e);return False
            self.desired=value
            self.status="Native on next wake" if value=="Native" else "Queued for next wake"
            self._emit()
            self.log("VISUAL request",value)
            return True
    def observe(self,key,values):
        with self.lock:
            if key==self.key:return b"KEEP\n" # one grant, no repeat native packets
            self.key=key;self.values=list(values);self.actual=values[7];self.granted=None
            self.updated=datetime.now(timezone.utc).isoformat(timespec="seconds")
            requested=CODE.get(self.desired)
            command=b"KEEP\n"
            if requested is None:self.status="Native; observed on wake"
            elif self.actual not in (0,1):self.status="Media flag unavailable; no change"
            elif self.actual==requested:self.status="Already matches on wake"
            elif values[2] not in (0,1):self.status="Unexpected native preference; no change"
            else:
                self.granted=requested;self.status="Requested; awaiting readback";command=f"{requested}\n".encode()
            self._emit()
            self.log("VISUAL observed",key[0],values,"request",self.desired,"status",self.status)
            return command
    def result(self,key,actual,outcome):
        with self.lock:
            if self.key!=key or self.granted is None:return False
            if outcome=="verified" and actual!=self.granted:return False
            self.actual=actual;self.updated=datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.status=("Readback verified" if outcome=="verified" else "Change not confirmed") if CODE.get(self.desired)==self.granted else "Queued for next wake"
            self.granted=None
            self._emit()
            self.log("VISUAL result",key[0],outcome,"actual",actual)
            return True
