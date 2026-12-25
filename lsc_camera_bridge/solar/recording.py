"""Record each AV session into persistent HA local media, without deletion."""
import datetime
import errno
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import uuid
from dataclasses import dataclass

MEDIA = Path("/media")
MIN_FREE_MB = 2048

@dataclass(frozen=True)
class Recording:
    pending: Path
    final: Path

def media_mounted():
    # A bind mount can share a filesystem device with the root, so ismount()
    # alone is not sufficient. Do not accidentally write into container root.
    try:
        return any(len(line.split())>5 and line.split()[4]=="/media"
                   for line in Path("/proc/self/mountinfo").read_text().splitlines())
    except OSError:
        return False

class Store:
    def __init__(self, enabled=True, min_free_mb=MIN_FREE_MB, media=MEDIA,
                 mounted=media_mounted, logger=print):
        self.enabled=enabled
        self.min_free_mb=min_free_mb
        self.media=Path(media)
        self.folder="lsc_ipc271"
        self.mounted=mounted
        self.log=logger

    def prepare(self):
        if not self.enabled:
            return None
        try:
            if not self.mounted() or not self.media.is_dir():
                self.log("Recording skipped: persistent /media mount missing")
                return None
            if shutil.disk_usage(self.media).free < self.min_free_mb*1024*1024:
                self.log("Recording skipped: free disk below reserve",self.min_free_mb,"MiB; live video remains enabled")
                return None
            now=datetime.datetime.now(datetime.timezone.utc)
            folder=self.media/self.folder/now.strftime("%Y-%m-%d")
            # Refuse symlinks that redirect our writes outside HA media.
            if not folder.resolve().is_relative_to(self.media.resolve()):
                raise OSError("Recording folder outside media mount")
            folder.mkdir(parents=True,exist_ok=True)
            # Unique name even on quick reconnect or wall-clock correction.
            base=now.strftime("%Y%m%dT%H%M%S.%fZ")+"_"+uuid.uuid4().hex[:8]
            final=folder/(base+".mp4")
            pending=folder/("."+base+".recording.mp4")
            # No overwrite: exclusively reserve a new empty file; FFmpeg -y
            # may open only this private generated path, not prior recordings.
            with pending.open("xb"):
                pass
            return Recording(pending, final)
        except OSError as exc:
            self.log("Recording skipped: media unavailable",str(exc))
            return None

    @staticmethod
    def inspect(path):
        """Return verified AV duration; no assumption from TCP byte count."""
        try:
            p=subprocess.run(["ffprobe","-v","error","-show_entries",
                "format=duration:stream=codec_type,codec_name","-of","json",str(path)],
                capture_output=True,check=True,timeout=5)
            info=json.loads(p.stdout)
            tracks={(x.get("codec_type"),x.get("codec_name")) for x in info.get("streams",[])}
            seconds=float(info.get("format",{}).get("duration",0))
            if {("video","h264"),("audio","aac")}.issubset(tracks) and math.isfinite(seconds) and seconds>0:
                return seconds
        except (OSError,ValueError,TypeError,subprocess.SubprocessError):pass
        return None

    def trim(self,source,seconds):
        """Stream-copy only, preserve source until the trimmed file is verified.
        On failure, return None and publish the full original rather than lose
        the recording. Only remove the private temporary derivative we create.
        """
        p=source.with_name(source.name+".trim.mp4")
        owned=False
        try:
            if shutil.disk_usage(source.parent).free < self.min_free_mb*1024*1024+source.stat().st_size:
                raise OSError("trim disk reserve")
            with p.open("xb"):pass
            owned=True
            subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-y",
                "-i",str(source),"-map","0:v:0","-map","0:a:0","-c","copy",
                "-t",str(seconds),"-movflags","+faststart",str(p)],
                check=True,capture_output=True,timeout=12)
            length=self.inspect(p)
            if length is None or abs(length-seconds)>.35:raise ValueError(f"trim duration {length}")
            self.log("Recording trim verified",round(length,2),"requested",seconds)
            owned=False
            return p,length
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            self.log("Recording trim refused; keeping original",type(exc).__name__)
            return None
        finally:
            if owned:
                try:p.unlink()
                except OSError:pass

    def finish(self, r, returncode, expected_seconds, context=None):
        if r is None:return
        try:
            size=r.pending.stat().st_size
            if size==0:
                r.pending.unlink()
                self.log("Recording failed: no media written")
                return
            seconds=self.inspect(r.pending)
            if seconds is None:
                target=r.final.with_suffix(".incomplete")
                self.log("Recording incomplete or unverified; retained for recovery",target)
                self.promote(r.pending,target);return
            original_seconds=seconds
            partial=(returncode!=0 or seconds+2<expected_seconds)
            requested=context.get("target_seconds") if context else None
            duration_status="unscoped"
            src=r.pending
            if requested in (15,20,30,45,60,90):
                if seconds<requested-.35:
                    partial=True;duration_status="short"
                elif abs(seconds-requested)<=.35:
                    duration_status="met"
                elif not partial:
                    trimmed=self.trim(r.pending,requested)
                    if trimmed:
                        src,seconds=trimmed;duration_status="trimmed"
                    else:duration_status="trim failed — full original retained"
                else:duration_status="partial — original retained"
            target=(r.final.with_name(r.final.stem+"_partial.mp4") if partial else r.final)
            self.promote(src,target)
            if src!=r.pending:
                # The verified, promoted derivative now exists. Remove ONLY
                # this session's redundant raw temporary, never prior clips.
                try:r.pending.unlink()
                except OSError as exc:self.log("Raw temporary retained",str(exc))
            size=target.stat().st_size
            self.log("Recording saved" if target==r.final else "Partial recording saved",
                     str(target),size,"bytes",round(seconds,2),"seconds","source",round(original_seconds,2),
                     "requested",requested,"timing",duration_status)
            return {"seconds":round(seconds,2),"path":str(target),"partial":partial,"bytes":size,
                "source_seconds":round(original_seconds,2),"target_seconds":requested,"duration_status":duration_status,
                "wake_run":context.get("run") if context else None,"wake_cause":context.get("cause") if context else None}
        except OSError as exc:
            self.log("Recording finalization failed; pending file retained if present",str(exc))

    @staticmethod
    def promote(pending,target):
        # No overwrite of existing recordings. Hard link is atomic on local
        # Linux storage; fallback for filesystems that don't support links.
        try:
            os.link(pending,target)
        except OSError as exc:
            if exc.errno not in (errno.EOPNOTSUPP,errno.EPERM,errno.EXDEV,errno.ENOSYS):
                raise
            # Exclusively reserve only a new target, then replace our own
            # zero-byte reservation. Original data stays if promotion fails.
            with target.open("xb"):
                pass
            try:
                os.replace(pending,target)
            except OSError:
                if target.stat().st_size==0:
                    target.unlink()
                raise
        else:
            pending.unlink()

    def recover(self):
        # One previous process may have been interrupted mid-session.
        # Only inspect our own exact file pattern under the recording root;
        # never touch other users' media and never delete completed clips.
        if not self.enabled or not self.mounted():
            return
        root=self.media/self.folder
        try:
            if not root.resolve().is_relative_to(self.media.resolve()):
                return
            for i,pending in enumerate(sorted(root.glob("????-??-??/.*.recording.mp4"))):
                if i>=5:
                    self.log("Recording recovery: more pending files; inspect manually")
                    break
                m=re.fullmatch(r"\.(\d{8}T\d{6}\.\d{6}Z_[0-9a-f]{8})\.recording\.mp4",pending.name)
                if not m or pending.is_symlink() or not pending.resolve().is_relative_to(root.resolve()):
                    continue
                final=pending.with_name(m.group(1)+".mp4")
                self.log("Recovering interrupted recording",str(pending))
                self.finish(Recording(pending,final),None,0)
        except OSError as exc:
            self.log("Recording recovery skipped:",str(exc))
