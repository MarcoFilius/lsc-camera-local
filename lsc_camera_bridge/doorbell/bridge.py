"""V34 local HAOS bridge with battery telemetry; V32 recording unchanged."""
import collections
import json
import io
import traceback
import math
import os
import re
from pathlib import Path
import signal
import socket
import struct
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
import paho.mqtt.client as mqtt
from av import exact, Mux, Live
import viewer
import recording
import battery
import pir_control
import capture_control
import visual_control
import snapshot

HOST = "192.168.50.10"
HA_FRONTEND_ORIGIN = "http://homeassistant.local"
DEVICE = "192.168.50.20"
BASE = "lsc/ipb217"
STOP = threading.Event()
HERE = Path(__file__).resolve().parent

def log(*args):
    print(*args, flush=True)

def parse_event(path):
    u = urlsplit(path)
    q = parse_qs(u.query, strict_parsing=True)
    keys = {"run", "seq", "type", "uptime", "cause"}
    if u.path != "/event" or set(q) != keys or any(len(x) != 1 for x in q.values()):
        raise ValueError("Invalid event")
    v = {k: q[k][0] for k in keys}
    row = dict(run=int(v["run"]), seq=int(v["seq"]), type=v["type"],
               uptime=float(v["uptime"]), cause=int(v["cause"]))
    if not (0 < row["run"] <= 2**31 and 0 < row["seq"] <= 2**31
            and math.isfinite(row["uptime"]) and 0 <= row["uptime"] < 1e8
            and 0 <= row["cause"] <= 255
            and row["type"] in ("boot", "ring_edge", "ring_initial")):
        raise ValueError("Invalid event values")
    return row

def classify(r):
    if r["type"] == "boot":
        return {0: ("wake", "power_on"), 147: ("wake", "motion"),
                2: ("ring", "button")}.get(r["cause"], ("wake", "other"))
    if r["type"] == "ring_initial" and r["cause"] == 2:
        return None  # same button wake may still have worker running
    return "ring", "button"

class Bridge:
    def __init__(self, options, pir_path="/data/pir_selection.json", capture_path="/data/capture_window.json", visual_path="/data/visual_selection.json"):
        self.options = options
        self.rtsp_port = int(options.get("rtsp_port", 28554))
        if not 1024 <= self.rtsp_port <= 65535 or self.rtsp_port in (8556,8560):
            raise ValueError("rtsp_port must be 1024-65535 and not 8556 or 8560")
        self.live_audio_codec = options.get("live_audio_codec", "opus")
        if self.live_audio_codec not in ("opus", "alaw"):
            raise ValueError("live_audio_codec must be opus or alaw")
        self.webrtc_enabled = bool(options.get("webrtc_enabled", True))
        self.webrtc_port = int(options.get("webrtc_port", 28889))
        self.webrtc_ice_port = int(options.get("webrtc_ice_port", 28189))
        ports = [self.webrtc_port,self.webrtc_ice_port]
        if self.webrtc_enabled and (any(not 1024 <= p <= 65535 for p in ports)
                                    or len(set(ports+[8556,8560,self.rtsp_port]))!=5):
            raise ValueError("WebRTC ports must be distinct, 1024-65535, and not 8556,8560 or RTSP port")
        self.prefix = options["discovery_prefix"].strip("/")
        if not self.prefix or any(c in self.prefix for c in "+#"):
            raise ValueError("Invalid MQTT discovery prefix")
        self.connected = threading.Event()
        self.lock = threading.Lock()
        self.event_lock = threading.Lock()
        self.battery_lock = threading.Lock()
        self.last_battery = None
        self.seen = collections.OrderedDict()
        self.stream = False
        self.last_record = 0.0
        self.boot = None
        self.views = viewer.ViewRegistry()
        self.viewer_api_enabled = False
        self.speaking = threading.Lock()
        reserve=int(options.get("recording_min_free_mb",recording.MIN_FREE_MB))
        if not 512<=reserve<=1048576:
            raise ValueError("recording_min_free_mb must be between 512 and 1048576")
        self.recordings=recording.Store(bool(options.get("recording_enabled",True)), reserve,logger=log)
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="lsc-ipb217-v26")
        if options.get("mqtt_username"):
            self.client.username_pw_set(options["mqtt_username"], options.get("mqtt_password") or "")
        self.client.will_set(BASE+"/bridge", "offline", qos=1, retain=True)
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message
        self.pir = pir_control.Control(BASE,self.publish,log,pir_path)
        self.capture = capture_control.Control(BASE,self.publish,log,capture_path)
        self.visual = visual_control.Control(BASE,self.publish,log,visual_path)
        self.snapshots = snapshot.Manager(BASE,self.publish,snapshot.Store(min_free_mb=reserve),log)

    def publish(self, topic, payload, retain=False):
        if isinstance(payload, dict):
            payload = json.dumps(payload, separators=(",", ":"))
        return self.client.publish(topic, payload, qos=1, retain=retain)

    def discovery(self):
        device = {"identifiers": ["lsc_ipb217_local"], "name": "LSC Doorbell",
                  "manufacturer": "LSC", "model": "IPB217"}
        common = {"device": device, "availability_topic": BASE+"/bridge", "qos": 1}
        entities = [
            ("event", "ring", {"name":"Ring", "device_class":"doorbell",
                "state_topic":BASE+"/ring", "event_types":["button"]}),
            ("event", "wake", {"name":"Wake", "state_topic":BASE+"/wake",
                "event_types":["motion","power_on","other"]}),
            ("binary_sensor", "stream", {"name":"Media receiving",
                "state_topic":BASE+"/stream", "device_class":"connectivity"}),
            ("button", "speaker_test", {"name":"Speaker test",
                "command_topic":BASE+"/speaker/test", "payload_press":"PRESS"}),
        ]
        entities.extend(battery.discovery(BASE))
        entities.extend(pir_control.discovery(BASE))
        entities.extend(capture_control.discovery(BASE))
        entities.extend(visual_control.discovery(BASE))
        entities.extend(snapshot.discovery(BASE))
        for kind, key, cfg in entities:
            uid = "lsc_ipb217_"+key
            cfg = {**common, **cfg, "unique_id":uid, "default_entity_id":kind+"."+uid}
            if kind == "image" and key == "ring_snapshot":
                # Retained historical JPEG, independent of bridge availability.
                # HA's raw image encoding also affects availability decoding.
                cfg.pop("availability_topic", None)
            self.publish(f"{self.prefix}/{kind}/{uid}/config", cfg, True)

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log("MQTT connection rejected:", reason_code)
            return
        self.connected.set()
        log("MQTT connected; publishing discovery")
        self.discovery()
        client.subscribe(BASE+"/speaker/test", qos=1)
        client.subscribe(BASE+"/pir/set", qos=1)
        client.subscribe(BASE+"/capture/set", qos=1)
        client.subscribe(BASE+"/visual/set", qos=1)
        self.publish(BASE+"/bridge","online",True)
        self.pir.announce()
        self.capture.announce()
        self.visual.announce()
        with self.lock:
            self.publish(BASE+"/stream","ON" if self.stream else "OFF",True)

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connected.clear()
        log("MQTT disconnected:", reason_code)

    def on_message(self, client, userdata, msg):
        if msg.topic == BASE+"/visual/set":
            if not msg.retain and msg.payload in (b"Native",b"On",b"Off"):
                self.visual.select(msg.payload.decode("ascii"))
            return
        if msg.topic == BASE+"/capture/set":
            if not msg.retain and msg.payload in (b"25",b"30",b"45",b"60",b"90"):
                self.capture.select(int(msg.payload))
            return
        if msg.topic == BASE+"/pir/set":
            if not msg.retain and msg.payload in (b"Low",b"Medium",b"High"):
                self.pir.select(msg.payload.decode("ascii"))
            return
        if msg.topic != BASE+"/speaker/test" or msg.retain or msg.payload != b"PRESS":
            return
        if self.speaking.acquire(blocking=False):
            threading.Thread(target=self.speak, daemon=True).start()

    def speak(self):
        try:
            with self.lock:
                awake = self.stream and time.monotonic()-self.last_record < 2
            if not awake:
                log("Speaker test ignored: no active media session")
                return
            raw = (HERE/"test.alaw").read_bytes()
            raw += b"\xd5"*((-len(raw))%320)
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                s.bind((HOST,0))
                start = time.monotonic()
                sent = 0
                for i in range(0,len(raw),320):
                    if STOP.wait(max(0,start+i/8000-time.monotonic())):
                        break
                    with self.lock:
                        if not self.stream or time.monotonic()-self.last_record >= 2:
                            break
                    s.sendto(raw[i:i+320], (DEVICE,8557))
                    sent += 1
            log("Speaker test:",sent,"packets sent; audible playback not implied")
        except OSError as e:
            log("Speaker error:",e)
        finally:
            self.speaking.release()

    def event(self, row):
        sig = tuple(row[k] for k in ("run","seq","type","uptime","cause"))
        with self.event_lock:
            if sig in self.seen:
                return True
            kind = classify(row)
            if kind is None:
                log("Suppressed initial ring on button wake:",row)
            else:
                topic, label = kind
                if not self.connected.is_set():
                    log("MQTT unavailable; event not delivered:",row)
                    return False
                payload = {"event_type": label, **row}
                info = self.publish(BASE+"/"+topic,payload)
                try:
                    info.wait_for_publish(timeout=1.5)
                    if not info.is_published():
                        return False
                except (RuntimeError, ValueError):
                    return False
                log("EVENT",label,row)
            if row["type"] == "boot":
                with self.lock:
                    self.boot = (row["run"], row["cause"], row["uptime"], time.monotonic())
                try:
                    self.snapshots.on_boot(row)
                except Exception as exc:
                    log("Snapshot boot association failed:",repr(exc))
            if kind is not None and kind[0] == "ring":
                # Event ACK and live/media lifecycle are independent of JPEG capture.
                try:
                    self.snapshots.request(row)
                except Exception as exc:
                    log("Snapshot request failed:",repr(exc))
            self.seen[sig] = True
            if len(self.seen)>2048:
                self.seen.popitem(last=False)
            return True

    def battery_report(self, row):
        # Independent of events/video/viewer state. One retained atomic payload
        # gives all four sensors a coherent last-known sample through standby.
        sig = tuple(row[k] for k in ("run","uptime","voltage","flags"))
        with self.battery_lock:
            if self.last_battery is not None:
                last_sig, at = self.last_battery
                if last_sig == sig and time.monotonic()-at < 20:
                    return True  # ACK retry without changing timestamp
            if not self.connected.is_set():
                log("MQTT unavailable; battery report not delivered")
                return False
            data = battery.payload(row)
            try:
                info = self.publish(BASE+"/battery",data,True)
                info.wait_for_publish(timeout=1.5)
                if not info.is_published():
                    return False
            except (RuntimeError,ValueError):
                return False
            self.last_battery = (sig,time.monotonic())
            log("BATTERY",data["percent"],"%",data["voltage"],"V",data["power_mode"],
                "run",row["run"],"at",data["updated_at"])
            return True

    def visual_boot(self, run, uptime, result=False):
        with self.lock:
            now=time.monotonic()
            boot=self.boot
            if not (self.connected.is_set() and self.stream and now-self.last_record<2
                    and boot is not None and boot[0]==run and boot[1] in (0,2,147)
                    and 0<=uptime<(28 if result else 20)
                    and abs(boot[2]+now-boot[3]-uptime)<=10):
                return None
            return boot

    def capture_boot(self, run, uptime, result=False):
        # Physical PIR cause, matching wake, active media and fresh uptime.
        # No command on button/power wakes, stale requests, or disconnected MQTT.
        with self.lock:
            now=time.monotonic()
            boot=self.boot
            if not (self.connected.is_set() and self.stream and now-self.last_record<2
                    and boot is not None and boot[0]==run and boot[1]==147
                    and 0<=uptime<(120 if result else 24)
                    and abs(boot[2]+now-boot[3]-uptime)<=10):
                return None
            return boot

    def allow_lease(self, run, uptime):
        def fresh():
            with self.lock:
                now = time.monotonic()
                boot = self.boot
                return (self.stream and now-self.last_record < 2 and boot is not None
                        and boot[0] == run and boot[1] == 147 and 0 <= uptime < 120
                        and abs(boot[2]+now-boot[3]-uptime) <= 10)
        return (self.viewer_api_enabled and fresh() and self.views.active()
                and viewer.reader_online() and fresh() and self.views.active())

    def set_stream(self, active):
        with self.lock:
            if active:
                self.last_record = time.monotonic()
            if active != self.stream:
                self.stream = active
                if self.connected.is_set():
                    self.publish(BASE+"/stream","ON" if active else "OFF",True)

    def start_mqtt(self):
        self.client.reconnect_delay_set(min_delay=1,max_delay=20)
        self.client.connect_async(self.options["mqtt_host"],int(self.options["mqtt_port"]),30)
        self.client.loop_start()

    def stop_mqtt(self):
        if self.connected.is_set():
            try:
                self.publish(BASE+"/stream","OFF",True).wait_for_publish(timeout=1)
                self.publish(BASE+"/bridge","offline",True).wait_for_publish(timeout=1)
            except (RuntimeError,ValueError):
                pass
        self.client.disconnect()
        self.client.loop_stop()

def event_server(bridge):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)
        def respond(self, status, body, content_type="text/plain; charset=utf-8", ha_embed=False):
            self.send_response(status)
            self.send_header("Content-Type",content_type)
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            if ha_embed:
                # Permit only our local HA frontend to embed this explicit-view UI.
                self.send_header("Content-Security-Policy",f"frame-ancestors {HA_FRONTEND_ORIGIN}")
            else:
                self.send_header("X-Frame-Options","DENY")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_GET(self):
            if self.path in ("/view", "/view/ha"):
                if not viewer.lan_peer(self.client_address[0]):
                    self.send_error(403)
                elif not bridge.viewer_api_enabled:
                    self.respond(503,b"Intentional viewer unavailable. Normal RTSP/WebRTC remains independent.")
                else:
                    embedded = self.path == "/view/ha"
                    self.respond(200,viewer.page(HOST,bridge.webrtc_port,embedded=embedded),
                                 "text/html; charset=utf-8",ha_embed=embedded)
                return
            if self.client_address[0] != DEVICE:
                self.send_error(403)
                return
            u = urlsplit(self.path)
            if u.path in ("/visual","/visual_result"):
                try:
                    run,up,value,result=visual_control.parse(self.path)
                except (ValueError,OverflowError):
                    self.send_error(400)
                    return
                key=bridge.visual_boot(run,up,result is not None)
                if key is None:
                    self.respond(200,b"KEEP\n")
                elif result is None:
                    self.respond(200,bridge.visual.observe(key,value))
                else:
                    self.respond(200,b"OK\n" if bridge.visual.result(key,value,result) else b"KEEP\n")
                return
            if u.path in ("/capture","/capture_result"):
                try:
                    run,up,limit,result=capture_control.parse(self.path)
                except (ValueError,OverflowError):
                    self.send_error(400)
                    return
                key=bridge.capture_boot(run,up,result is not None)
                if key is None:
                    self.respond(200,b"DENY\n")
                    return
                if result is None:
                    self.respond(200,bridge.capture.grant(key))
                else:
                    self.respond(200,b"OK\n" if bridge.capture.result(key,limit,result) else b"DENY\n")
                return
            if u.path in ("/pir","/pir_result"):
                try:
                    run,up,values=pir_control.parse(self.path)
                except (ValueError,OverflowError):
                    self.send_error(400)
                    return
                if not bridge.connected.is_set():
                    self.send_error(503)
                    return
                self.respond(200,bridge.pir.observe(run,up,values,u.path=="/pir_result"))
                return
            if u.path == "/battery":
                try:
                    row = battery.parse(self.path)
                except (ValueError,OverflowError):
                    self.send_error(400)
                    return
                self.respond(200,b"OK") if bridge.battery_report(row) else self.send_error(503)
                return
            if u.path == "/lease":
                allow = False
                try:
                    q = parse_qs(u.query,strict_parsing=True)
                    if set(q) == {"run","uptime"} and all(len(x)==1 for x in q.values()):
                        run, uptime = int(q["run"][0]), float(q["uptime"][0])
                        if 0 < run <= 2**31 and math.isfinite(uptime):
                            allow = bridge.allow_lease(run, uptime)
                except (ValueError,OverflowError):
                    pass
                self.respond(200,b"ALLOW\n" if allow else b"DENY\n")
                return
            try:
                row = parse_event(self.path)
            except (ValueError, OverflowError):
                self.send_error(400)
                return
            if not bridge.event(row):
                self.send_error(503)
                return
            self.respond(200,b"OK")
        def do_POST(self):
            peer = self.client_address[0]
            if (not viewer.lan_peer(peer) or
                self.headers.get("Origin") != f"http://{HOST}:8560"):
                self.send_error(403)
                return
            if not bridge.viewer_api_enabled:
                self.send_error(503)
                return
            try:
                size = int(self.headers.get("Content-Length","0"))
                if size < 0 or size > 32:
                    raise ValueError()
                body = self.rfile.read(size).decode("ascii")
            except (ValueError,UnicodeError,OSError):
                self.send_error(400)
                return
            if self.path == "/view/start" and size == 0:
                token = bridge.views.start(peer)
                self.respond(200,token.encode()) if token else self.send_error(429)
            elif re.fullmatch(r"[a-f0-9]{32}",body) and self.path in ("/view/heartbeat","/view/stop"):
                operation = bridge.views.heartbeat if self.path.endswith("heartbeat") else bridge.views.stop
                self.respond(200,b"OK") if operation(peer,body) else self.send_error(410)
            else:
                self.send_error(400)
        def log_message(self,*args):
            pass
    server = ThreadingHTTPServer((HOST,8560), Handler)
    server.daemon_threads = True
    return server

def choose_live_audio(codec):
    if codec == "opus":
        # Keep V26.3 working even if an Alpine FFmpeg build lacks libopus.
        try:
            check = subprocess.run(["ffmpeg","-hide_banner","-encoders"],
                                   capture_output=True,text=True,timeout=5)
            available = check.returncode == 0 and re.search(r"(?m)^\s*A\S*\s+libopus\s",check.stdout)
        except (OSError,subprocess.TimeoutExpired):
            available = False
        if not available:
            log("libopus encoder unavailable; falling back to G711 A-law")
            return "alaw"
    return codec

def ffmpeg_command(port, live_audio_codec="opus", intentional_view=False, record=None):
    url = f"rtsp://127.0.0.1:{port}"
    opts = "f=rtsp:rtsp_transport=tcp:pkt_size=1400"
    # Output stream 0 is copied H264, 1 is AAC, and 2 is Opus or G711.
    # Opus uses a short frame and mono audio; do not re-encode video.
    live_audio = (["-c:a:1","libopus","-ar:a:1","48000","-ac:a:1","1",
                   "-b:a:1","24k","-application:a:1","voip","-frame_duration:a:1","20"]
                  if live_audio_codec=="opus" else ["-c:a:1","copy"])
    # Preserve the original path even if the optional second output fails.
    primary_failure = "ignore" if record is not None else "abort"
    tee = (f"[{opts}:select=0,1:onfail={primary_failure}]{url}/doorbell|"
           f"[{opts}:select=0,2:onfail=ignore]{url}/doorbell-live")
    if intentional_view:
        tee += f"|[{opts}:select=0,2:onfail=ignore]{url}/doorbell-hold"
    if record is not None:
        # Copy the same H264/AAC tracks into a crash-tolerant fragmented MP4.
        # Recording failure must never abort an otherwise working live stream.
        tee += f"|[f=mp4:select=0,1:onfail=ignore:movflags=+frag_keyframe+empty_moov+default_base_moof]{record.pending}"
    return ["ffmpeg","-nostdin","-hide_banner","-loglevel","warning",
            "-analyzeduration","1000000","-probesize","4194304","-f","flv","-i","pipe:0",
            "-map","0:v:0","-map","0:a:0","-map","0:a:0",
            "-c:v","copy","-c:a:0","aac","-ar:a:0","16000","-b:a:0","32k",
            *live_audio,"-flags","+global_header","-f","tee",tee]

def av_session(c, bridge):
    c.settimeout(5)
    session = None
    try:
        session = bridge.snapshots.start_session()
    except Exception as exc:
        log("Snapshot session unavailable:",repr(exc))
    rec = None
    # Do not start FFmpeg on just the first video frame. Wait for both tracks
    # in a bounded in-memory FLV prefix, then hand it to the live writer.
    proc = live = None
    prefix = io.BytesIO()
    mux = Mux(prefix)
    counts = [0,0]
    startup_deadline = time.monotonic()+8
    try:
        while not STOP.is_set():
            if proc is not None and (proc.poll() is not None or live.failed):
                raise OSError("FFmpeg stopped")
            h = exact(c,12)
            n,k,ts = struct.unpack("<III",h)
            if not 0<n<=524276 or k not in (0,1) or (k==1 and n!=256):
                raise ValueError("Invalid AV record")
            data = exact(c,n)
            counts[k]+=1
            mux.record(k,ts,data)
            if k == 0 and session is not None:
                try:
                    bridge.snapshots.observe(session,data,mux.config)
                except Exception as exc:
                    log("Snapshot observer disabled for session:",repr(exc))
                    bridge.snapshots.end_session(session)
                    session = None
            if live is None:
                if prefix.tell()>4194304 or time.monotonic()>startup_deadline:
                    raise ValueError("AV startup: both tracks not available within 8s/4MiB")
                if not (mux.count[0] and mux.count[1]):
                    continue
                rec=bridge.recordings.prepare()
                if rec is not None:
                    log("Recording requested:",str(rec.final))
                cmd=ffmpeg_command(bridge.rtsp_port,bridge.live_audio_codec,bridge.viewer_api_enabled,rec)
                proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
                live = Live(proc)
                live.write(prefix.getvalue())
                mux.out = live
                prefix.close()
                log("AV startup: video and audio received; publishing RTSP")
            bridge.set_stream(True)
    except (OSError,EOFError,ValueError) as e:
        log("AV ended:",e)
    finally:
        if session is not None:
            try:
                bridge.snapshots.end_session(session)
            except Exception as exc:
                log("Snapshot session cleanup failed:",repr(exc))
        bridge.set_stream(False)
        prefix.close()
        if live is not None:
            live.finish()
        elif proc is not None:
            proc.kill()
            proc.wait()
        bridge.recordings.finish(rec,proc.returncode if proc is not None else None,max(mux.last)/1000)
        log("AV received",counts,"muxed",mux.count,"timestamps",mux.last,
            "ffmpeg",proc.returncode if proc is not None else "not started")

def av_loop(server, bridge):
    try:
        server.settimeout(1)
        while not STOP.is_set():
            try:
                c,peer = server.accept()
            except socket.timeout:
                continue
            with c:
                if peer[0]!=DEVICE:
                    continue
                log("AV connected",peer)
                try:
                    av_session(c,bridge)
                except Exception as e:
                    # One broken media session must not bring down the event
                    # server, MQTT, or the accept loop for the next wake.
                    log("AV session error:",repr(e))
                    traceback.print_exc()
                    bridge.set_stream(False)
    except OSError as e:
        log("AV listener failed:",e)
        STOP.set()

def check_rtsp_port(port):
    # MediaMTX listens on all interfaces. Do not touch any existing service.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:
            probe.bind(("0.0.0.0",port))
        except OSError as e:
            raise RuntimeError(f"RTSP port {port} unavailable: {e}. Choose a different rtsp_port in Configuration.") from e

def check_webrtc_ports(http_port, ice_port):
    for port,kind in ((http_port,socket.SOCK_STREAM),(ice_port,socket.SOCK_DGRAM)):
        with socket.socket(socket.AF_INET,kind) as probe:
            try:
                probe.bind((HOST,port))
            except OSError as e:
                raise RuntimeError(f"WebRTC port {port} unavailable: {e}") from e

def start_media(port, runtime_config=Path("/tmp/lsc-mediamtx.yml"),
                webrtc=False, http_port=28889, ice_port=28189, api=False):
    check_rtsp_port(port)
    if webrtc:
        check_webrtc_ports(http_port,ice_port)
    if api:
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1",viewer.API_PORT))
            except OSError as e:
                raise RuntimeError(f"Optional viewer API port unavailable: {e}") from e
    config = (HERE/"mediamtx.yml").read_text()
    config = config.replace("192.168.50.0/24", str(viewer.LAN))
    if api:
        config = config.replace("api: false", f"api: true\napiAddress: 127.0.0.1:{viewer.API_PORT}")

    config = re.sub(r"(?m)^rtspAddress:.*$",f"rtspAddress: :{port}",config,count=1)
    if webrtc:
        config = config.replace("webrtc: false",
            f"webrtc: true\nwebrtcAddress: {HOST}:{http_port}\n"
            f"webrtcLocalUDPAddress: {HOST}:{ice_port}\n"
            "webrtcLocalTCPAddress: \"\"\n"
            "webrtcIPsFromInterfaces: false\n"
            f"webrtcAdditionalHosts: [{HOST}]\n"
            "webrtcICEServers2: []\n"
            f'webrtcAllowOrigins: ["http://{HOST}:{http_port}"]')
    runtime_config.write_text(config)
    proc = subprocess.Popen(["mediamtx",str(runtime_config)],stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,text=True,bufsize=1)
    ready = threading.Event()
    rtsp_ready = threading.Event()
    webrtc_ready = threading.Event()
    def read_log():
        for line in proc.stdout:
            log(line.rstrip())
            # Only this child process's own RTSP startup log is authoritative.
            if ("[RTSP]" in line and re.search(fr":{port}(?![0-9])",line)
                and ("started with listeners" in line or "listener opened" in line)):
                rtsp_ready.set()
            if ("[WebRTC]" in line and re.search(fr":{http_port}(?![0-9])",line)
                and ("started with listeners" in line or "listener opened" in line)):
                webrtc_ready.set()
            if rtsp_ready.is_set() and (not webrtc or webrtc_ready.is_set()):
                ready.set()
    threading.Thread(target=read_log,daemon=True).start()
    try:
        deadline = time.monotonic()+10
        while not ready.wait(.1):
            if proc.poll() is not None:
                raise RuntimeError(f"MediaMTX exited ({proc.returncode}); check the log above")
            if STOP.is_set() or time.monotonic()>=deadline:
                raise RuntimeError("MediaMTX did not report required listener startup")
        if proc.poll() is not None:
            raise RuntimeError("MediaMTX exited during startup")
        if api:
            # Confirm the actual child log and local control API availability.
            deadline = time.monotonic()+3
            while True:
                if proc.poll() is not None:
                    raise RuntimeError("MediaMTX exited before viewer API readiness")
                try:
                    paths = viewer.api_get("/v3/paths/list")
                    if isinstance(paths,dict) and "items" in paths:
                        break
                except (OSError,ValueError,TypeError):
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError("Optional viewer API unavailable")
                time.sleep(.1)
        return proc
    except BaseException:
        stop_media(proc)
        raise

def stop_media(proc):
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()

def main():
    global HOST, DEVICE, HA_FRONTEND_ORIGIN
    options = json.loads(Path(os.environ.get("LSC_OPTIONS", "/data/options.json")).read_text())
    if "listen_ip" in options:
        HOST, DEVICE = options["listen_ip"], options["camera_ip"]
        HA_FRONTEND_ORIGIN = options["ha_frontend_origin"]
        viewer.LAN = viewer.ipaddress.ip_network(options["lan_cidr"])
    state = Path(options.get("state_dir", "/data"))
    state.mkdir(parents=True, exist_ok=True)
    bridge = Bridge(options, str(state/"pir_selection.json"), str(state/"capture_window.json"), str(state/"visual_selection.json"))
    bridge.live_audio_codec = choose_live_audio(bridge.live_audio_codec)
    log("Secondary stream audio codec:",bridge.live_audio_codec)
    log("Recording:", "enabled" if bridge.recordings.enabled else "disabled",
        "persistent /media/lsc_doorbell, reserve",bridge.recordings.min_free_mb,"MiB",
        "no automatic deletion")
    media = httpd = avserver = None
    mqtt_started = False
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_: STOP.set())
    try:
        httpd = event_server(bridge)
        avserver = socket.socket()
        avserver.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        avserver.bind((HOST,8556))
        avserver.listen(4)
        if bridge.webrtc_enabled:
            try:
                try:
                    media = start_media(bridge.rtsp_port, webrtc=True,
                                        http_port=bridge.webrtc_port,ice_port=bridge.webrtc_ice_port,api=True)
                    bridge.viewer_api_enabled = True
                    log(f"Intentional viewer ready: http://{HOST}:8560/view (LAN only)")
                    log(f"HA viewer ready: http://{HOST}:8560/view/ha (embed only from {HA_FRONTEND_ORIGIN})")
                except RuntimeError as e:
                    log("Viewer lease disabled; retaining existing WebRTC:",e)
                    media = start_media(bridge.rtsp_port, webrtc=True,
                                        http_port=bridge.webrtc_port,ice_port=bridge.webrtc_ice_port)
                log(f"WebRTC ready: http://{HOST}:{bridge.webrtc_port}/doorbell-live (LAN only)")
            except RuntimeError as e:
                log("WebRTC startup failed; retaining RTSP-only service:", e)
        if media is None:
            media = start_media(bridge.rtsp_port)
        # A prior interrupted fragmented MP4 may still be playable. Recover only
        # the old files before starting the new AV listener.
        bridge.recordings.recover()
        bridge.start_mqtt()
        mqtt_started = True
        threading.Thread(target=httpd.serve_forever,daemon=True).start()
        avthread = threading.Thread(target=av_loop,args=(avserver,bridge),daemon=True)
        avthread.start()
        log("V38.3 listening",HOST,"TCP 8556 / 8560; RTSP",bridge.rtsp_port)
        while not STOP.wait(.5):
            if media.poll() is not None:
                raise RuntimeError("MediaMTX stopped")
            if not avthread.is_alive():
                raise RuntimeError("AV listener stopped")
    finally:
        STOP.set()
        if avserver is not None: avserver.close()
        if httpd is not None: httpd.server_close()
        bridge.snapshots.close()
        if mqtt_started: bridge.stop_mqtt()
        stop_media(media)

if __name__ == "__main__":
    main()
