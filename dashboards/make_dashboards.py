"""Generate standalone or combined native HA dashboards, without HACS.
Output is JSON (valid YAML); the supplied examples use YAML syntax.
"""
import argparse,json,ipaddress,re
from pathlib import Path

def entity(kind,uid,key,name=None):
    e={"entity":kind+"."+uid+key}
    if name:e["name"]=name
    return e
def group(title,items):
    return {"type":"entities","title":title,"show_header_toggle":False,"entities":items}
def when(e,state,card):
    return {"type":"conditional","conditions":[{"condition":"state","entity":e,"state":state}],"card":card}
def live(uid,key,url,label):
    e="binary_sensor."+uid+key
    return [
        when(e,"on",{"type":"iframe","url":url,"aspect_ratio":"16:9","allow":"autoplay; fullscreen"}),
        {"type":"conditional","conditions":[{"condition":"state","entity":e,"state_not":"on"}],
         "card":{"type":"markdown","title":label+" standby","content":"No live media is arriving. Trigger a motion wake"+(" or ring the doorbell" if label=="Doorbell" else "")+". If Media receiving is unavailable, check the bridge."}}
    ]
def doorbell(host,port):
    u="lsc_ipb217_";e=lambda kind,key,name=None:entity(kind,u,key,name)
    cards=live(u,"stream",f"http://{host}:{port}/doorbell-live?muted=false&controls=true","Doorbell")
    cards += [
        {"type":"picture-entity","entity":"image."+u+"ring_snapshot","name":"Last doorbell ring","show_state":True,"show_name":True,"tap_action":{"action":"more-info"}},
        group("Doorbell events",[e("binary_sensor","stream","Media receiving"),e("event","ring","Last ring"),e("event","wake","Last wake")]),
        when("binary_sensor."+u+"stream","on",group("Audio",[e("button","speaker_test","Play test tones")])),
        group("Battery",[e("sensor",key,name) for key,name in (("battery","Battery level"),("battery_voltage","Battery voltage"),("battery_power","Power status"),("battery_updated","Last battery update"))]),
        group("PIR sensitivity",[e("select","pir_sensitivity"),e("sensor","pir_reported"),e("sensor","pir_status")]),
        group("Motion recording",[e("select","capture_window","PIR recording window (seconds)"),e("sensor","capture_applied"),e("sensor","capture_status")]),
        group("Timestamp",[e("select","watermark_mode"),e("sensor","watermark_reported"),e("sensor","visual_status")]),
    ]
    return {"title":"Doorbell","path":"doorbell","icon":"mdi:doorbell-video","type":"masonry","cards":cards}
def solar(host,key,port):
    u="lsc_ipc271_probe_" if key=="primary" else "lsc_ipc271_"+key+"_"
    name="Solar camera" if key=="primary" else key.replace("_"," ").title()
    e=lambda kind,key,name=None:entity(kind,u,key,name)
    cards=live(u,"media_receiving",f"http://{host}:{port}/ipc271-live/?muted=false&controls=true",name)
    cards += [
        group("Activity",[e("binary_sensor","media_receiving","Media receiving"),e("event","pir_wake","Last motion wake"),e("sensor","media_status"),e("sensor","last_clip_duration","Last recording duration")]),
        group("Battery and heartbeat",[e("sensor",k,n) for k,n in (("battery","Battery level (estimated)"),("battery_voltage","Battery voltage"),("battery_power","Power status"),("battery_updated","Last battery update"),("last_timer_wake","Last timer wake"),("timer_interval","Observed timer wake interval"))]),
        group("Motion recording",[e("select","stage_pir_sensitivity","PIR sensitivity (staged)"),e("sensor","reported_pir_sensitivity","PIR sensitivity (reported)"),e("select","stage_pir_recording_duration","Recording duration (staged)"),e("sensor","reported_duration","Recording duration (reported)"),e("sensor","motion_window_reported","Last verified awake limit"),e("sensor","motion_window_status","Recording timing status")]),
        group("Image and lighting settings",[e("select","stage_"+k,n) for k,n in (("night_mode","Night mode"),("white_light_mode","Manual white light mode"),("alarm_linkage","Motion alarm linkage"),("watermark","Watermark"),("anti_flicker","Anti-flicker"),("flip","Flip"),("mirror","Mirror"),("status_led","Working status LED preference"))]),
        group("Reported image and lighting settings",[e("sensor","reported_"+k,n) for k,n in (("night_mode","Night mode"),("white_light_mode","Manual white light mode"),("alarm_linkage","Motion alarm linkage"),("watermark","Watermark"),("anti_flicker","Anti-flicker"),("flip","Flip"),("mirror","Mirror"),("status_led","Working status LED preference"))]),
        group("Apply at next PIR wake",[e("button","apply","Apply staged settings"),e("button","discard","Discard staged / queued"),e("sensor","status","Configuration save status"),e("sensor","ready_time","Save result uptime")]),
        when("binary_sensor."+u+"speaker_ready","on",group("Audio",[e("button","speaker_test","Play short test tone"),e("sensor","speaker_test_status")])),
    ]
    return {"title":name,"path":"solar-"+key.replace("_","-"),"icon":"mdi:cctv","type":"masonry","cards":cards}
def dashboard(views,title):
    return {"title":title,"views":views}
def remap(x,m):
    if isinstance(x,dict):return {k:remap(v,m) for k,v in x.items()}
    if isinstance(x,list):return [remap(v,m) for v in x]
    return m.get(x,x) if isinstance(x,str) else x
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host",required=True)
    p.add_argument("--doorbell",type=int,metavar="WEBRTC_PORT")
    p.add_argument("--solar",action="append",default=[],metavar="ID:WEBRTC_PORT")
    p.add_argument("--entity-map",type=Path,help="JSON map of template entity IDs to existing HA IDs")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    host=str(ipaddress.IPv4Address(a.host));views=[]
    def port(n):
        n=int(n)
        if not 1024<=n<=65535:raise ValueError("port")
        return n
    if a.doorbell:views.append(doorbell(host,port(a.doorbell)))
    ids=set()
    for x in a.solar:
        key,n=x.split(":",1)
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}",key) or key in ids:raise ValueError("invalid or duplicate solar id")
        ids.add(key);views.append(solar(host,key,port(n)))
    if not views:p.error("select at least one device")
    result=dashboard(views,"LSC Cameras" if len(views)>1 else "LSC "+views[0]["title"])
    if a.entity_map:result=remap(result,json.loads(a.entity_map.read_text()))
    a.output.write_text(json.dumps(result,indent=2)+"\n")
if __name__=="__main__":main()
