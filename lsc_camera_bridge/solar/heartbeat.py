"""Read-only native timer-wake registration. No config, media or window grant."""
import json,re,threading,os,time
from pathlib import Path
from datetime import datetime,timezone

def parse(path):
    m=re.fullmatch(r"/ipc271/timer_wake\?run=([1-9][0-9]{0,8})&uptime=([0-9]{1,3}(?:\.[0-9]{1,6})?)&cause=146",path)
    if not m:raise ValueError("timer syntax")
    run,up=int(m[1]),float(m[2])
    if not 0<=up<23:raise ValueError("timer uptime")
    return run,up

def discovery(base):
    topic=base+"/timer/heartbeat"
    return [
        ("sensor","last_timer_wake",{"name":"Last timer wake","device_class":"timestamp","state_topic":topic,
            "value_template":"{{ value_json.updated_at }}","json_attributes_topic":topic}),
        ("sensor","timer_interval",{"name":"Observed timer wake interval","device_class":"duration","unit_of_measurement":"s","state_topic":topic,
            "value_template":"{{ value_json.interval_seconds if value_json.interval_seconds is not none else 'unknown' }}"}),
    ]

class Heartbeat:
    def __init__(self,base,publish,log,path):
        self.topic=base+"/timer/heartbeat";self.publish=publish;self.log=log;self.path=Path(path);self.lock=threading.Lock()
        self.last=None;self.active=None;self.disabled=False
        try:
            d=json.loads(self.path.read_text())
            run,up=parse("/ipc271/timer_wake?run={run}&uptime={uptime}&cause={cause}".format(**d))
            stamp=datetime.fromisoformat(d["updated_at"])
            interval=d["interval_seconds"]
            if stamp.tzinfo is None or d["cause"]!=146 or (interval is not None and (type(interval) is not int or interval<0)):
                raise ValueError("timer state")
            self.last=dict(run=run,uptime=up,cause=146,mode="timer",updated_at=d["updated_at"],interval_seconds=interval)
        except FileNotFoundError:pass
        except (OSError,ValueError,TypeError,KeyError) as e:
            self.disabled=True;self.log("IPC271 timer state refused",str(e))
    def high_water(self):
        with self.lock:return self.last["run"] if self.last else 0
    def announce(self):
        with self.lock:
            if self.last:self.publish(self.topic,self.last,True)
    def report(self,run,up,floor):
        with self.lock:
            if self.disabled:return False
            now=time.monotonic()
            if self.active and self.active["run"]==run:
                # A lost ACK can be retried only for the identical registration,
                # while the original live wake is still current. No refresh.
                return up==self.active["uptime"] and run>=floor and now<self.active["expires"]
            if run<=max(floor,self.last["run"] if self.last else 0):return False
            stamp=datetime.now(timezone.utc);interval=None
            if self.last:
                elapsed=(stamp-datetime.fromisoformat(self.last["updated_at"])).total_seconds()
                if elapsed>=0:interval=round(elapsed)
            data=dict(run=run,uptime=up,cause=146,mode="timer",updated_at=stamp.isoformat(timespec="seconds"),interval_seconds=interval)
            try:
                self.path.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.path.with_suffix(".tmp")
                with tmp.open("w") as f:
                    json.dump(data,f);f.flush();os.fsync(f.fileno())
                os.replace(tmp,self.path)
                fd=os.open(str(self.path.parent),os.O_RDONLY)
                try:os.fsync(fd)
                finally:os.close(fd)
            except OSError as e:
                self.disabled=True;self.log("IPC271 timer state save failed",str(e));return False
            self.last=data;self.active=dict(run=run,uptime=up,expires=now+max(0,23-up)+2)
            self.publish(self.topic,data,True)
            self.log("IPC271 timer heartbeat",run,"cause 146 uptime",up,"observed interval",interval,"seconds; no AV or window")
            return True
    def battery_current(self,run,up,floor):
        with self.lock:
            a=self.active
            return bool(not self.disabled and a and run==a["run"] and run>floor and a["uptime"]<=up<23 and time.monotonic()<a["expires"])
