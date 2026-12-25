"""Local staged configuration receiver; explicit Apply required."""
import argparse,json,ipaddress,threading,signal,re
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import ipc271_config,wake_window,local_media,speaker,battery,heartbeat

BASE="lsc/ipc271/config_probe"
def log(*args):print(*args,flush=True)
def make_handler(control,device,window=None,media=None,telemetry=None,timer=None):
    # Serialize wake registration and grants against the shared SD counter.
    # No camera configuration state is advanced on a timer heartbeat.
    scopes=threading.Lock()
    def normal_floor():
        return max(control.high_water(),window.high_water() if window is not None else 0)
    def timer_floor():
        return timer.high_water() if timer is not None else 0
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup();self.connection.settimeout(3)
        def respond(self,status,body):
            self.send_response(status);self.send_header("Content-Type","text/plain; charset=utf-8");self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):
            if self.client_address[0]!=device:
                self.respond(403,b"FORBIDDEN\n");return
            if len(self.path)>256:
                self.respond(400,b"BAD\n");return
            if self.path=="/clock":
                self.respond(200,b"IPC271 local clock\n");return
            with scopes:self.wake_request()
        def wake_request(self):
            if self.path.startswith("/ipc271/timer_wake"):
                try:run,up=heartbeat.parse(self.path)
                except ValueError:
                    self.respond(400,b"BAD\n");return
                floor=max(normal_floor(),telemetry.high_water() if telemetry is not None else 0)
                ok=timer is not None and timer.report(run,up,floor)
                self.respond(200,b"OK\n" if ok else b"KEEP\n");return
            if self.path.startswith("/ipc271/battery"):
                try:row=battery.parse(self.path)
                except ValueError:
                    self.respond(400,b"BAD\n");return
                context=control.wake_context(row["run"])
                normal=(row["run"]>timer_floor() and context is not None and context["cause"] in (0,129,147))
                periodic=(timer is not None and timer.battery_current(row["run"],row["uptime"],normal_floor()))
                ok=(telemetry is not None and (normal or periodic) and telemetry.report(row))
                self.respond(200,b"OK\n" if ok else b"KEEP\n");return
            if self.path.startswith("/ipc271/speaker_ready"):
                # Strict fixed local endpoint, matching current native wake.
                m=re.fullmatch(r"/ipc271/speaker_ready\?run=([1-9][0-9]{0,8})&uptime=([0-9]{1,3}(?:\.[0-9]{1,6})?)",self.path)
                if not m:
                    self.respond(400,b"BAD\n");return
                run,up=int(m[1]),float(m[2])
                context=control.wake_context(run)
                ok=(run>timer_floor() and media is not None and context is not None and context["cause"] in (0,147) and
                    0<=up<22 and media.speaker.mark_ready(run,up))
                self.respond(200,b"OK\n" if ok else b"KEEP\n");return
            target=control
            parser=ipc271_config.parse
            if window is not None and self.path.startswith("/ipc271/window_"):
                target=window;parser=wake_window.parse
            try:kind,run,up,a,b=parser(self.path)
            except ValueError:
                self.respond(400,b"BAD\n");return
            if run<=timer_floor():
                self.respond(200,b"KEEP\n");return
            if kind=="probe":
                reply=target.observe(run,up,a,b)
                if media is not None and target is control:
                    context=control.wake_context(run)
                    if context is not None:media.note_wake(run,a,context["duration"],up)
                self.respond(200,reply)
            else:
                ok=target.result(run,up,a,b)
                if ok and media is not None and target is control:
                    context=control.wake_context(run)
                    if context is not None:media.update_wake(run,context["duration"],up)
                self.respond(200,b"OK\n" if ok else b"KEEP\n")
        def log_message(self,fmt,*args):pass
    return Handler
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--standalone",action="store_true")
    parser.add_argument("--apply",action="store_true",help="explicitly queue staged settings in standalone mode")
    parser.add_argument("--stage",action="append",default=[],metavar="KEY=VALUE")
    parser.add_argument("--listen",default="192.168.50.10")
    parser.add_argument("--device",default="192.168.50.21")
    parser.add_argument("--port",type=int,default=8561)
    parser.add_argument("--state",default="ipc271_config_batch_state.json")
    args=parser.parse_args()
    client=None
    media=None
    if args.standalone:
        listen,device,port=args.listen,args.device,args.port
        control=ipc271_config.Control(BASE,lambda t,p,r=False:None,log,args.state)
        for item in args.stage:
            key,value=item.split("=",1)
            if not control.stage(key,value):raise ValueError("invalid or locked stage")
        if args.apply and not control.apply():raise ValueError("cannot apply")
        window=wake_window.Window(BASE,lambda t,p,r=False:None,log,args.state+".window",control)
        telemetry=battery.Battery(BASE,lambda t,p,r=False:None,log,args.state+".battery")
        timer=heartbeat.Heartbeat(BASE,lambda t,p,r=False:None,log,args.state+".timer")
    else:
        import paho.mqtt.client as mqtt
        options=json.loads(Path("/data/options.json").read_text())
        listen,device,port=options["listen_ip"],options["camera_ip"],int(options["probe_port"])
        prefix=options.get("discovery_prefix","homeassistant").strip("/")
        if not prefix or any(c in prefix for c in "+#"):raise ValueError("invalid discovery prefix")
        client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="lsc-ipc271-config-probe")
        if options.get("mqtt_username"):client.username_pw_set(options["mqtt_username"],options.get("mqtt_password") or "")
        client.will_set(BASE+"/bridge","offline",qos=1,retain=True)
        def publish(topic,payload,retain=False):
            if isinstance(payload,dict):payload=json.dumps(payload,separators=(",",":"))
            return client.publish(topic,payload,qos=1,retain=retain)
        control=ipc271_config.Control(BASE,publish,log,"/data/config_batch_state.json")
        window=wake_window.Window(BASE,publish,log,"/data/awake_window_state.json",control)
        media=local_media.Media(options,publish,log,BASE)
        telemetry=battery.Battery(BASE,publish,log,"/data/ipc271_battery.json")
        timer=heartbeat.Heartbeat(BASE,publish,log,"/data/ipc271_timer_heartbeat.json")
        def on_connect(c,u,f,reason,properties):
            if reason.is_failure:log("MQTT rejected",reason);return
            common={"device":{"identifiers":["lsc_ipc271_config_probe"],"name":"LSC IPC271 Camera",
                              "manufacturer":"LSC","model":"IPC271"},
                    "availability_topic":BASE+"/bridge","qos":1}
            for kind,key,config in (*ipc271_config.discovery(BASE),*wake_window.discovery(BASE),*local_media.discovery(BASE),*speaker.discovery(BASE),*battery.discovery(BASE),*heartbeat.discovery(BASE)):
                uid="lsc_ipc271_probe_"+key
                publish(f"{prefix}/{kind}/{uid}/config",{**common,**config,"unique_id":uid},True)
            for kind,key in (("button","repeat_test"),("select","test_duration"),("sensor","requested_duration"),("select","motion_window")):
                publish(f"{prefix}/{kind}/lsc_ipc271_probe_{key}/config","",True)
            for topic in (BASE+"/set/+",BASE+"/apply",BASE+"/discard",BASE+"/speaker/test"):c.subscribe(topic,qos=1)
            publish(BASE+"/bridge","online",True);control.announce();window.announce();media.announce();telemetry.announce();timer.announce()
        def on_message(c,u,m):
            if m.retain:return
            if m.topic==BASE+"/apply" and m.payload==b"PRESS":control.apply()
            elif m.topic==BASE+"/discard" and m.payload==b"PRESS":control.discard()
            elif m.topic==BASE+"/speaker/test" and m.payload==b"PRESS":media.speaker.request()
            elif m.topic.startswith(BASE+"/set/") and len(m.payload)<=32:
                try:value=m.payload.decode("ascii")
                except UnicodeError:return
                control.stage(m.topic[len(BASE+"/set/"):],value)
        client.on_connect=on_connect;client.on_message=on_message
        client.connect(options["mqtt_host"],int(options["mqtt_port"]),60);client.loop_start()
    ipaddress.IPv4Address(listen);ipaddress.IPv4Address(device)
    if not 1024<=port<=65535:raise ValueError("port")
    server=ThreadingHTTPServer((listen,port),make_handler(control,device,window,media,telemetry,timer))
    log("LSC Camera Bridge — IPC271 recording + speaker + battery + timer heartbeat receiver",listen,port,"camera",device)
    # Bind the configuration server first; media startup is independent.
    if media is not None:
        threading.Thread(target=media.start,daemon=True).start()
    # HTTPServer.shutdown must run in another thread, not the serving one.
    def stop_signal(*_):threading.Thread(target=server.shutdown,daemon=True).start()
    for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,stop_signal)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        server.server_close()
        if media is not None:media.close()
        if client:
            client.publish(BASE+"/bridge","offline",qos=1,retain=True);client.disconnect();client.loop_stop()
if __name__=="__main__":main()
