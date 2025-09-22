#!/usr/bin/env python3
# uav_dashboard.py — Single-file ChatGPT-style UAV dashboard
# Run: python3 uav_dashboard.py
# Open: http://127.0.0.1:8900/

import json, sys, urllib.parse, webbrowser, threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import urlopen, Request
from urllib.error import URLError

PORT = 8900

# ---- Upstream endpoints (yours) ----
SENSORS_URL = "http://localhost:8001/sensors"
SCENE_URL   = "http://localhost:8088/scene"
VIDEO_URL   = "http://localhost:8088/video.mjpg"
IMAGES_BASE = "http://localhost:8088/images"
MAP_URL     = "http://127.0.0.1:8002/"   # Your working map server

# --------- HTML (Dashboard) ----------
HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>UAV Mission Dashboard</title>
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <!-- Tailwind via CDN for quick, clean UI -->
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    /* Subtle glass cards */
    .glass { background: rgba(255,255,255,0.7); backdrop-filter: blur(6px); }
    .scroll-slim::-webkit-scrollbar { height: 8px; width: 8px; }
    .scroll-slim::-webkit-scrollbar-thumb { background: #e2e8f0; border-radius: 8px; }
    .badge { font-size: 12px; padding: 2px 8px; border-radius: 9999px; }
    .kbd { border:1px solid #cbd5e1; border-bottom-width:2px; padding:1px 6px; border-radius:6px; background:#fff; }
    .icon-btn { transition: transform .1s ease; }
    .icon-btn:active { transform: scale(0.96); }
    .pulse-dot { box-shadow: 0 0 0 rgba(34,197,94, 0.7); animation: pulse 2s infinite; }
    @keyframes pulse { 0% { box-shadow:0 0 0 0 rgba(34,197,94,0.4);} 70% {box-shadow:0 0 0 15px rgba(34,197,94,0);} 100% {box-shadow:0 0 0 0 rgba(34,197,94,0);} }
    .card { border-radius: 16px; box-shadow: 0 10px 30px rgba(0,0,0,.06); }
  </style>
</head>
<body class="bg-gradient-to-br from-slate-50 to-slate-100 text-slate-900">
  <!-- Header -->
  <header class="sticky top-0 z-20 glass border-b border-white/50">
    <div class="mx-auto max-w-[1500px] px-4 py-3 flex items-center gap-3">
      <div class="w-2 h-2 rounded-full bg-green-500 pulse-dot"></div>
      <h1 class="font-semibold text-lg">UAV Mission Dashboard</h1>
      <span class="text-xs text-slate-500">• live</span>
      <div class="ml-auto flex items-center gap-3 text-sm">
        <span id="hud-mode" class="badge bg-slate-900/90 text-white">Mode: —</span>
        <span id="hud-batt" class="badge bg-emerald-100 text-emerald-700">Batt: —%</span>
        <span id="hud-sats" class="badge bg-sky-100 text-sky-700">Sats: —</span>
        <span id="hud-alt"  class="badge bg-amber-100 text-amber-700">Alt: — m</span>
        <span id="hud-spd"  class="badge bg-indigo-100 text-indigo-700">Speed: — m/s</span>
        <span id="hud-ts"   class="hidden md:inline text-xs text-slate-500"></span>
      </div>
    </div>
  </header>

  <!-- Main grid -->
  <main class="mx-auto max-w-[1500px] px-4 py-4 grid grid-cols-1 xl:grid-cols-3 gap-4">
    <!-- Left: Prompt / Chat-like -->
    <section class="xl:col-span-1 card bg-white overflow-hidden">
      <div class="p-4 border-b">
        <h2 class="font-semibold">Mission Prompt</h2>
        <p class="text-xs text-slate-500">Type a mission like “survey grid at 30m, take photo on detection, RTL”.</p>
      </div>
      <div id="chat-log" class="p-4 h-[280px] overflow-auto scroll-slim space-y-3">
        <!-- Chat bubbles will appear here -->
      </div>
      <form id="prompt-form" class="border-t p-3 flex items-center gap-2">
        <button type="button" id="mic-btn" class="icon-btn p-2 rounded-full bg-slate-100 hover:bg-slate-200" title="Voice">
          🎤
        </button>
        <input id="prompt-input" class="flex-1 rounded-lg border border-slate-200 px-3 py-2 outline-none focus:ring-2 focus:ring-indigo-500" placeholder="Enter mission…" />
        <button class="px-3 py-2 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700">Send</button>
      </form>
    </section>

    <!-- Middle: Video + Map -->
    <section class="xl:col-span-2 grid grid-rows-2 gap-4">
      <!-- Video -->
      <div class="card bg-white overflow-hidden">
        <div class="p-3 flex items-center justify-between border-b">
          <div class="flex items-center gap-2">
            <span class="font-semibold">Live Video</span>
            <span class="text-xs text-slate-500">/video.mjpg</span>
          </div>
          <div class="text-xs text-slate-500">Tip: press <span class="kbd">f</span> to fullscreen</div>
        </div>
        <div class="relative">
          <!-- MJPEG streams best in <img> -->
          <img id="video" src="/video.mjpg" class="w-full h-[280px] object-contain bg-black" alt="Live video" />
          <button id="video-full" class="absolute top-3 right-3 px-3 py-1 text-xs bg-slate-900/80 text-white rounded-md">Fullscreen</button>
        </div>
      </div>

      <!-- Map + toggles -->
      <div class="card bg-white overflow-hidden">
        <div class="p-3 flex items-center justify-between border-b">
          <div class="flex items-center gap-2">
            <span class="font-semibold">Live Map</span>
            <span class="text-xs text-slate-500">QGC-style trail & heading</span>
          </div>
          <div class="flex items-center gap-2">
            <button id="toggle-telemetry" class="text-xs px-3 py-1 rounded-md bg-slate-100 hover:bg-slate-200">Telemetry</button>
            <button id="toggle-detections" class="text-xs px-3 py-1 rounded-md bg-slate-100 hover:bg-slate-200">Detections</button>
            <button id="toggle-gallery" class="text-xs px-3 py-1 rounded-md bg-slate-100 hover:bg-slate-200">Gallery</button>
          </div>
        </div>

        <div class="grid md:grid-cols-2 gap-0">
          <!-- Map iframe uses your working server at 8002 -->
          <iframe src="__MAP_URL__" class="w-full h-[320px] border-0" title="Map"></iframe>

          <!-- Right side: Panels -->
          <div class="p-3 flex flex-col gap-3">
            <!-- Telemetry panel -->
            <div id="panel-telemetry" class="glass rounded-xl p-3 hidden">
              <h3 class="font-semibold mb-2">Telemetry</h3>
              <div id="telemetry-grid" class="grid grid-cols-2 gap-2 text-sm">
                <!-- Populated by JS -->
              </div>
            </div>

            <!-- Detections panel -->
            <div id="panel-detections" class="glass rounded-xl p-3 hidden">
              <h3 class="font-semibold mb-2">Detections</h3>
              <div id="detections-list" class="space-y-2 max-h-[220px] overflow-auto scroll-slim text-sm"></div>
            </div>

            <!-- Gallery panel -->
            <div id="panel-gallery" class="glass rounded-xl p-3 hidden">
              <div class="flex items-center justify-between">
                <h3 class="font-semibold">Gallery</h3>
                <button id="refresh-gallery" class="text-xs px-2 py-1 rounded-md bg-slate-100 hover:bg-slate-200">Refresh</button>
              </div>
              <div id="gallery-grid" class="mt-2 grid grid-cols-3 gap-2 max-h-[220px] overflow-auto scroll-slim">
                <!-- Thumbs -->
              </div>
              <div class="mt-2 text-xs text-slate-500">Looks in <code>/images</code> via the proxy.</div>
            </div>
          </div>
        </div>
      </div>
    </section>
  </main>

<script>
/* ---------- Utilities ---------- */
const $ = sel => document.querySelector(sel);
const $$ = sel => Array.from(document.querySelectorAll(sel));
const get = (o,p,d=undefined)=>p.split('.').reduce((a,k)=>a && a[k]!=null? a[k]:d, o);
function num(v, d=NaN) { if (typeof v==='number') return v; if (typeof v==='string'){ const m=v.match(/-?\\d+(\\.\\d+)?/); return m? parseFloat(m[0]):d; } return d; }
const fmt = n => (typeof n==='number' && !Number.isNaN(n)) ? n.toFixed(2) : '—';

/* ---------- Prompt/Mic ---------- */
const chatLog = $('#chat-log');
function pushChat(role, text) {
  const bubble = document.createElement('div');
  bubble.className = role === 'user'
    ? 'ml-auto max-w-[85%] rounded-2xl px-3 py-2 bg-indigo-600 text-white shadow'
    : 'mr-auto max-w-[85%] rounded-2xl px-3 py-2 bg-slate-100 text-slate-900 shadow';
  bubble.textContent = text;
  chatLog.appendChild(bubble);
  chatLog.scrollTop = chatLog.scrollHeight;
}
$('#prompt-form').addEventListener('submit', (e)=>{
  e.preventDefault();
  const input = $('#prompt-input');
  const value = (input.value || '').trim();
  if (!value) return;
  pushChat('user', value);
  // TODO: send to your planner API if available
  // fetch('/mission', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({prompt:value})});
  input.value = '';
});
$('#mic-btn').addEventListener('click', ()=>{
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { alert('Speech recognition not supported in this browser.'); return; }
  const rec = new SR(); rec.lang = 'en-US'; rec.interimResults = false;
  rec.onresult = (e)=> { $('#prompt-input').value = e.results[0][0].transcript; };
  rec.start();
});

/* ---------- Fullscreen video ---------- */
$('#video-full').addEventListener('click', ()=>{
  const el = $('#video');
  if (el.requestFullscreen) el.requestFullscreen();
});

/* ---------- Toggles ---------- */
function toggle(id){ const el = $('#'+id); el.classList.toggle('hidden'); }
$('#toggle-telemetry').onclick = ()=> toggle('panel-telemetry');
$('#toggle-detections').onclick = ()=> toggle('panel-detections');
$('#toggle-gallery').onclick   = ()=> toggle('panel-gallery');

/* ---------- Live telemetry ---------- */
async function fetchJSON(path) {
  const q = path.includes('?') ? '&' : '?';
  const res = await fetch(path + q + 'ts=' + Date.now(), { cache:'no-store' });
  if (!res.ok) throw new Error('HTTP '+res.status);
  return await res.json();
}

function updateHUD(data){
  $('#hud-mode').textContent = 'Mode: ' + (get(data,'status.flight_mode','—'));
  const batt = num(get(data,'battery.remaining'));
  $('#hud-batt').textContent = 'Batt: ' + (Number.isNaN(batt) ? '—' : batt) + '%';
  $('#hud-sats').textContent = 'Sats: ' + (get(data,'gps.num_satellites','—'));
  const alt = num(get(data,'position.rel_alt_m'), NaN) || num(get(data,'gps.position.rel_alt_m'), NaN) || num(get(data,'gps.rel_alt_m'), NaN);
  $('#hud-alt').textContent = 'Alt: ' + (Number.isNaN(alt) ? '—' : fmt(alt)) + ' m';
  const vn = num(get(data,'velocity_ned.north_m_s'),0), ve = num(get(data,'velocity_ned.east_m_s'),0), vd = num(get(data,'velocity_ned.down_m_s'),0);
  const spd = Math.hypot(vn,ve,vd);
  $('#hud-spd').textContent = 'Speed: ' + fmt(spd) + ' m/s';
  $('#hud-ts').textContent = get(data,'timestamp','');
}

function renderTelemetryGrid(data){
  const rows = [
    ['Armed', String(get(data,'status.armed','—'))],
    ['In Air', String(get(data,'status.in_air','—'))],
    ['Fix', get(data,'gps.fix_type','—')],
    ['Heading°', fmt(num(get(data,'heading_deg')) || num(get(data,'attitude.euler_deg.yaw_deg')))],
    ['Lat', fmt(num(get(data,'position.lat_deg')) || num(get(data,'gps.position.lat_deg')) || num(get(data,'gps.lat_deg')))],
    ['Lon', fmt(num(get(data,'position.lon_deg')) || num(get(data,'gps.position.lon_deg')) || num(get(data,'gps.lon_deg')))],
    ['Abs Alt (m)', fmt(num(get(data,'position.abs_alt_m')) || num(get(data,'gps.position.abs_alt_m')))],
    ['Rel Alt (m)', fmt(num(get(data,'position.rel_alt_m')) || num(get(data,'gps.position.rel_alt_m')))],
    ['Voltage (V)', fmt(num(get(data,'battery.voltage_v')))],
    ['Current (A)', fmt(num(get(data,'battery.current_a')))],
    ['RC avail', String(get(data,'rc.available','—'))],
    ['Home OK', String(get(data,'health.home_position_ok','—'))],
  ];
  $('#telemetry-grid').innerHTML = rows.map(([k,v]) => `
    <div class="p-2 rounded-lg bg-white/70 border border-slate-200">
      <div class="text-[11px] text-slate-500">${k}</div>
      <div class="text-sm font-medium">${v}</div>
    </div>
  `).join('');
}

/* ---------- Live detections (/scene) ---------- */
function renderDetections(scene){
  const list = $('#detections-list');
  if (!scene) { list.innerHTML = '<div class="text-xs text-slate-500">No data.</div>'; return; }
  let dets = get(scene,'detections',[]);
  // Accept either array of objects or keyed dictionary
  if (!Array.isArray(dets) && typeof dets === 'object') dets = Object.values(dets);

  if (!dets || dets.length === 0) {
    list.innerHTML = '<div class="text-xs text-slate-500">No detections.</div>'; return;
  }
  list.innerHTML = dets.slice(0,50).map((d,i)=>{
    const name = d['Object Name'] || d.class || d.label || 'object';
    const conf = num(d['Confidence']||d['Confidence Level']||d.confidence, NaN);
    const xyz  = [num(get(d,'Center.x_m')), num(get(d,'Center.y_m')), num(get(d,'Center.z_m'))];
    const gps  = get(d,'estimated_global') || get(d,'GPS');
    const gpst = gps ? `lat:${fmt(num(gps.lat))} lon:${fmt(num(gps.lon))} alt:${fmt(num(gps.alt))}` : '';
    return `
      <div class="p-2 border border-slate-200 rounded-lg bg-white/70">
        <div class="flex items-center justify-between">
          <div class="font-medium">${name}</div>
          <div class="text-xs text-slate-500">#${i+1}</div>
        </div>
        <div class="text-xs text-slate-600">conf: ${Number.isNaN(conf)?'—':conf.toFixed(2)}</div>
        <div class="text-xs text-slate-600">X:${fmt(xyz[0])} Y:${fmt(xyz[1])} Z:${fmt(xyz[2])}</div>
        ${gpst ? `<div class="text-xs text-slate-600">${gpst}</div>` : ''}
      </div>
    `;
  }).join('');
}

/* ---------- Gallery (/images) ---------- */
async function loadGallery(){
  const grid = $('#gallery-grid');
  async function tryJSON(url){
    try { const r = await fetch(url + '?ts='+Date.now()); if (r.ok) return await r.json(); } catch(e) {}
    return null;
  }
  async function tryListHTML(){
    try {
      const r = await fetch('/images/?ts='+Date.now(), {cache:'no-store'});
      if (!r.ok) return [];
      const html = await r.text();
      // crude parse for href="*.jpg|png|jpeg"
      const rx = /href="([^"]+\.(?:jpg|jpeg|png|gif))"/gi;
      const files = []; let m;
      while ((m = rx.exec(html)) !== null) files.push(m[1]);
      return files.map(f=> '/images/'+f.replace(/^.*\/images\/?/,''));
    } catch(e){ return []; }
  }
  // Option 1: manifest
  let files = [];
  const m1 = await tryJSON('/images/manifest.json');
  if (m1 && Array.isArray(m1.files)) {
    files = m1.files.map(x=> '/images/'+x);
  } else {
    // Option 2: index.json
    const m2 = await tryJSON('/images/index.json');
    if (m2 && Array.isArray(m2)) files = m2.map(x=> '/images/'+x);
    else files = await tryListHTML();
  }
  if (files.length === 0) {
    grid.innerHTML = `<div class="col-span-3 text-xs text-slate-500">No images found. Open <a class="underline" href="/images/" target="_blank">/images/</a></div>`;
    return;
  }
  // Show latest first
  files.sort().reverse();
  const thumbs = files.slice(0, 15).map(src => `
    <a href="${src}" target="_blank" class="block">
      <img src="${src}" class="w-full h-24 object-cover rounded-lg border border-slate-200"/>
    </a>
  `).join('');
  grid.innerHTML = thumbs;
}
$('#refresh-gallery').onclick = ()=> loadGallery();

/* ---------- Poll loops ---------- */
async function tickSensors(){
  try {
    const data = await fetchJSON('/sensors');
    updateHUD(data);
    renderTelemetryGrid(data);
  } catch(e){
    // Soft fail
  }
}
async function tickScene(){
  try {
    const data = await fetchJSON('/scene');
    renderDetections(data);
  } catch(e){}
}
setInterval(tickSensors, 1000);
setInterval(tickScene, 1000);
tickSensors(); tickScene();
loadGallery();
</script>
</body>
</html>
""".replace("__MAP_URL__", MAP_URL)

# -------------- Server / Proxy --------------
class DashboardHandler(SimpleHTTPRequestHandler):
    def _send_ok_headers(self, ctype="text/html; charset=utf-8", extra=None):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        # Kill caching
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        if extra:
            for k,v in extra.items():
                self.send_header(k,v)
        self.end_headers()

    def _proxy_json(self, target_base):
        # forward query string (for cache-buster)
        parsed = urllib.parse.urlparse(self.path)
        qs = f"?{parsed.query}" if parsed.query else ""
        target = f"{target_base}{qs}"
        try:
            with urlopen(Request(target, headers={"User-Agent":"DashProxy/1.0"}), timeout=5) as r:
                body = r.read()
                self._send_ok_headers("application/json")
                self.wfile.write(body)
        except URLError as e:
            msg = json.dumps({"error": str(e), "target": target}).encode()
            self.send_response(502)
            self.send_header("Content-Type","application/json")
            self.end_headers()
            self.wfile.write(msg)

    def _proxy_bytes_stream(self, target):
        # Stream bytes (for MJPEG)
        try:
            with urlopen(Request(target, headers={"User-Agent":"DashProxy/1.0"}), timeout=10) as r:
                ctype = r.info().get_content_type() or "application/octet-stream"
                # Try to forward upstream content-type (often multipart/x-mixed-replace;boundary=...)
                raw_ct = r.info().get("Content-Type", ctype)
                self._send_ok_headers(raw_ct)
                while True:
                    chunk = r.read(16384)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except Exception as e:
            try:
                self.send_response(502)
                self.send_header("Content-Type","text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(f"Stream error: {e}".encode())
            except Exception:
                pass

    def do_GET(self):
        # Root -> dashboard HTML
        if self.path in ("/", "/index.html"):
            self._send_ok_headers()
            self.wfile.write(HTML.encode("utf-8"))
            return

        # JSON proxies
        if self.path.startswith("/sensors"):
            return self._proxy_json(SENSORS_URL)
        if self.path.startswith("/scene"):
            return self._proxy_json(SCENE_URL)

        # Images (gallery) proxy (paths under /images/*)
        if self.path.startswith("/images"):
            # Forward full path after /images to upstream /images
            suffix = self.path[len("/images"):]
            target = IMAGES_BASE + suffix
            # If requesting a directory, return upstream HTML listing
            try:
                with urlopen(Request(target, headers={"User-Agent":"DashProxy/1.0"}), timeout=5) as r:
                    data = r.read()
                    ctype = r.info().get_content_type() or "text/html; charset=utf-8"
                    self._send_ok_headers(ctype)
                    self.wfile.write(data)
            except URLError as e:
                self.send_response(502)
                self.send_header("Content-Type","text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(f"Proxy error: {e}".encode())
            return

        # MJPEG stream proxy
        if self.path.startswith("/video.mjpg"):
            return self._proxy_bytes_stream(VIDEO_URL)

        # Fallback: 404
        self.send_response(404)
        self.end_headers()
        self.wfile.write(b"Not found.")

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), DashboardHandler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"🧭 UAV Dashboard running at {url}")
    print(f"↪ Proxies: /sensors -> {SENSORS_URL} | /scene -> {SCENE_URL} | /video.mjpg -> {VIDEO_URL} | /images/* -> {IMAGES_BASE}/*")
    try:
        # Open in a separate thread so server prints remain visible
        threading.Thread(target=lambda: webbrowser.open(url), daemon=True).start()
    except Exception:
        pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down…")
        server.server_close()
        sys.exit(0)

