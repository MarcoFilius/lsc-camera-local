import argparse, socket, struct, subprocess, re, time, pathlib, queue, threading

def exact(s,n):
    b=bytearray()
    while len(b)<n:
        x=s.recv(n-len(b))
        if not x: raise EOFError('doorbell disconnected')
        b.extend(x)
    return bytes(b)

def u24(n): return n.to_bytes(3,'big')
def tag(kind,ts,data):
    return bytes([kind])+u24(len(data))+u24(ts&0xffffff)+bytes([(ts>>24)&255])+b'\0'*3+data+struct.pack('>I',11+len(data))
HEADER=b'FLV\x01\x05\x00\x00\x00\x09\x00\x00\x00\x00'
def nals(data): return [x for x in re.split(b'\x00\x00\x00?\x01',data) if x]
class Mux:
    def __init__(self,out):
        self.out=out; self.base=None; self.last=[0,0]; self.config=None; self.count=[0,0]; out.write(HEADER)
    def record(self,k,ts,data):
        if k==0:
            ns=nals(data); sps=next((x for x in ns if x[0]&31==7),None); pps=next((x for x in ns if x[0]&31==8),None); key=any(x[0]&31==5 for x in ns)
            if self.base is None:
                if not (key and sps and pps): return
                self.base=ts
            t=max(self.last[k],max(0,((ts-self.base+2**31)%2**32)-2**31)); self.last[k]=t
            if sps and pps and self.config!=(sps,pps):
                self.config=(sps,pps); cfg=b'\x01'+sps[1:4]+b'\xff\xe1'+struct.pack('>H',len(sps))+sps+b'\x01'+struct.pack('>H',len(pps))+pps
                self.out.write(tag(9,t,b'\x17\x00\x00\x00\x00'+cfg))
            if not self.config: return
            self.out.write(tag(9,t,bytes([0x17 if key else 0x27,1,0,0,0])+b''.join(struct.pack('>I',len(x))+x for x in ns)))
        else:
            if self.base is None: return
            t=max(self.last[k],max(0,((ts-self.base+2**31)%2**32)-2**31)); self.last[k]=t
            self.out.write(tag(8,t,b'\x72'+data))
        self.count[k]+=1; self.out.flush()

class Live:
    def __init__(self, proc):
        self.proc=proc; self.q=queue.Queue(128); self.failed=False
        self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def run(self):
        try:
            while True:
                b=self.q.get()
                if b is None: break
                self.proc.stdin.write(b); self.proc.stdin.flush()
        except OSError: self.failed=True
        finally:
            try: self.proc.stdin.close()
            except OSError: pass
    def write(self,b):
        if not self.failed:
            try: self.q.put_nowait(b)
            except queue.Full: self.failed=True; self.proc.kill()
    def flush(self):
        # Queue ordering preserves record order; the writer flushes each chunk.
        # Never block the socket reader on FFmpeg pipe I/O.
        pass
    def finish(self):
        try: self.q.put_nowait(None)
        except queue.Full: self.proc.kill()
        try: self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()
        self.thread.join(timeout=2)
