"""Last-known read-only IPC271 OSLINK battery report, independent of AV."""
import json,re,threading,os
from datetime import datetime,timezone
from pathlib import Path
DEFAULT=(4025,4000,3975,3950,3925,3887,3850,3825,3800,3775,3750,3725,3700,3650,3600,3550,3500,3450,3400,3300)
NATIVE=(3970,3955,3940,3925,3910,3895,3875,3855,3835,3815,3800,3785,3770,3755,3740,3717,3687,3642,3592,3400)
TABLES={1:DEFAULT,2:NATIVE}
MODES={1:"charging",2:"full",3:"discharging"}
def percent(mv,table):
    if table not in TABLES:return None
    return next((100-5*i for i,t in enumerate(TABLES[table]) if mv>t),5)
def parse(path):
    m=re.fullmatch(r"/ipc271/battery\?run=([1-9][0-9]{0,8})&uptime=([0-9]{1,3}(?:\.[0-9]{1,6})?)&mv=([0-9]{1,4})&secondary=([0-9]{1,10})&flags=([0-9]{1,3})&table=([012])",path)
    if not m:raise ValueError("battery syntax")
    run,up,mv,secondary,flags,table=int(m[1]),float(m[2]),int(m[3]),int(m[4]),int(m[5]),int(m[6])
    if not (0<=up<23 and 2500<=mv<=5000 and 0<=secondary<=0xffffffff and 0<=flags<=255):
        raise ValueError("battery range")
    return dict(run=run,uptime=up,mv=mv,secondary=secondary,flags=flags,table=table)
def payload(row):
    return {**row,"percent":percent(row["mv"],row["table"]),"voltage":row["mv"]/1000,
            "power_mode":MODES.get(row["flags"]&3,"unknown"),
            "calibration":{0:"unknown",1:"firmware default",2:"native callback"}[row["table"]],
            "updated_at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
def discovery(base):
    topic=base+"/battery"
    common=dict(state_topic=topic,json_attributes_topic=topic)
    return [
        ("sensor","battery",dict(common,name="Battery level (estimated)",device_class="battery",unit_of_measurement="%",state_class="measurement",value_template="{{ value_json.percent if value_json.percent is not none else 'unknown' }}")),
        ("sensor","battery_voltage",dict(common,name="Battery voltage",device_class="voltage",unit_of_measurement="V",state_class="measurement",suggested_display_precision=3,value_template="{{ value_json.voltage }}")),
        ("sensor","battery_power",dict(common,name="Battery power status",icon="mdi:power-plug-battery",value_template="{{ value_json.power_mode }}")),
        ("sensor","battery_updated",dict(common,name="Last battery update",device_class="timestamp",value_template="{{ value_json.updated_at }}")),
    ]
class Battery:
    def __init__(self,base,publish,log,path):
        self.topic=base+"/battery";self.publish=publish;self.log=log;self.path=Path(path);self.lock=threading.Lock();self.last=None
        try:
            d=json.loads(self.path.read_text())
            row=parse("/ipc271/battery?run={run}&uptime={uptime}&mv={mv}&secondary={secondary}&flags={flags}&table={table}".format(**d))
            stamp=datetime.fromisoformat(d["updated_at"])
            if stamp.tzinfo is None:raise ValueError("timestamp")
            self.last={**payload(row),"updated_at":d["updated_at"]}
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError) as e:
            self.log("IPC271 battery cache not loaded",str(e))
    def high_water(self):
        with self.lock:return self.last["run"] if self.last else 0
    def announce(self):
        with self.lock:
            if self.last is not None:self.publish(self.topic,self.last,True)
    def report(self,row):
        with self.lock:
            if self.last:
                if row["run"]<self.last["run"]:return False
                if row["run"]==self.last["run"]:
                    # Retries must be identical and never alter the timestamp.
                    return all(self.last[k]==v for k,v in row.items())
            data=payload(row)
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.path.with_suffix(".tmp")
                with tmp.open("w") as f:
                    json.dump(data,f);f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.path)
            except OSError as e:
                self.log("IPC271 battery cache save failed",str(e));return False
            self.last=data
            self.publish(self.topic,data,True)
            self.log("IPC271 battery",row["run"],data["percent"],"%",data["voltage"],"V",data["power_mode"],"flags",row["flags"],"secondary",row["secondary"],"table",row["table"],"uptime",row["uptime"])
            return True
