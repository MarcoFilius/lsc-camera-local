"""Ring-only private JPEGs made locally from an incoming H264 keyframe.

No RTSP reads, wake requests, persistent firmware changes or public HTTP
endpoints. A bounded concurrent worker snapshots only the matching boot.
A notification result is also emitted when no usable image arrives.
"""
import datetime as dt
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from av import nals
import recording

MAX_JPEG = 512 * 1024
MAX_FRAME = 1024 * 1024
WAIT = 8
CLOCK_SETTLE = 4.0  # seconds after the matched boot event reaches HA
MAX_JOBS = 4
START = b'\x00\x00\x00\x01'

def encode(frame):
    p = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error",
        "-threads","1","-f","h264","-i","pipe:0","-frames:v","1","-an",
        "-vf","scale=960:-2","-c:v","mjpeg","-q:v","5","-threads","1",
        "-f","image2pipe","pipe:1"], input=frame, capture_output=True,
        timeout=4, check=True)
    jpeg = p.stdout
    if not (4 < len(jpeg) <= MAX_JPEG and jpeg.startswith(b'\xff\xd8') and jpeg.endswith(b'\xff\xd9')):
        raise ValueError("No bounded valid JPEG")
    return jpeg

class Store:
    def __init__(self, media=recording.MEDIA, mounted=recording.media_mounted, min_free_mb=recording.MIN_FREE_MB):
        self.media=Path(media)
        self.mounted=mounted
        self.min_free_mb=min_free_mb

    def save(self, jpeg, stamp, ring_id):
        if not self.mounted() or not self.media.is_dir():
            raise OSError("Persistent media mount unavailable")
        if shutil.disk_usage(self.media).free < self.min_free_mb*1024*1024:
            raise OSError("Free space below reserve")
        root=self.media.resolve()
        folder=self.media/"lsc_doorbell"/"snapshots"/stamp.strftime("%Y-%m-%d")
        # Do not follow a directory symlink into another location.
        if any(p.is_symlink() for p in (folder.parent.parent,folder.parent,folder)):
            raise OSError("Unexpected snapshot directory symlink")
        if not folder.resolve().is_relative_to(root):
            raise OSError("Snapshot folder outside media")
        folder.mkdir(parents=True,exist_ok=True)
        target=folder/(stamp.strftime("%Y%m%dT%H%M%S.%fZ")+"_"+ring_id+".jpg")
        temp=target.with_name("."+target.name+".tmp")
        owned=False
        try:
            with temp.open("xb") as f:
                owned=True
                f.write(jpeg)
            recording.Store.promote(temp,target)
        finally:
            # Unique temporary file; never remove any existing completed image.
            if owned and temp.exists(): temp.unlink()
        return "/media/local/"+target.relative_to(self.media).as_posix()

@dataclass
class Session:
    started: float
    boot: object = None

@dataclass
class Job:
    ring_id: str
    stamp: dt.datetime
    row: dict
    boot: object
    deadline: float
    requested_at: float
    not_before: float
    frame: bytes | None = None
    frame_at: float | None = None
    fallback_frame: bytes | None = None
    fallback_at: float | None = None

class Manager:
    def __init__(self, base, publish, store, logger=print, decoder=encode, clock=time.monotonic):
        self.base=base
        self.publish=publish
        self.store=store
        self.log=logger
        self.decoder=decoder
        self.clock=clock
        self.cv=threading.Condition()
        self.boot=None
        self.boot_at=0
        self.session=None
        self.jobs={}
        self.closed=False
        self.latest_image_at=None
        self.publish_lock=threading.Lock()

    def on_boot(self,row):
        # Unique boot identity, even if SD runtime directory counters reset.
        key=(row["run"],uuid.uuid4().hex)
        with self.cv:
            self.boot=key
            self.boot_at=self.clock()
            # Accept a fresh AV connection that arrived just before its boot
            # event, but NEVER relabel one already associated with an old run.
            s=self.session
            if s is not None and s.boot is None and 0<=self.boot_at-s.started<=5:
                s.boot=key
            self.cv.notify_all()

    def start_session(self):
        with self.cv:
            now=self.clock()
            # Old boot events cannot claim a later session. Ring-only workers
            # will safely degrade to text if events and AV cannot be matched.
            key=self.boot if self.boot is not None and 0<=now-self.boot_at<=12 else None
            self.session=Session(now,key)
            return self.session

    def end_session(self, session):
        with self.cv:
            if self.session is session:
                self.session=None
            self.cv.notify_all()

    def request(self,row):
        stamp=dt.datetime.now(dt.timezone.utc)
        with self.cv:
            if self.closed: return
            key=self.boot if self.boot is not None and self.boot[0]==row["run"] else None
            now=self.clock()
            # The SD clock worker needs the successful boot event and AV wire
            # data before it can set the clock. For a cold wake (including a
            # very early ring edge) prefer a keyframe after a short settle.
            # A ring later in the same wake sees no additional delay.
            not_before=max(now,self.boot_at+CLOCK_SETTLE) if key is not None else now
            job=Job(uuid.uuid4().hex,stamp,dict(row),key,now+WAIT,now,not_before)
            self.log("SNAPSHOT request",row["run"],row["seq"],
                     "settle_remaining_s",round(not_before-now,2))
            if len(self.jobs)>=MAX_JOBS:
                self.log("SNAPSHOT overloaded; text-only",job.ring_id)
                # MQTT publish is queued; no waiting in the event receiver.
                self._result(job,"busy","")
                return
            self.jobs[job.ring_id]=job
        try:
            threading.Thread(target=self._worker,args=(job,),daemon=True).start()
        except RuntimeError:
            with self.cv:
                self.jobs.pop(job.ring_id,None)
            self._result(job,"busy","")

    def observe(self, session, data, config):
        # Early exit on ordinary motion/video, or unassociated boot.
        with self.cv:
            if (self.closed or self.session is not session or session.boot is None
                    or session.boot!=self.boot or not config):
                return
            now=self.clock()
            waiting=[j for j in self.jobs.values()
                     if j.boot==session.boot and j.frame is None and now<j.deadline]
            if not waiting: return
        ns=nals(data)
        if not any(x[0]&31==5 for x in ns): return
        # Explicit SPS/PPS from the current Mux session plus its IDR access unit.
        # Never use parameters or frames from another AV connection.
        frame=START+config[0]+START+config[1]+b"".join(START+x for x in ns if x[0]&31 not in (7,8))
        if len(frame)>MAX_FRAME:return
        with self.cv:
            if self.closed or self.session is not session or session.boot!=self.boot:return
            now=self.clock()
            for j in waiting:
                if j.ring_id in self.jobs and j.frame is None and now<j.deadline:
                    if now >= j.not_before:
                        j.frame=frame
                        j.frame_at=now
                    else:
                        # Preserve the newest early same-ring keyframe in
                        # case the camera sleeps before a settled one arrives.
                        j.fallback_frame=frame
                        j.fallback_at=now
            self.cv.notify_all()

    def _result(self,job,status,url):
        data={"event_type":"button","ring_id":job.ring_id,
            "ring_at":job.stamp.isoformat(timespec="seconds"),
            "run":job.row["run"],"seq":job.row["seq"],
            "status":status,"image":url}
        try:
            self.publish(self.base+"/ring_snapshot",data,False)
            self.log("SNAPSHOT result",status,"run",job.row["run"],"seq",job.row["seq"],url)
        except Exception as e:
            self.log("SNAPSHOT notification publish failed",str(e))

    def _worker(self,job):
        try:
            with self.cv:
                while (not self.closed and job.frame is None and job.boot is not None
                       and job.boot==self.boot and self.clock()<job.deadline
                       and not (job.fallback_frame is not None and self.session is None)):
                    self.cv.wait(max(0,job.deadline-self.clock()))
                frame=job.frame
                selected_at=job.frame_at
                selection="settled"
                if frame is None and job.fallback_frame is not None:
                    frame=job.fallback_frame
                    selected_at=job.fallback_at
                    selection="early_fallback"
                if self.closed:return
            if frame is None:
                self._result(job,"no_frame","")
                return
            self.log("SNAPSHOT selected",selection,"run",job.row["run"],"seq",job.row["seq"],
                     "seconds_after_ring",round(selected_at-job.requested_at,2))
            try:
                jpeg=self.decoder(frame)
                url=self.store.save(jpeg,job.stamp,job.ring_id)
            except (OSError,ValueError,subprocess.SubprocessError) as e:
                self.log("SNAPSHOT unavailable",str(e))
                self._result(job,"capture_failed","")
                return
            # Latest image is an authenticated HA image entity (local broker).
            # Parallel captures finishing out of order cannot replace a newer ring.
            with self.publish_lock:
                if self.latest_image_at is None or job.stamp>=self.latest_image_at:
                    try:
                        info=self.publish(self.base+"/snapshot/jpeg",jpeg,True)
                        if getattr(info,"rc",0)!=0:
                            raise RuntimeError("MQTT image publish rc="+str(info.rc))
                        if hasattr(info,"wait_for_publish"):
                            info.wait_for_publish(timeout=1.5)
                            if not info.is_published():
                                raise RuntimeError("MQTT image PUBACK not received")
                        self.latest_image_at=job.stamp
                        self.log("SNAPSHOT image published",len(jpeg),"bytes",self.base+"/snapshot/jpeg")
                    except Exception as e:
                        self.log("SNAPSHOT image entity publish failed",str(e))
            self._result(job,"ready",url)
        except Exception as e:
            self.log("SNAPSHOT worker failed",repr(e))
            self._result(job,"capture_failed","")
        finally:
            with self.cv:
                self.jobs.pop(job.ring_id,None)
                self.cv.notify_all()

    def close(self):
        with self.cv:
            self.closed=True
            self.cv.notify_all()

def discovery(base):
    return [("image","ring_snapshot",{"name":"Last ring snapshot",
        "image_topic":base+"/snapshot/jpeg","content_type":"image/jpeg",
        "encoding":""})]
