"""V34 native battery telemetry; no wake requests, cliff correction or own calibration."""
import math
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit, parse_qs

THRESHOLDS=(4007,3984,3961,3948,3937,3921,3899,3865,3825,3800,
            3785,3770,3753,3731,3704,3662,3588,3502,3436,3350)
def percent(mv):
    if not 2500<=mv<=5000:
        raise ValueError("Uninitialized or implausible voltage")
    return next((100-i*5 for i,t in enumerate(THRESHOLDS) if mv>t),5)

def parse(path):
    u=urlsplit(path)
    q=parse_qs(u.query,strict_parsing=True,max_num_fields=4)
    if u.path!="/battery" or set(q)!={"run","uptime","voltage","flags"} or any(len(v)!=1 for v in q.values()):
        raise ValueError("Invalid battery report")
    v={k:x[0] for k,x in q.items()}
    if (not all(re.fullmatch(r"[0-9]{1,10}",v[k]) for k in ("run","voltage","flags"))
        or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,6})?",v["uptime"])):
        raise ValueError("Invalid battery syntax")
    row=dict(run=int(v["run"]),uptime=float(v["uptime"]),voltage=int(v["voltage"]),flags=int(v["flags"]))
    if not (0<row["run"]<=2**31 and math.isfinite(row["uptime"]) and 0<=row["uptime"]<1e8
            and 2500<=row["voltage"]<=5000 and 0<=row["flags"]<=255):
        raise ValueError("Invalid battery values")
    return row

def payload(row):
    return {"percent":percent(row["voltage"]), "voltage":row["voltage"]/1000,
            "power_mode":{3:"discharging",1:"charging",2:"full"}.get(row["flags"]&3,"unknown"),
            "updated_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "voltage_mv":row["voltage"],"power_flags":row["flags"],
            "run":row["run"],"uptime":row["uptime"]}

def discovery(base):
    topic=base+"/battery"
    sensors=[
        ("battery", {"name":"Battery","device_class":"battery","unit_of_measurement":"%",
                     "state_class":"measurement","value_template":"{{ value_json.percent }}"}),
        ("battery_voltage", {"name":"Battery voltage","device_class":"voltage","unit_of_measurement":"V",
                             "state_class":"measurement","suggested_display_precision":3,
                             "value_template":"{{ value_json.voltage }}"}),
        ("battery_power", {"name":"Battery power status","icon":"mdi:power-plug-battery",
                           "value_template":"{{ value_json.power_mode }}"}),
        ("battery_updated", {"name":"Last battery update","device_class":"timestamp",
                             "value_template":"{{ value_json.updated_at }}"}),
    ]
    return [("sensor",key,{"state_topic":topic,**cfg}) for key,cfg in sensors]
