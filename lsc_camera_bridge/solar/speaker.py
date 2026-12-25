"""Explicit, short IPC271 speaker tone test using the proven IPB217 framing.
No inbound audio service, microphone capture, wake request or flash action.
"""
import math,socket,threading,time
from pathlib import Path

PORT=8557
PACKET=320
INTERVAL=.04
# 3 tones in 1.2s, amplitude 10% full scale, gentle 20ms ramps.
# The device's existing stock volume is not modified.
def alaw(pcm):
    # G.711 A-law (16-bit PCM, 13-bit internal amplitude).
    x=pcm>>3
    if x>=0:mask=0xd5
    else:mask=0x55;x=-x-1
    seg=0
    while seg<8 and x>((0x20<<seg)-1):
        seg+=1
    if seg>=8:return 0x7f^mask
    value=(seg<<4)|((x>>(1 if seg<2 else seg))&15)
    return value^mask

def test_tone():
    out=bytearray()
    for freq in (440,660,880):
        for i in range(3200):
            if i>=2400:p=0
            else:
                envelope=min(1.,i/160,(2399-i)/160)
                p=round(3276*max(0,envelope)*math.sin(2*math.pi*freq*i/8000))
            out.append(alaw(p))
    assert len(out)==9600
    return bytes(out)
TONE=test_tone()

def discovery(base):
    yield "button","speaker_test",{"name":"Speaker test (short tone)","command_topic":base+"/speaker/test","payload_press":"PRESS","icon":"mdi:speaker-play"}
    yield "binary_sensor","speaker_ready",{"name":"Speaker test ready","state_topic":base+"/speaker/ready","payload_on":"ON","payload_off":"OFF"}
    yield "sensor","speaker_test_status",{"name":"Speaker test status","state_topic":base+"/speaker/state","value_template":"{{ value_json.status }}","json_attributes_topic":base+"/speaker/state"}

class Speaker:
    def __init__(self,host,device,base,publish,log,active_run,stop):
        self.host=host;self.device=device;self.base=base;self.publish=publish;self.log=log
        self.active_run=active_run;self.stop=stop
        self.lock=threading.Lock();self.run=0;self.deadline=0;self.attempts=0;self.last_press=0
        self.status="Awaiting native speaker receiver and live AV";self.sent=0;self.busy=False
        self.thread=None
    def _available(self):
        return self.run>0 and time.monotonic()<self.deadline and self.active_run()==self.run and not self.stop.is_set()
    def _emit(self):
        self.publish(self.base+"/speaker/ready","ON" if self._available() and not self.busy and self.attempts<2 else "OFF",True)
        self.publish(self.base+"/speaker/state",{"status":self.status,"wake_run":self.run or None,"packets_sent":self.sent,"attempts":self.attempts},True)
    def announce(self):
        with self.lock:self._emit()
    def mark_ready(self,run,uptime):
        # The HTTP handler checked the source address and fresh matching config
        # report. A duplicate cannot reset attempts or prolong the deadline.
        with self.lock:
            if run<=self.run or not 0<=uptime<22:return False
            self.run=run;self.deadline=time.monotonic()+max(0,120-uptime)
            self.attempts=0;self.sent=0
            self.status="Receiver ready — waiting for fresh live AV"
            if self._available():self.status="Ready — press to play short tone"
            self._emit();self.log("IPC271 speaker receiver ready",run,"uptime",uptime)
            return True
    def media_changed(self):
        with self.lock:
            if self._available() and self.attempts==0 and not self.busy:self.status="Ready — press to play short tone"
            elif not self._available() and not self.busy and self.status.startswith("Ready"):
                self.status="Awaiting fresh live AV — no audio queued"
            self._emit()
    def request(self):
        with self.lock:
            if not self._available() or self.busy or self.attempts>=2 or time.monotonic()-self.last_press<3:
                self.log("IPC271 speaker test ignored: receiver/AV not ready, busy or wake limit")
                return False
            self.busy=True;self.attempts+=1;self.last_press=time.monotonic()
            run=self.run;self.sent=0;self.status="Sending short tone";self._emit()
            self.thread=threading.Thread(target=self._send,args=(run,),daemon=True);self.thread.start()
            return True
    def _send(self,run):
        sent=0;status="Tone stopped"
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                s.bind((self.host,0));start=time.monotonic()
                for i in range(0,len(TONE),PACKET):
                    if self.stop.wait(max(0,start+i/8000-time.monotonic())):break
                    with self.lock:
                        if self.run!=run or not self._available():break
                    if s.sendto(TONE[i:i+PACKET],(self.device,PORT))!=PACKET:raise OSError("short datagram")
                    sent+=1
            status=("Tone packets sent — audible playback not yet confirmed" if sent==len(TONE)//PACKET else "Tone stopped — wake/session ended")
        except OSError as exc:
            status="Speaker UDP send failed";self.log("IPC271 speaker send error",str(exc))
        finally:
            with self.lock:
                # A later wake must never inherit the old result/attempt count.
                if self.run==run:self.sent=sent;self.status=status
                self.busy=False;self._emit()
                self.log("IPC271 speaker test",run,sent,"packets;",status)
