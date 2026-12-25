"""IPC271 staged settings bridge. Explicit Apply, at most one grant per
request, durable state, independent fresh-wake verification, no retry."""
import json,re,threading,os
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qs
from config_schema import FIELDS,encode,decode

CHOICES={key:list(choices) for key,_,_,choices in FIELDS}
RECORDING_CHOICES=("15","20","30","45","60","90")
NAMES={"pir_sensitivity":"PIR sensitivity","pir_recording_duration":"PIR recording duration (s)",
       "alarm_linkage":"Motion alarm linkage","white_light_mode":"Manual white light mode",
       "night_mode":"Night mode","watermark":"Watermark","anti_flicker":"Anti-flicker",
       "flip":"Flip","mirror":"Mirror","status_led":"Working status LED preference"}
CAUSE={0:"Power on",129:"Motion candidate",147:"Motion"}
RESULT={"verified":"Native save and live readback verified; waiting for fresh wake",
        "refused":"Camera refused the save; inspect logs — no retry",
        "mismatch":"Flash readback mismatch — no retry",
        "flash_verified_ram_uncertain":"Flash verified; RAM sync uncertain — inspect logs"}
EDITABLE={"idle","confirmed","cancelled","noop"}
LOCKED={"refused","mismatch","flash_verified_ram_uncertain","uncertain","observed_after_grant"}
STATE=EDITABLE|LOCKED|{"queued","granted","verified"}
def parse(path):
    u=urlsplit(path)
    if u.path not in ("/ipc271/config_v2_probe","/ipc271/config_v2_result"):raise ValueError("path")
    result=u.path.endswith("_result")
    keys={"run","request","uptime","result"} if result else {"run","uptime","cause","values"}
    q=parse_qs(u.query,strict_parsing=True,max_num_fields=4)
    if set(q)!=keys or any(len(v)!=1 for v in q.values()):raise ValueError("fields")
    q={k:v[0] for k,v in q.items()}
    if not re.fullmatch(r"[1-9][0-9]{0,8}",q["run"]) or not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,6})?",q["uptime"]):raise ValueError("syntax")
    run,up=int(q["run"]),float(q["uptime"])
    if not 0<=up<120:raise ValueError("uptime")
    if result:
        if not re.fullmatch(r"[1-9][0-9]{0,7}",q["request"]) or q["result"] not in RESULT:raise ValueError("result")
        return "result",run,up,int(q["request"]),q["result"]
    if q["cause"] not in ("0","129","147") or not re.fullmatch(r"[A-P]{20}",q["values"]):raise ValueError("vector")
    try:values=decode(q["values"])
    except (ValueError,StopIteration,KeyError) as e:raise ValueError("native value") from e
    return "probe",run,up,int(q["cause"]),values

def discovery(base):
    state=base+"/state"
    yield "button","apply",{"name":"Apply staged settings","icon":"mdi:content-save-check","command_topic":base+"/apply","payload_press":"PRESS"}
    yield "button","discard",{"name":"Discard staged / cancel queued","icon":"mdi:cancel","command_topic":base+"/discard","payload_press":"PRESS"}
    yield "sensor","status",{"name":"Configuration save status","icon":"mdi:check-decagram-outline","state_topic":state,
      "value_template":"{{ value_json.status }}","json_attributes_topic":state}
    yield "sensor","ready_time",{"name":"Save result uptime","device_class":"duration","unit_of_measurement":"s","state_topic":state,
      "value_template":"{{ value_json.ready_uptime if value_json.ready_uptime is not none else 'unknown' }}"}
    for key in CHOICES:
        yield "select","stage_"+key,{"name":NAMES[key]+" (staged)","options":["Keep"]+(list(RECORDING_CHOICES) if key=="pir_recording_duration" else CHOICES[key]),
              "state_topic":base+"/staged/"+key,"command_topic":base+"/set/"+key,"icon":"mdi:tune"}
        sensor={"name":NAMES[key]+" (reported)","state_topic":base+"/reported/"+key}
        if key=="pir_recording_duration":
            # Preserve the previous trial sensor's discovery identity AND JSON state.
            # Older HA subscriptions can continue to consume reported_duration.
            sensor.update({"name":"Reported recording duration","unit_of_measurement":"s","icon":"mdi:timer-outline",
                           "state_topic":state,"value_template":"{{ value_json.reported_duration if value_json.reported_duration is not none else 'unknown' }}"})
        yield "sensor",("reported_duration" if key=="pir_recording_duration" else "reported_"+key),sensor

def valid_map(d,complete=False):
    return isinstance(d,dict) and (not complete or set(d)==set(CHOICES)) and all(k in CHOICES and v in CHOICES[k] for k,v in d.items())
class Control:
    def __init__(self,base,publish,log,path):
        self.base=base;self.publish=publish;self.log=log;self.path=Path(path);self.lock=threading.Lock()
        self.request=0;self.min_run=0;self.phase="idle";self.draft={};self.pending={};self.grant=None
        self.reported=None;self.last_run=None;self.cause=None;self.uptime=None;self.ready=None;self.updated=None
        self.status="Ready — stage settings, then press Apply"
        try:
            q=json.loads(self.path.read_text())
            if q["phase"] not in STATE or type(q["request"]) is not int or not 0<=q["request"]<=99999999:raise ValueError("state")
            if not valid_map(q["draft"]) or not valid_map(q["pending"]):raise ValueError("settings")
            g=q["grant"]
            if g is not None:
                if not isinstance(g,dict) or not valid_map(g["baseline"],True) or not valid_map(g["target"],True) or not 1<=g["run"]<=999999999 or not 0<=g["up"]<10 or g["request"]!=q["request"]:raise ValueError("grant")
                if g["target"]!={**g["baseline"],**q["pending"]}:raise ValueError("target")
            if q["phase"] in ("granted","verified") and g is None:raise ValueError("missing grant")
            if type(q["min_run"]) is not int or not 0<=q["min_run"]<=999999999:raise ValueError("min_run")
            self.min_run=q["min_run"];self.phase=q["phase"];self.request=q["request"];self.draft=q["draft"];self.pending=q["pending"];self.grant=g
            self.status=q["status"][:200]
            self.ready=q["ready"]
            if q["phase"]=="queued" and not self.pending:raise ValueError("missing pending")
            if q.get("reported") is not None:
                if not valid_map(q["reported"],True):raise ValueError("reported")
                self.reported=q["reported"]
        except FileNotFoundError:pass
        except (OSError,ValueError,KeyError,TypeError) as e:
            self.phase="refused";self.status="Invalid saved state — no writes";self.log("State refused:",e)
    def _save(self):
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            t=self.path.with_suffix(".tmp")
            with t.open("w") as f:
                json.dump({k:getattr(self,k) for k in ("phase","request","min_run","draft","pending","grant","status","ready","reported")},f)
                f.flush();os.fsync(f.fileno())
            os.replace(t,self.path)
            fd=os.open(str(self.path.parent),os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
            return True
        except OSError as e:
            self.phase="refused";self.status="State storage failed — no further grants";self.log("State save failed:",e);return False
    def _emit(self):
        self.publish(self.base+"/state",{"request_id":self.request,"phase":self.phase,"status":self.status,
            "wake_run":self.last_run,"wake_cause":CAUSE.get(self.cause),"observed_uptime":self.uptime,
            "ready_uptime":self.ready,"reported_duration":int(self.reported["pir_recording_duration"]) if self.reported else None,
            "observed_settings":self.reported,"staged_settings":self.draft,
            "requested_settings":self.pending,"updated_at":self.updated,"grant":self.grant},True)
        for k in CHOICES:
            self.publish(self.base+"/staged/"+k,self.draft.get(k,"Keep"),True)
            self.publish(self.base+"/reported/"+k,self.reported[k] if self.reported else "unknown",True)
    def announce(self):
        with self.lock:self._emit()
    def stage(self,key,value):
        with self.lock:
            if key not in CHOICES or value not in ["Keep"]+CHOICES[key] or self.phase not in EDITABLE or (key=="pir_recording_duration" and value not in ("Keep",*RECORDING_CHOICES)):
                self._emit();return False
            if value=="Keep":self.draft.pop(key,None)
            else:self.draft[key]=value
            self.status=f"{len(self.draft)} staged — press Apply" if self.draft else "Ready — no settings staged"
            ok=self._save();self._emit();return ok
    def apply(self):
        with self.lock:
            if self.phase not in EDITABLE or not self.draft or self.request>=99999999 or self.draft.get("pir_recording_duration")=="120":
                self._emit();return False
            self.request+=1;self.pending=dict(self.draft)
            self.min_run=max(self.min_run,self.last_run or 0,self.grant["run"] if self.grant else 0)
            self.grant=None;self.ready=None
            self.phase="queued";self.status="Queued for next PIR wake"
            ok=self._save();self._emit()
            if ok:self.log("IPC271 request",self.request,"queued",self.pending)
            return ok
    def discard(self):
        with self.lock:
            if self.phase not in EDITABLE|{"queued"}:
                self._emit();return False
            self.draft={};self.pending={};self.grant=None;self.phase="cancelled"
            self.status="Staged / queued settings discarded";ok=self._save();self._emit();return ok
    def observe(self,run,up,cause,values):
        with self.lock:
            if self.last_run is not None and run<self.last_run:return b"KEEP\n"
            if self.grant and run<=self.grant["run"] and self.phase!="granted":return b"KEEP\n"
            self.reported=dict(values);self.last_run=run;self.uptime=up;self.cause=cause
            self.updated=datetime.now(timezone.utc).isoformat(timespec="seconds")
            reply=b"KEEP\n"
            if self.phase=="queued":
                if self.pending.get("pir_recording_duration")=="120":self.status="Legacy 120 s request; discard and choose 15–90 s"
                elif run<=self.min_run:self.status="Awaiting a new camera wake — no duplicate grant"
                elif cause!=147:self.status="Awaiting confirmed PIR wake — no write on cold boot"
                elif up>=10:self.status="Wake too late — still queued, no grant"
                else:
                    changes={k:v for k,v in self.pending.items() if values[k]!=v}
                    if not changes:
                        self.phase="noop";self.status="Requested settings already present — no flash write"
                        self.draft={};self.pending={};self._save()
                    else:
                        self.pending=changes;self.phase="granted"
                        self.grant={"run":run,"request":self.request,"up":up,"baseline":dict(values),"target":{**values,**changes}}
                        self.status="One grant issued — awaiting native readback; no retry"
                        if self._save():reply=f"APPLY {self.request} {run} {encode(changes)}\n".encode()
            elif self.grant and run>self.grant["run"] and self.phase in ("granted","verified","flash_verified_ram_uncertain"):
                if values==self.grant["target"]:
                    if self.phase=="verified":
                        self.phase="confirmed";self.status="Requested settings confirmed in live + primary + backup"
                        self.draft={}
                    else:
                        self.phase="observed_after_grant";self.status="Target observed; original save result uncertain — review"
                else:
                    self.phase="uncertain";self.status="Fresh wake differs from expected target — review; no retry"
                self._save()
            self._emit();self.log("IPC271 wake",run,cause,up,"actual duration",values["pir_recording_duration"],"vector",encode(values),"phase",self.phase,"reply",reply.decode().strip())
            return reply
    def high_water(self):
        with self.lock:
            return max(self.last_run or 0,self.min_run,self.grant["run"] if self.grant else 0)
    def wake_context(self,run):
        # Only the current confirmed native baseline (or verified new live
        # settings on this same wake). Never a staged or cached preference.
        with self.lock:
            if self.last_run!=run or self.cause is None or self.reported is None:
                return None
            duration=int(self.reported["pir_recording_duration"]) if self.phase in EDITABLE|{"queued","verified"} else None
            return {"run":run,"cause":self.cause,"duration":duration}
    def result(self,run,up,request,status):
        with self.lock:
            g=self.grant
            if self.phase!="granted" or not g or g["run"]!=run or g["request"]!=request or not g["up"]<=up<25 or status not in RESULT:
                return False
            self.phase=status;self.ready=up;self.status=RESULT[status]
            if status=="verified":self.reported=dict(g["target"])
            self.updated=datetime.now(timezone.utc).isoformat(timespec="seconds")
            ok=self._save();self._emit();self.log("IPC271 result",run,request,status,"uptime",up,"reported duration",self.reported["pir_recording_duration"] if self.reported else "unknown")
            return ok
