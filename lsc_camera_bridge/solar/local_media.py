"""IPC271 adapter for the IPB217 V38.3 media pipeline.
Separate LAN ports, same AV framing/mux/async writer and recording store.
No viewer leases, remote wake or new flash writes. Short optional speaker test.
"""
import io,json,math,re,socket,struct,subprocess,threading,time
from pathlib import Path
from av import exact,Mux,Live
from recording import Store,MIN_FREE_MB
from wake_window import POLICY
import speaker

AV_PORT=8557
BASE_RTSP=28555
BASE_WEBRTC=28890
BASE_ICE=28190
def discovery(base):
    yield "binary_sensor","media_receiving",{"name":"Local media receiving","device_class":"connectivity",
        "state_topic":base+"/media/receiving","payload_on":"ON","payload_off":"OFF"}
    yield "sensor","media_status",{"name":"Local media status","state_topic":base+"/media/state",
        "value_template":"{{ value_json.status }}","json_attributes_topic":base+"/media/state"}
    yield "sensor","last_clip_duration",{"name":"Last saved clip duration","device_class":"duration","unit_of_measurement":"s",
        "state_topic":base+"/media/clip","value_template":"{{ value_json.seconds if value_json.seconds is not none else 'unknown' }}",
        "json_attributes_topic":base+"/media/clip"}
    yield "event","pir_wake",{"name":"PIR wake","event_types":["motion"],"state_topic":base+"/media/motion_event"}

def choose_live_audio(log):
    try:
        p=subprocess.run(["ffmpeg","-hide_banner","-encoders"],capture_output=True,text=True,timeout=5)
        if p.returncode==0 and re.search(r"(?m)^\s*A\S*\s+libopus\s",p.stdout):
            return "opus"
    except (OSError,subprocess.TimeoutExpired):pass
    log("libopus unavailable; secondary stream uses A-law")
    return "alaw"

def ffmpeg_command(port,codec="opus",record=None):
    """Same H264/AAC and H264/Opus outputs as the doorbell; different paths."""
    url=f"rtsp://127.0.0.1:{port}"
    opts="f=rtsp:rtsp_transport=tcp:pkt_size=1400"
    live_audio=(["-c:a:1","libopus","-ar:a:1","48000","-ac:a:1","1",
                 "-b:a:1","24k","-application:a:1","voip","-frame_duration:a:1","20"]
                if codec=="opus" else ["-c:a:1","copy"])
    primary_failure="ignore" if record is not None else "abort"
    tee=(f"[{opts}:select=0,1:onfail={primary_failure}]{url}/ipc271|"
         f"[{opts}:select=0,2:onfail=ignore]{url}/ipc271-live")
    if record is not None:
        tee+=f"|[f=mp4:select=0,1:onfail=ignore:movflags=+frag_keyframe+empty_moov+default_base_moof]{record.pending}"
    return ["ffmpeg","-nostdin","-hide_banner","-loglevel","warning",
        "-analyzeduration","1000000","-probesize","4194304","-f","flv","-i","pipe:0",
        "-map","0:v:0","-map","0:a:0","-map","0:a:0",
        "-c:v","copy","-c:a:0","aac","-ar:a:0","16000","-b:a:0","32k",
        *live_audio,"-flags","+global_header","-f","tee",tee]

class Media:
    def __init__(self,options,publish,log,base):
        self.publish=publish;self.log=log;self.base=base
        self.host=options["listen_ip"];self.device=options["camera_ip"]
        self.rtsp_port=int(options.get("rtsp_port",BASE_RTSP))
        self.webrtc=bool(options.get("webrtc_enabled",True))
        self.http_port=int(options.get("webrtc_port",BASE_WEBRTC));self.ice_port=int(options.get("webrtc_ice_port",BASE_ICE))
        ports=[AV_PORT,int(options["probe_port"]),self.rtsp_port]
        if self.webrtc:ports.extend((self.http_port,self.ice_port))
        # Reserve the current IPB217 installation's known ports, too.
        if len(set(ports))!=len(ports) or any(p<1024 or p>65535 or p in (8556,8560,28554,28889,28189) for p in ports):
            raise ValueError("IPC271 media ports must be distinct from doorbell and configuration ports")
        reserve=int(options.get("recording_min_free_mb",MIN_FREE_MB))
        if not 512<=reserve<=1048576:raise ValueError("recording reserve")
        self.records=Store(bool(options.get("recording_enabled",True)),reserve,logger=log)
        self.records.folder=options.get("recording_folder","lsc_ipc271")
        self.runtime_config=Path(options.get("runtime_config","/tmp/lsc-ipc271-mediamtx.yml"))
        self.lan_cidr=options.get("lan_cidr","192.168.50.0/24")
        self.connection_lock=threading.Lock()
        self.active_socket=None
        self.external_thread=None
        self.stop=threading.Event();self.lock=threading.Lock();self.receiving=False;self.status="Media starting"
        self.last_clip={"seconds":None};self.last_run=0;self.next_context=None;self.consumed_run=0
        self.codec="alaw";self.server=None;self.child=None;self.thread=None;self.ready=False
        self.active_context=None;self.last_record=0.
        self.speaker=speaker.Speaker(self.host,self.device,base,publish,log,self.fresh_speaker_run,self.stop)
    def _emit(self):
        self.publish(self.base+"/media/receiving","ON" if self.receiving else "OFF",True)
        self.publish(self.base+"/media/state",{"status":self.status,"receiving":self.receiving,
            "rtsp_url":f"rtsp://{self.host}:{self.rtsp_port}/ipc271",
            "webrtc_url":f"http://{self.host}:{self.http_port}/ipc271-live/" if self.webrtc else None,
            "recording_enabled":self.records.enabled},True)
        self.publish(self.base+"/media/clip",self.last_clip,True)
    def announce(self):
        with self.lock:self._emit()
        self.speaker.announce()
    def state(self,status,receiving=False):
        with self.lock:
            self.receiving=receiving;self.status=status;self._emit()
        # Never acquire the speaker lock while holding the media lock.
        self.speaker.media_changed()
    def fresh_speaker_run(self):
        with self.lock:
            if self.receiving and self.active_context and time.monotonic()-self.last_record<2 and not self.stop.is_set():
                return self.active_context["run"]
            return None
    def note_wake(self,run,cause,duration=None,uptime=0):
        # A fresh accepted native configuration probe precedes the AV socket.
        # Associate it exactly once; a stale/duplicate wake cannot label clips.
        with self.lock:
            if run<=self.last_run:return
            self.last_run=run
            arrival=time.monotonic()
            self.next_context={"run":run,"cause":cause,"target_seconds":duration if cause==147 and duration in POLICY else None,
                "expires":arrival+max(0,20-uptime),"probe_mono":arrival,"probe_uptime":uptime}
            if cause==147:self.publish(self.base+"/media/motion_event",{"event_type":"motion","wake_run":run},False)
    def update_wake(self,run,duration,uptime):
        # Config save response is before media starts. Update only the same
        # pending wake; do not extend or reassign a session already underway.
        with self.lock:
            if self.next_context and self.next_context["run"]==run and self.next_context["cause"]==147:
                self.next_context["target_seconds"]=duration if duration in POLICY else None
                self.next_context["expires"]=time.monotonic()+max(0,20-uptime)
    def take_context(self,with_timing=False):
        with self.lock:
            context=self.next_context;self.next_context=None
            if context is None or context["expires"]<time.monotonic() or context["run"]<=self.consumed_run:return None
            self.consumed_run=context["run"]
            return {k:v for k,v in context.items() if k!="expires" and (with_timing or k not in ("probe_mono","probe_uptime"))}
    def session(self,c):
        c.settimeout(5)
        accepted=time.monotonic()
        context=self.take_context(with_timing=True)
        probe_mono=context.pop("probe_mono") if context is not None else None
        probe_up=context.pop("probe_uptime") if context is not None else None
        timing={"run":context["run"] if context else None,
                "cause":context["cause"] if context else None,
                "probe_camera_up_s":probe_up,
                "socket_after_probe_s":round(accepted-probe_mono,3) if probe_mono is not None else None,
                "first_record_after_socket_s":None,
                "first_decodable_video_after_socket_s":None,
                "both_tracks_after_socket_s":None,
                "ffmpeg_launch_after_socket_s":None,
                "estimated_camera_up_at_tracks_s":None}
        def log_timing():
            self.log("IPC271 startup timing",json.dumps(timing,separators=(",",":")))
        with self.lock:self.active_context=context;self.last_record=0.
        self.log("IPC271 AV timing context",context)
        rec=proc=live=None
        prefix=io.BytesIO();mux=Mux(prefix);counts=[0,0]
        startup_deadline=time.monotonic()+8;hard_deadline=time.monotonic()+145
        reason="unknown";timing_logged=False
        try:
            self.state("Receiving — awaiting decodable video and audio")
            while not self.stop.is_set() and time.monotonic()<hard_deadline:
                if proc is not None and (proc.poll() is not None or live.failed):
                    raise OSError("FFmpeg stopped")
                n,k,ts=struct.unpack("<III",exact(c,12))
                if not 0<n<=524276 or k not in (0,1) or (k==1 and n!=256):raise ValueError("Invalid AV record")
                data=exact(c,n);counts[k]+=1
                if timing["first_record_after_socket_s"] is None:timing["first_record_after_socket_s"]=round(time.monotonic()-accepted,3)
                mux.record(k,ts,data)
                if mux.count[0] and timing["first_decodable_video_after_socket_s"] is None:
                    timing["first_decodable_video_after_socket_s"]=round(time.monotonic()-accepted,3)
                with self.lock:self.last_record=time.monotonic()
                if live is None:
                    if prefix.tell()>4194304 or time.monotonic()>startup_deadline:raise ValueError("Both tracks unavailable within 8s/4MiB")
                    if not (mux.count[0] and mux.count[1]):continue
                    tracks=time.monotonic()
                    timing["both_tracks_after_socket_s"]=round(tracks-accepted,3)
                    # Host elapsed time plus the camera-reported request
                    # uptime; approximate because HTTP transit is unknown.
                    if probe_mono is not None:timing["estimated_camera_up_at_tracks_s"]=round(probe_up+tracks-probe_mono,3)
                    rec=self.records.prepare()
                    proc=subprocess.Popen(ffmpeg_command(self.rtsp_port,self.codec,rec),stdin=subprocess.PIPE)
                    live=Live(proc);live.write(prefix.getvalue());mux.out=live;prefix.close()
                    timing["ffmpeg_launch_after_socket_s"]=round(time.monotonic()-accepted,3)
                    log_timing();timing_logged=True
                    self.state("Video and audio receiving; publishing RTSP",True)
                    self.log("IPC271 AV startup, both tracks ready")
            reason="bridge stop or bounded media cap"
        except (OSError,EOFError,ValueError) as exc:
            reason=str(exc)
        finally:
            if not timing_logged:log_timing()
            self.log("IPC271 AV ended:",reason)
            self.state("Media ended — awaiting next wake")
            with self.lock:self.active_context=None
            prefix.close()
            if live is not None:live.finish()
            elif proc is not None:proc.kill();proc.wait()
            clip=self.records.finish(rec,proc.returncode if proc is not None else None,max(mux.last)/1000,context)
            if clip:
                with self.lock:self.last_clip=clip;self._emit()
            self.log("IPC271 AV received",counts,"muxed",mux.count,"timestamps",mux.last,
                "ffmpeg",proc.returncode if proc is not None else "not started")
    def loop(self):
        while not self.stop.is_set():
            try:c,peer=self.server.accept()
            except socket.timeout:continue
            except OSError:break
            with c:
                if peer[0]!=self.device:continue
                try:self.session(c)
                except Exception as exc:
                    self.log("IPC271 media session failed",repr(exc))
                    self.state("Media session failed — awaiting next wake")
    def start(self,shared=False):
        # The configuration/awake service stays alive if this optional
        # media startup fails. Never terminate existing listeners.
        try:
            self.codec=choose_live_audio(self.log)
            if not shared:
                self.server=socket.socket();self.server.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                self.server.bind((self.host,AV_PORT));self.server.listen(4);self.server.settimeout(1)
            self.child=self._start_mediamtx()
            self.records.recover()
            if not shared:
                self.thread=threading.Thread(target=self.loop,daemon=True);self.thread.start()
            self.ready=True;self.state("Ready — awaiting camera wake")
            self.log(f"IPC271 live: rtsp://{self.host}:{self.rtsp_port}/ipc271")
            if self.webrtc:self.log(f"IPC271 viewer: http://{self.host}:{self.http_port}/ipc271-live/")
            return True
        except Exception as exc:
            self.close()
            self.state("Media unavailable — configuration still active")
            self.log("IPC271 media startup failed",repr(exc))
            return False
    def accept_shared(self,c):
        # The dispatcher has already checked the source IP. One AV session per camera.
        with self.connection_lock:
            if not self.ready or self.stop.is_set() or self.active_socket is not None:
                c.close()
                return False
            self.active_socket=c
            def handle():
                try:
                    with c:self.session(c)
                except Exception as exc:
                    self.log("IPC271 media session failed",repr(exc))
                    self.state("Media session failed — awaiting next wake")
                finally:
                    with self.connection_lock:self.active_socket=None
            self.external_thread=threading.Thread(target=handle,daemon=True)
            self.external_thread.start()
            return True
    def _start_mediamtx(self):
        # Check all ports before booting our own MediaMTX child.
        for ip,port,kind in [("0.0.0.0",self.rtsp_port,socket.SOCK_STREAM)]+(
            [(self.host,self.http_port,socket.SOCK_STREAM),(self.host,self.ice_port,socket.SOCK_DGRAM)] if self.webrtc else []):
            with socket.socket(socket.AF_INET,kind) as s:s.bind((ip,port))
        config=(Path(__file__).with_name("mediamtx.yml")).read_text().replace("192.168.50.0/24",self.lan_cidr)
        config=re.sub(r"(?m)^rtspAddress:.*$",f"rtspAddress: :{self.rtsp_port}",config,count=1)
        if self.webrtc:
            config=config.replace("webrtc: false",f"webrtc: true\nwebrtcAddress: {self.host}:{self.http_port}\n"
                f"webrtcLocalUDPAddress: {self.host}:{self.ice_port}\nwebrtcLocalTCPAddress: \"\"\n"
                f"webrtcIPsFromInterfaces: false\nwebrtcAdditionalHosts: [{self.host}]\nwebrtcICEServers2: []\n"
                f'webrtcAllowOrigins: ["http://{self.host}:{self.http_port}"]')
        p=self.runtime_config;p.write_text(config)
        child=subprocess.Popen(["mediamtx",str(p)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
        rtsp_ready=threading.Event();web_ready=threading.Event()
        def logs():
            for line in child.stdout:
                self.log("IPC271 media",line.rstrip())
                if "listener" not in line:continue
                if "[RTSP]" in line and re.search(fr":{self.rtsp_port}(?![0-9])",line):rtsp_ready.set()
                if "[WebRTC]" in line and re.search(fr":{self.http_port}(?![0-9])",line):web_ready.set()
        threading.Thread(target=logs,daemon=True).start()
        try:
            limit=time.monotonic()+10
            while not (rtsp_ready.is_set() and (not self.webrtc or web_ready.is_set())):
                if child.poll() is not None or time.monotonic()>limit:raise RuntimeError("MediaMTX failed to start listeners")
                time.sleep(.1)
            return child
        except BaseException:
            self._stop_child(child)
            raise
    @staticmethod
    def _stop_child(child):
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait()
    def close(self):
        self.stop.set()
        with self.connection_lock:
            if self.active_socket is not None:
                try:self.active_socket.shutdown(socket.SHUT_RDWR)
                except OSError:pass
            external=self.external_thread
        if external is not None:external.join(timeout=12)
        if self.server is not None:self.server.close()
        if self.thread is not None:self.thread.join(timeout=8)
        self._stop_child(self.child)
        self.ready=False
