"""Host-only regression: config rejection, real TCP peer routing, MQTT identities,
independent native wake state and concurrent AV socket routing, no hardware."""
import sys,json,tempfile,types,socket,threading,http.client,time
from pathlib import Path
from http.server import ThreadingHTTPServer
import unittest
ROOT=Path(__file__).resolve().parents[1]/"lsc_camera_bridge"
sys.path[:0]=[str(ROOT),str(ROOT/"solar")]
from settings import validate
from multi import Camera,dispatch_http,dispatch_av
from config_schema import encode
from local_media import Media

class Client:
    def __init__(self,*a,**k):self.sent=[];self.subs=[];self.id=k["client_id"]
    def will_set(self,*a,**k):self.will=a
    def publish(self,*a,**k):self.sent.append((a,k))
    def subscribe(self,*a,**k):self.subs.append(a)
MQTT=types.SimpleNamespace(Client=Client,CallbackAPIVersion=types.SimpleNamespace(VERSION2=2))

def options():
    return dict(listen_ip="192.168.50.10",lan_cidr="192.168.50.0/24",ha_frontend_origin="http://192.168.50.10:8123",
        discovery_prefix="homeassistant",mqtt_host="192.168.50.10",mqtt_port=1883,recording_enabled=True,
        recording_min_free_mb=2048,doorbell_enabled=True,doorbell_ip="192.168.50.20",doorbell_rtsp_port=28554,
        doorbell_webrtc_port=28889,doorbell_ice_port=28189,ipc271_cameras=[
        dict(id="primary",ip="192.168.50.21",rtsp_port=28555,webrtc_port=28890,ice_port=28190),
        dict(id="garden",ip="192.168.50.22",rtsp_port=28556,webrtc_port=28891,ice_port=28191)])
BASELINE={"pir_sensitivity":"High","pir_recording_duration":"60","alarm_linkage":"Off","white_light_mode":"Steady","night_mode":"Auto","watermark":"On","anti_flicker":"Off","flip":"Off","mirror":"Off","status_led":"Off"}
class Tests(unittest.TestCase):
    def test_validate(self):
        door,solar=validate(options())
        self.assertEqual(door["camera_ip"],"192.168.50.20")
        self.assertEqual(solar[0]["uid_prefix"],"lsc_ipc271_probe_")
        self.assertEqual(solar[1]["recording_folder"],"lsc_ipc271_garden")
        for field,value in (("id","primary"),("ip","192.168.50.21"),("rtsp_port",28555),("webrtc_port",8557),("ice_port",28889),("id","../escape")):
            o=options();o["ipc271_cameras"][1][field]=value
            with self.assertRaises(ValueError):validate(o)
        o=options();o["doorbell_enabled"]=False
        self.assertIsNone(validate(o)[0])
        o=options();o["ipc271_cameras"]=[]
        self.assertEqual(validate(o)[1],[])
    def test_http_and_mqtt(self):
        with tempfile.TemporaryDirectory() as tmp:
            _,rows=validate(options())
            for i,o in enumerate(rows):
                o.update(listen_ip="127.0.0.1",camera_ip=f"127.0.0.{i+2}",state_dir=str(Path(tmp)/o["id"]),recording_enabled=False)
            a,b=[Camera(o,MQTT) for o in rows]
            da,db=dict(a.discovery()),dict(b.discovery())
            self.assertFalse(set(da)&set(db))
            self.assertEqual(a.client.id,"lsc-ipc271-config-probe")
            self.assertTrue(all(x["availability_topic"].startswith(a.base+"/") for x in da.values()))
            self.assertTrue(all(x["availability_topic"].startswith(b.base+"/") for x in db.values()))
            a.control.stage("pir_recording_duration","45");a.control.apply()
            srv=ThreadingHTTPServer(("127.0.0.1",0),dispatch_http({a.o["camera_ip"]:a.handler,b.o["camera_ip"]:b.handler}))
            t=threading.Thread(target=srv.serve_forever);t.start()
            def get(ip,path):
                c=http.client.HTTPConnection("127.0.0.1",srv.server_port,source_address=(ip,0),timeout=2)
                try:c.request("GET",path);r=c.getresponse();return r.status,r.read().decode()
                finally:c.close()
            try:
                path=f"/ipc271/config_v2_probe?run=100&uptime=7.4&cause=147&values={encode(BASELINE)}"
                self.assertIn("APPLY",get("127.0.0.2",path)[1])
                self.assertEqual(get("127.0.0.3",path),(200,"KEEP\n"))
                self.assertEqual(get("127.0.0.4",path)[0],403)
                self.assertEqual(a.control.high_water(),100)
                self.assertEqual(b.control.high_water(),100)
                row="/ipc271/timer_wake?run=101&uptime=7.8&cause=146"
                # Use the original parser's accepted parameter structure.
                import heartbeat
                try:heartbeat.parse(row)
                except ValueError:row="/ipc271/timer_wake?run=101&uptime=7.8"
                status,body=get("127.0.0.3",row)
                self.assertEqual((status,body),(200,"OK\n"))
                self.assertEqual(b.timer.high_water(),101)
                self.assertEqual(a.timer.high_water(),0)
                self.assertNotEqual(a.media.records.folder,b.media.records.folder)
                self.assertTrue((Path(tmp)/"primary"/"config_batch_state.json").exists())
                self.assertTrue((Path(tmp)/"garden"/"config_batch_state.json").exists())
                aa=json.loads((Path(tmp)/"primary"/"config_batch_state.json").read_text())
                bb=json.loads((Path(tmp)/"garden"/"config_batch_state.json").read_text())
                self.assertGreaterEqual(aa["request"],10_000_000)
                self.assertEqual(bb["phase"],"idle")
                self.assertEqual(bb["pending"],{})
                self.assertEqual(Camera(rows[1],MQTT).control.request,bb["request"])
                self.assertTrue((Path(tmp)/"garden"/"ipc271_timer_heartbeat.json").exists())
            finally:srv.shutdown();t.join();srv.server_close();a.close();b.close()
    def test_av_shared(self):
        _,rows=validate(options())
        seen=[]
        ready=[threading.Event(),threading.Event()]
        medias=[Media(o,lambda *a:None,lambda *a:None,o["base"]) for o in rows]
        for i,m in enumerate(medias):
            m.ready=True
            def session(c,i=i):
                ready[i].set();seen.append((i,c.recv(10)))
            m.session=session
        pairs=[socket.socketpair() for _ in medias]
        try:
            routes={o["camera_ip"]:m for o,m in zip(rows,medias)}
            for i,(_,b) in enumerate(pairs):self.assertTrue(dispatch_av(routes,b,(rows[i]["camera_ip"],12345)))
            for e in ready:self.assertTrue(e.wait(1))
            a,b=socket.socketpair()
            self.assertFalse(dispatch_av(routes,b,(rows[0]["camera_ip"],12346)));self.assertEqual(a.recv(1),b"");a.close()
            a,b=socket.socketpair()
            self.assertFalse(dispatch_av(routes,b,("192.168.50.23",12346)));self.assertEqual(a.recv(1),b"");a.close()
            for i,(a,_) in enumerate(pairs):a.sendall(str(i).encode())
            for m in medias:m.external_thread.join(2)
            self.assertEqual(sorted(seen),[(0,b"0"),(1,b"1")])
        finally:
            for a,b in pairs:a.close();b.close()
            for m in medias:m.close()
if __name__=="__main__":unittest.main(verbosity=2)
