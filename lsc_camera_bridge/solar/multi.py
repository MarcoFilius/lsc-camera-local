"""Shared IPC271 ingress; route by the real TCP peer address, not a supplied ID.
Every camera keeps its own native wake counter, controls, media and MQTT session.
"""
import json,os,secrets,signal,socket,threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import ipc271_config,wake_window,local_media,speaker,battery,heartbeat
from server import make_handler

def dispatch_http(handlers):
    class Reject(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(3)
        def do_GET(self):self.send_error(403)
        def log_message(self,*_):pass
    def select(request,peer,server):
        return handlers.get(peer[0],Reject)(request,peer,server)
    return select

def dispatch_av(routes,c,peer):
    media=routes.get(peer[0])
    if media is None:
        c.close()
        return False
    return media.accept_shared(c)

class Camera:
    def __init__(self,options,mqtt):
        self.o=options
        self.base=options["base"]
        self.uid=options["uid_prefix"]
        self.prefix=options["discovery_prefix"]
        state=Path(options["state_dir"])
        state.mkdir(parents=True,exist_ok=True)
        self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=options["client_id"])
        if options.get("mqtt_username"):
            self.client.username_pw_set(options["mqtt_username"],options.get("mqtt_password") or "")
        self.client.will_set(self.base+"/bridge","offline",qos=1,retain=True)
        self.control=ipc271_config.Control(self.base,self.publish,self.log,str(state/"config_batch_state.json"))
        # The SD card has permanent per-request attempt markers. A fresh addon
        # must not restart at request 1, which could collide with an old bridge.
        # Reserve a random high eight-digit namespace, persisted before grants.
        if not self.control.path.exists() and self.control.phase=="idle":
            self.control.request=10_000_000+secrets.randbelow(80_000_000)
            self.control._save()
        self.window=wake_window.Window(self.base,self.publish,self.log,str(state/"awake_window_state.json"),self.control)
        self.media=local_media.Media(options,self.publish,self.log,self.base)
        self.telemetry=battery.Battery(self.base,self.publish,self.log,str(state/"ipc271_battery.json"))
        self.timer=heartbeat.Heartbeat(self.base,self.publish,self.log,str(state/"ipc271_timer_heartbeat.json"))
        self.handler=make_handler(self.control,options["camera_ip"],self.window,self.media,self.telemetry,self.timer)
        self.client.on_connect=self.on_connect
        self.client.on_message=self.on_message
        self.connect_started=False
    def log(self,*args):print(f"[IPC271:{self.o['id']}]",*args,flush=True)
    def publish(self,topic,payload,retain=False):
        if isinstance(payload,dict):payload=json.dumps(payload,separators=(",",":"))
        return self.client.publish(topic,payload,qos=1,retain=retain)
    def discovery(self):
        common={"device":{"identifiers":[self.o["device_id"]],"name":self.o["device_name"],
                          "manufacturer":"LSC","model":"IPC271"},
                "availability_topic":self.base+"/bridge","qos":1}
        for kind,key,config in (*ipc271_config.discovery(self.base),*wake_window.discovery(self.base),*local_media.discovery(self.base),
                                *speaker.discovery(self.base),*battery.discovery(self.base),*heartbeat.discovery(self.base)):
            uid=self.uid+key
            yield f"{self.prefix}/{kind}/{uid}/config",{**common,**config,"unique_id":uid,"default_entity_id":kind+"."+uid}
    def on_connect(self,c,u,f,reason,properties):
        if reason.is_failure:self.log("MQTT rejected",reason);return
        for topic,config in self.discovery():self.publish(topic,config,True)
        if self.o["id"]=="primary":
            for kind,key in (("button","repeat_test"),("select","test_duration"),("sensor","requested_duration"),("select","motion_window")):
                self.publish(f"{self.prefix}/{kind}/{self.uid}{key}/config","",True)
        for topic in (self.base+"/set/+",self.base+"/apply",self.base+"/discard",self.base+"/speaker/test"):c.subscribe(topic,qos=1)
        self.publish(self.base+"/bridge","online",True)
        self.control.announce();self.window.announce();self.media.announce();self.telemetry.announce();self.timer.announce()
        self.log("MQTT connected; device discovery published")
    def on_message(self,c,u,m):
        if m.retain:return
        if m.topic==self.base+"/apply" and m.payload==b"PRESS":self.control.apply()
        elif m.topic==self.base+"/discard" and m.payload==b"PRESS":self.control.discard()
        elif m.topic==self.base+"/speaker/test" and m.payload==b"PRESS":self.media.speaker.request()
        elif m.topic.startswith(self.base+"/set/") and len(m.payload)<=32:
            try:value=m.payload.decode("ascii")
            except UnicodeError:return
            self.control.stage(m.topic[len(self.base+"/set/"):],value)
    def start_mqtt(self):
        self.client.reconnect_delay_set(min_delay=1,max_delay=20)
        self.client.connect_async(self.o["mqtt_host"],int(self.o["mqtt_port"]),60)
        self.client.loop_start();self.connect_started=True
    def close(self):
        self.media.close()
        if self.connect_started:
            try:self.client.publish(self.base+"/bridge","offline",qos=1,retain=True).wait_for_publish(timeout=1)
            except (RuntimeError,ValueError):pass
            self.client.disconnect()
            self.client.loop_stop()

def main():
    import paho.mqtt.client as mqtt
    options=json.loads(Path(os.environ["LSC_OPTIONS"]).read_text())
    cameras=[Camera(o,mqtt) for o in options]
    handlers={c.o["camera_ip"]:c.handler for c in cameras}
    routes={c.o["camera_ip"]:c.media for c in cameras}
    stop=threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,lambda *_:stop.set())
    httpd=avserver=thread=None
    try:
        # Bind both shared ports before advertising availability. No proxy or NAT;
        # original source IP checks in native handlers remain in force.
        host=options[0]["listen_ip"]
        httpd=ThreadingHTTPServer((host,8561),dispatch_http(handlers))
        avserver=socket.socket();avserver.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        avserver.bind((host,8557));avserver.listen(16);avserver.settimeout(.5)
        for c in cameras:c.start_mqtt()
        thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
        print("IPC271 shared ingress",host,"TCP 8557 / 8561, registered cameras:",", ".join(routes),flush=True)
        # Keep each camera's control endpoint available when its optional media
        # service fails. All starts are bounded by the reference startup timeout.
        for c in cameras:
            if stop.is_set():break
            c.media.start(shared=True)
        while not stop.is_set():
            try:c,peer=avserver.accept()
            except socket.timeout:continue
            dispatch_av(routes,c,peer)
    finally:
        if avserver is not None:avserver.close()
        if httpd is not None:
            if thread is not None:httpd.shutdown();thread.join(timeout=3)
            httpd.server_close()
        # Flush active recordings and shut down all workers concurrently.
        threads=[threading.Thread(target=c.close,daemon=True) for c in cameras]
        for t in threads:t.start()
        for t in threads:t.join(timeout=18)
if __name__=="__main__":main()
