"""Short-lived, explicit LAN viewer leases. No remote wake."""
import ipaddress
import json
import secrets
import threading
import time
from urllib.request import urlopen

API_PORT = 29997
LAN = ipaddress.ip_network("192.168.50.0/24")

def lan_peer(peer):
    try:
        ip = ipaddress.ip_address(peer)
        return ip in LAN or ip.is_loopback
    except ValueError:
        return False

class ViewRegistry:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.tokens = {}

    def prune(self, now):
        for token, (_, born, beat) in list(self.tokens.items()):
            if now-born >= 130 or now-beat >= 6:
                del self.tokens[token]

    def start(self, peer):
        with self.lock:
            now = self.clock()
            self.prune(now)
            if len(self.tokens) >= 16:
                return None
            token = secrets.token_hex(16)
            self.tokens[token] = (peer, now, now)
            return token

    def heartbeat(self, peer, token):
        with self.lock:
            now = self.clock()
            self.prune(now)
            entry = self.tokens.get(token)
            if entry is None or entry[0] != peer:
                return False
            self.tokens[token] = (peer, entry[1], now)
            return True

    def stop(self, peer, token):
        with self.lock:
            entry = self.tokens.get(token)
            if entry is not None and entry[0] == peer:
                del self.tokens[token]
                return True
            return False

    def active(self):
        with self.lock:
            self.prune(self.clock())
            return bool(self.tokens)

def api_get(path, timeout=.35):
    with urlopen(f"http://127.0.0.1:{API_PORT}{path}", timeout=timeout) as response:
        data = response.read(65537)
        if len(data) > 65536:
            raise ValueError("API response too large")
        return json.loads(data)

def reader_online():
    try:
        item = api_get("/v3/paths/get/doorbell-hold")
        if not isinstance(item, dict) or item.get("name") != "doorbell-hold":
            return False
        if item.get("online", item.get("ready")) is not True:
            return False
        readers = item.get("readers")
        return isinstance(readers, list) and any(
            isinstance(r, dict) and r.get("type") == "webRTCSession"
            and isinstance(r.get("id"), str) and bool(r["id"])
            for r in readers)
    except (OSError, ValueError, TypeError):
        return False

def page(host, port, embedded=False):
    # Only fixed server configuration is interpolated; no user input.
    return (HA_HTML if embedded else HTML).replace("MEDIA_URL", f"http://{host}:{port}/doorbell-hold?muted=false&controls=true").encode()

HTML = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>LSC Doorbell — intentional live view</title>
<style>
body{font:16px system-ui,sans-serif;color:#e8edf2;background:#17202a;margin:24px auto;padding:0 16px;max-width:860px}
h1{font-size:1.6rem}p{line-height:1.5;color:#bac7d5}button{font:inherit;padding:12px 20px;margin:0 8px 12px 0;border:0;border-radius:8px;cursor:pointer;background:#42b8ae;color:#092c2a}
button:disabled{opacity:.5}#stop{background:#e6ab84;color:#302015}iframe{width:100%;aspect-ratio:16/9;border:0;border-radius:8px;background:#0a1018}
#status{padding:14px;background:#263444;border-radius:8px;min-height:1.2em}
</style>
<h1>Doorbell · Live view</h1>
<p>Start viewing before triggering the PIR or ringing. This visible page can extend a PIR wake while video is actually connected, up to 120 seconds from doorbell boot. It cannot wake a sleeping doorbell. Stop viewing or leave the page to release the lease.</p>
<button id="start">Start viewing</button><button id="stop" disabled>Stop viewing</button>
<p id="status" role="status">Standby — no viewing lease requested.</p>
<div id="player"></div>
<script>
const start=document.getElementById('start'),stop=document.getElementById('stop'),status=document.getElementById('status'),player=document.getElementById('player');
let token=null, epoch=0, heartbeat=null, limit=null;
function post(path,body='',keepalive=false){return fetch('/view/'+path,{method:'POST',body,keepalive,cache:'no-store'});}
function release(message){
  epoch++; clearInterval(heartbeat);clearTimeout(limit);
  const old=token;token=null;player.replaceChildren();start.disabled=false;stop.disabled=true;
  status.textContent=message;
  if(old)post('stop',old,true).catch(()=>{});
}
start.onclick=async()=>{
  if(document.hidden)return;
  const myEpoch=++epoch;start.disabled=true;stop.disabled=false;status.textContent='Requesting live view…';
  try{
    const r=await post('start');if(!r.ok)throw Error();
    const t=(await r.text()).trim();if(!/^[a-f0-9]{32}$/.test(t))throw Error();
    if(epoch!==myEpoch||document.hidden){post('stop',t,true).catch(()=>{});return;}
    token=t;
    const f=document.createElement('iframe');f.src='MEDIA_URL';f.allow='autoplay; fullscreen';f.title='Live doorbell video and audio';player.replaceChildren(f);
    status.textContent='Viewing requested — lease depends on active video. Stop when finished.';
    heartbeat=setInterval(async()=>{
      if(!token||document.hidden){release('Viewing stopped.');return;}
      const old=token;
      try{const r=await post('heartbeat',old);if(!r.ok)throw Error();}
      catch(e){if(token===old)release('Viewing lease expired or bridge unavailable. Start again to reconnect.');}
    },2000);
    limit=setTimeout(()=>release('Viewing request expired. Start again if needed.'),125000);
  }catch(e){if(epoch===myEpoch)release('Viewer unavailable. The normal dashboard still works.');}
};
stop.onclick=()=>release('Viewing stopped — no more lease renewals.');
document.addEventListener('visibilitychange',()=>{if(document.hidden)release('Viewing stopped because this page was hidden.');});
window.addEventListener('pagehide',()=>release('Viewing stopped.'));
</script></html>"""

# Separate dashboard-only document. The proven V30 standalone page and
# the lease, reader check, and device protocol are deliberately unchanged.
HA_HTML = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>LSC Doorbell — extended live view</title>
<style>
:root{color-scheme:light dark;--fg:#263449;--bg:#f7f8fa;--sub:#526175;--primary:#097d77;--stop:#a54b1f}
@media(prefers-color-scheme:dark){:root{--fg:#eef2f5;--bg:#20252b;--sub:#bac7d5;--primary:#168e84;--stop:#ae5529}}
*{box-sizing:border-box}
body{font:14px system-ui,sans-serif;margin:0;padding:10px;background:var(--bg);color:var(--fg);height:100dvh;min-height:160px;display:flex;flex-direction:column;gap:8px}
#controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
button{font:600 13px system-ui,sans-serif;border:0;border-radius:7px;padding:9px 12px;cursor:pointer;color:#fff;background:var(--primary)}
#stop{background:var(--stop)}button:disabled{opacity:.45;cursor:default}#status{font-size:12px;color:var(--sub);margin:0}
#player{flex:1;min-height:0;border-radius:8px;overflow:hidden;background:#141e2a;display:grid;place-items:center;color:#c3ccd6}
#player iframe{width:100%;height:100%;border:0;display:block}#placeholder{padding:12px;text-align:center}
</style>
<div id="controls"><button id="start" disabled>Start viewing</button><button id="stop" disabled>Stop viewing</button></div>
<p id="status" role="status">Standby — no viewing lease requested.</p>
<div id="player"><div id="placeholder">Start viewing, then trigger the PIR or ring the doorbell.</div></div>
<script>
const start=document.getElementById('start'),stop=document.getElementById('stop'),status=document.getElementById('status'),player=document.getElementById('player');
const embedded=window.self!==window.top;
let inView=!embedded, token=null, epoch=0, heartbeat=null, limit=null, starting=false;
function visible(){return !document.hidden&&inView;}
function idle(){return token===null&&!starting;}
function buttons(){start.disabled=!visible()||!idle();stop.disabled=idle();}
function placeholder(){const p=document.createElement('div');p.id='placeholder';p.textContent='Start viewing, then trigger the PIR or ring the doorbell.';player.replaceChildren(p);}
function post(path,body='',keepalive=false){return fetch('/view/'+path,{method:'POST',body,keepalive,cache:'no-store'});}
function release(message){
  epoch++;clearInterval(heartbeat);clearTimeout(limit);
  const old=token;token=null;starting=false;placeholder();buttons();
  status.textContent=message;
  if(old)post('stop',old,true).catch(()=>{});
}
function checkVisibility(){
  if(!visible()&&!idle())release('Viewing stopped because this dashboard card is no longer visible.');
  else buttons();
}
start.onclick=async()=>{
  if(!visible()||!idle())return;
  const myEpoch=++epoch;starting=true;buttons();status.textContent='Requesting live view…';
  try{
    const r=await post('start');if(!r.ok)throw Error();
    const t=(await r.text()).trim();if(!/^[a-f0-9]{32}$/.test(t))throw Error();
    if(epoch!==myEpoch||!visible()){post('stop',t,true).catch(()=>{});if(epoch===myEpoch)release('Viewing stopped.');return;}
    token=t;starting=false;buttons();
    const f=document.createElement('iframe');f.src='MEDIA_URL';f.allow='autoplay; fullscreen';f.title='Live doorbell video and audio';player.replaceChildren(f);
    status.textContent='Viewing requested • awake PIR session may extend to 120s from boot.';
    heartbeat=setInterval(async()=>{
      if(!token||!visible()){release('Viewing stopped.');return;}
      const old=token;
      try{const r=await post('heartbeat',old);if(!r.ok)throw Error();}
      catch(e){if(token===old)release('Lease expired or bridge unavailable. Start again.');}
    },2000);
    limit=setTimeout(()=>release('Viewing request expired. Start again if needed.'),125000);
  }catch(e){if(epoch===myEpoch)release('Viewer unavailable. The passive view remains independent.');}
};
stop.onclick=()=>release('Viewing stopped — no more lease renewals.');
document.addEventListener('visibilitychange',checkVisibility);
window.addEventListener('pagehide',()=>release('Viewing stopped.'));
if(embedded){
  if('IntersectionObserver' in window){
    // The implicit-root observer measures intersection with the top-level
    // viewport, including clipping by cross-origin ancestor iframes.
    // Require some of the viewing card to be on screen. Fail closed until
    // the first observation, and never auto-restart when it returns.
    const observer=new IntersectionObserver(entries=>{
      const e=entries[entries.length-1];inView=e.isIntersecting&&e.intersectionRatio>=0.15;
      checkVisibility();
    },{threshold:[0,0.15]});
    observer.observe(document.body);
  }else status.textContent='Dashboard visibility detection unavailable. Use the standalone viewer instead.';
}
buttons();
</script></html>"""
