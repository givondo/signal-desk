"""The Northcharts Advisor app: a chat-first app of its own, separate from the desk website.

The Advisor service serves it on port 8897. On this computer it opens in its own window
(and can be installed as its own app). Phones can use it too, over your Wi-Fi or Tailscale,
after pairing with a PIN; Telegram is the other way to text it from a phone.
Standard library only.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import northcharts_advisor as na

ADV = None                      # the running Advisor, set by serve()
_ctx = {"ts": 0, "data": {}}
_fails = {}


def local_ips():
    ips = set()
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            ips.add(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    out = []
    for ip in sorted(ips):
        a = ipaddress.ip_address(ip)
        if a.is_loopback:
            continue
        kind = "Tailscale" if a in ipaddress.ip_network("100.64.0.0/10") else "Wi-Fi" if a.is_private else ""
        if kind:
            out.append({"ip": ip, "kind": kind})
    return out


def context():
    """The strip at the top of the app: regime, risk, review queue, next routine."""
    if time.time() - _ctx["ts"] < 60 and _ctx["data"]:
        d = dict(_ctx["data"])
    else:
        desk = ADV.desk if ADV else na.Desk()
        pb = desk.safe("/api/playbook", {}, timeout=20) or {}
        q = (desk.safe("/api/journal/queue", {}, timeout=10) or {}).get("count", 0)
        reg, rr = pb.get("regime") or {}, pb.get("risk_room") or {}
        d = {"regime": reg.get("verdict"), "favoured": reg.get("favoured"), "half": (reg.get("vol_mult") or 1) < 1,
             "risk_usd": rr.get("combined_risk_usd"), "accounts": len(rr.get("accounts") or []),
             "stopped": bool(rr.get("stopped")), "queue": q, "desk": bool(pb)}
        _ctx.update(ts=time.time(), data=d)
    st = na.status()
    d.update({"next": (st.get("next") or [None])[0], "brain": ADV.brain.mode if ADV else st["brain"],
              "brain_note": ADV.brain.note if ADV else st["brain_note"], "thinking": bool(ADV and ADV.thinking),
              "live": (dict(ADV.live) if ADV and ADV.live else None)})
    return d


def manifest(cloud: bool = False):
    base = "/advisor/app/" if cloud else "/"
    return json.dumps({
        "name": "Northcharts Advisor", "short_name": "Advisor",
        "description": "Your always-on trading advisor: briefs, alerts and sized ideas you approve.",
        "id": "/advisor-app", "start_url": base + "?source=app", "scope": base, "display": "standalone",
        "background_color": "#ffffff", "theme_color": "#ffffff",
        "icons": [{"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                  {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                  {"src": "/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
    }).encode()


SW = b"""// Northcharts Advisor: network first; the last copy of the app shows if the PC is unreachable.
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  const r = e.request;
  if (r.method !== 'GET' || r.mode !== 'navigate') return;
  e.respondWith(fetch(r).then(res => { if (res.ok) { const c = res.clone(); caches.open('advisor-v1').then(x => x.put('/', c)); } return res; })
    .catch(() => caches.match('/')));
});
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "NorthchartsAdvisor/" + na.VERSION

    def log_message(self, *a):
        pass

    # -------------------------------------------------------- helpers
    def _send(self, code, ctype, body, headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200, headers=None):
        self._send(code, "application/json", json.dumps(obj, default=str).encode(), headers)

    def _body(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        if n > 200_000:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def _local(self):
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False

    def _paired(self):
        if self._local():
            return True
        cookie = self.headers.get("Cookie", "")
        tok = next((c.split("=", 1)[1] for c in cookie.split("; ") if c.startswith("nc_adv=")), "")
        return bool(tok) and any(hmac.compare_digest(tok, t) for t in na.load_secrets().get("pair_tokens", []))

    # -------------------------------------------------------- routes
    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p == "/manifest.webmanifest":
            return self._send(200, "application/manifest+json", manifest())
        if p == "/sw.js":
            return self._send(200, "text/javascript", SW)
        if p.startswith("/icons/") or p == "/favicon.ico":
            import northchart_pwa
            got = northchart_pwa.serve(p)
            return self._send(200, got[0], got[1]) if got else self._send(404, "text/plain", b"not found")
        if not self._paired():
            if p.startswith("/api/"):
                return self._json({"ok": False, "error": "pair this phone first"}, 401)
            return self._send(200, "text/html; charset=utf-8", page(PAIR_PAGE))
        if p in ("/", "/index.html"):
            return self._send(200, "text/html; charset=utf-8", page(APP_PAGE))
        if p in ("/api/thread", "/api/advisor/thread"):
            since = float((parse_qs(u.query).get("since") or ["0"])[0] or 0)
            items = [i for i in reversed(na.inbox(200)) if i["ts"] > since]
            return self._json({"items": items, "context": context()})
        if p == "/api/context":
            return self._json(context())
        if p == "/api/phone":
            cfg = na.load_config()
            return self._json({"on": cfg["phone"]["on"], "pin": cfg["phone"]["pin"] if self._local() else "",
                               "port": cfg.get("app_port", 8897), "ips": local_ips(), "local": self._local()})
        if p.startswith("/api/advisor/"):
            code, out = na.api("GET", p.rsplit("/", 1)[-1])
            if code == 200 and "status" in out and ADV:
                out["status"].update(brain=ADV.brain.mode, brain_note=ADV.brain.note, running=True)
            return self._json(out, code)
        return self._send(404, "text/plain", b"not found")

    def do_POST(self):
        p = urlparse(self.path).path
        body = self._body()
        if p == "/api/pair":
            ip = self.client_address[0]
            f = [t for t in _fails.get(ip, []) if time.time() - t < 600]
            if len(f) >= 5:
                return self._json({"ok": False, "error": "Too many tries. Wait ten minutes."}, 429)
            cfg = na.load_config()
            pin = cfg["phone"].get("pin") or ""
            if cfg["phone"].get("on") and pin and hmac.compare_digest(str(body.get("pin", "")).strip(), pin):
                tok = secrets.token_urlsafe(32)
                sec = na.load_secrets()
                sec["pair_tokens"] = (sec.get("pair_tokens") or [])[-9:] + [tok]
                na.save_secrets(sec)
                return self._json({"ok": True}, headers={
                    "Set-Cookie": f"nc_adv={tok}; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict"})
            _fails[ip] = f + [time.time()]
            return self._json({"ok": False, "error": "That PIN is not right."}, 403)
        if not self._paired():
            return self._json({"ok": False, "error": "pair this phone first"}, 401)
        if p in ("/api/chat", "/api/advisor/chat"):
            text = str(body.get("text") or "").strip()
            if not text:
                return self._json({"ok": False, "error": "empty"}, 400)
            CHAT.put((text, "phone" if not self._local() else "app"))
            return self._json({"ok": True})
        if p == "/api/phone":
            if not self._local():
                return self._json({"ok": False, "error": "Change phone access on the computer itself."}, 403)
            cfg = na.load_config()
            if "on" in body:
                cfg["phone"]["on"] = bool(body["on"])
                if cfg["phone"]["on"] and not cfg["phone"].get("pin"):
                    cfg["phone"]["pin"] = f"{secrets.randbelow(10**6):06d}"
            if body.get("new_pin"):
                cfg["phone"]["pin"] = f"{secrets.randbelow(10**6):06d}"
                sec = na.load_secrets()
                sec["pair_tokens"] = []              # a new PIN signs out every paired phone
                na.save_secrets(sec)
            na.save_config(cfg)
            return self._json({"ok": True, "on": cfg["phone"]["on"], "pin": cfg["phone"]["pin"]})
        if p == "/api/firewall":
            if not self._local():
                return self._json({"ok": False, "error": "Only on the computer itself."}, 403)
            return self._json(na.allow_phones_firewall(na.load_config().get("app_port", 8897)))
        if p.startswith("/api/advisor/"):
            name = p.rsplit("/", 1)[-1]
            if name == "install":
                return self._json({"ok": False, "error": "Already installed."}, 400)
            if name == "run" and ADV:
                if body.get("routine") not in na.ROUTINES:
                    return self._json({"ok": False, "error": "unknown routine"}, 400)
                CHAT.put(("__run__:" + body["routine"], "app"))
                return self._json({"ok": True})
            code, out = na.api("POST", name, body)
            return self._json(out, code)
        return self._json({"ok": False, "error": "not found"}, 404)

    do_HEAD = do_GET


# ------------------------------------------------------------------ chat worker
import queue  # noqa: E402

CHAT: "queue.Queue[tuple[str, str]]" = queue.Queue()


def chat_worker():
    while True:
        text, source = CHAT.get()
        try:
            if text.startswith("__run__:"):
                ADV.run_routine(text.split(":", 1)[1], manual=True)
            else:
                ADV.handle_message(text, source)
        except Exception as e:
            ADV._log("chat", str(e))
            ADV.deliver("reply", "", "Something went wrong answering that: " + str(e)[:200], push=False)


def serve(adv, host="127.0.0.1", port=8897):
    global ADV
    ADV = adv
    srv = ThreadingHTTPServer((host, port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def page(body: str, cloud: bool = False, name: str = "") -> bytes:
    import northchart_ui
    head = northchart_ui.head().replace('content="#ffffff"', 'content="#ffffff"')
    light = ("<script>document.documentElement.setAttribute('data-theme','light')</script>"
             "<style>:root,html[data-theme]{--bg:#ffffff;--p1:#ffffff;--p2:#f3f4f6;--p3:#e8eaee;"
             "--bd:#ececef;--bd2:#dcdfe4;--tx:#0f172a;--dim:#6b7280;--dim2:#a0a6b1;"
             "--g:#0d9b6e;--r:#d04438;--a:#b7791f;--b:#2563eb;--gt:rgba(13,155,110,.10);"
             "--rt:rgba(208,68,56,.10);--at:rgba(234,179,8,.12);--bt:rgba(37,99,235,.10)}"
             ".ap{border-color:transparent!important}.al{border-color:rgba(234,179,8,.35)!important}"
             ".pr{border-color:rgba(201,162,39,.45)!important;box-shadow:0 1px 2px rgba(16,24,40,.04),0 6px 20px rgba(16,24,40,.05)}"
             ".sh{background:rgba(15,23,42,.25)!important}</style>")
    cfg = {"cloud": cloud, "name": name, "sw": "/advisor/app/sw.js" if cloud else "/sw.js",
           "scope": "/advisor/app/" if cloud else "/"}
    boot = "<script>window.NC_ADV=" + json.dumps(cfg).replace("<", "\\u003c") + "</script>"
    if cloud:
        head = head.replace('href="/manifest.webmanifest"', 'href="/advisor/app/manifest.webmanifest"')
    return body.replace("<!--NC:HEAD-->", head + light + boot).encode("utf-8")


PAIR_PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Pair · Northcharts Advisor</title><!--NC:HEAD--><style>
body{display:grid;place-items:center;min-height:100vh;margin:0;background:var(--bg)}
.pc{width:min(360px,92vw);text-align:center}.pc svg{width:56px;height:56px;margin-bottom:12px}
.pc h1{font:700 22px var(--nc-font);margin:0 0 6px}.pc p{color:var(--dim);font-size:14px;line-height:1.5;margin:0 0 18px}
.pc input{width:100%;box-sizing:border-box;text-align:center;font:700 28px var(--nc-mono);letter-spacing:.3em;padding:12px;border-radius:12px;border:1px solid var(--bd2);background:var(--p2);color:var(--tx)}
.pc button{margin-top:12px;width:100%}.pc .e{color:var(--r);font-size:13px;min-height:18px;margin-top:8px}
</style></head><body><div class="pc">
<svg viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#0b0d10"/><g fill="none" stroke="#e4c04a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 52.5 L12.5 26.5 L42.5 48.5 L42.5 13.5"/><path d="M33.5 20.5 L42.5 11.5 L51.5 20.5"/></g></svg>
<h1>Pair this phone</h1><p>Enter the six-digit PIN shown in the Advisor on your computer, under Settings, Phone.</p>
<input id="pin" inputmode="numeric" maxlength="6" autocomplete="one-time-code" placeholder="••••••">
<button class="nc-btn pri" id="go">Pair</button><div class="e" id="e"></div></div>
<script>document.getElementById('go').onclick=function(){fetch('/api/pair',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:document.getElementById('pin').value})})
.then(function(r){return r.json()}).then(function(j){if(j.ok)location.href='/';else document.getElementById('e').textContent=j.error||'Try again'})}</script></body></html>"""


APP_PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content">
<title>Northcharts Advisor</title><!--NC:HEAD-->
<style>
html,body{height:100%}body{margin:0;background:var(--bg);overflow:hidden}
.ap{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:auto minmax(0,1fr) auto;height:100dvh;max-width:860px;margin:0 auto;border-left:1px solid var(--bd);border-right:1px solid var(--bd);background:var(--bg)}
@media(max-width:860px){.ap{border:0}}
.ap>*{min-width:0}
.hd{display:flex;align-items:center;gap:12px;padding:14px 18px 12px;border-bottom:1px solid var(--bd);padding-top:max(14px,env(safe-area-inset-top))}
.hd .mk{width:40px;height:40px;border-radius:12px;background:#0b0d10;display:grid;place-items:center;box-shadow:inset 0 0 0 1px rgba(255,255,255,.08);flex:none}
.hd .mk svg{width:25px;height:25px}
.hd .nm{flex:1;min-width:0}.hd .nm b{display:block;font:700 17px var(--nc-font);letter-spacing:-.02em}
.hd .nm span{font-size:12px;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block;margin-top:1px}
.hd .nm span.dot,.dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--g);margin-right:6px;vertical-align:1px}
.ib{width:38px;height:38px;border-radius:50%;border:0;background:transparent;color:var(--dim);display:grid;place-items:center;cursor:pointer;flex:none}
.ib:hover{background:var(--p2);color:var(--tx)}
.ib svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.cx{display:flex;gap:6px;padding:0 18px 12px;overflow-x:auto;scrollbar-width:none;border-bottom:1px solid var(--bd)}.cx::-webkit-scrollbar{display:none}
.cx:empty{display:none}
.cx span{flex:none;display:inline-flex;align-items:center;gap:6px;font:600 11.5px var(--nc-font);color:var(--dim);padding:4px 10px;border-radius:99px;background:var(--p2);white-space:nowrap}
.cx i{width:6px;height:6px;border-radius:50%;background:var(--dim2)}.cx .a i{background:var(--a)}.cx .r i{background:var(--r)}.cx .g i{background:var(--g)}
.th{overflow-y:auto;padding:4px 20px 24px;display:flex;flex-direction:column}
.th>*{width:100%;max-width:680px;margin-left:auto;margin-right:auto;box-sizing:border-box}
.day{font:700 11px var(--nc-font);color:var(--dim2);letter-spacing:.07em;text-transform:uppercase;margin-top:20px;margin-bottom:2px}
.qa{padding:16px 0 18px;border-top:1px solid var(--bd)}.day+.qa,.qa:first-child{border-top:0}
.qa h3{font:700 19px/1.3 var(--nc-font);letter-spacing:-.015em;margin:0 0 10px;white-space:pre-wrap;word-wrap:break-word}
.tx{word-wrap:break-word}.tx p{margin:0 0 10px;font-size:15.5px;line-height:1.65}.tx p:last-child{margin-bottom:0}
.tx.clip{max-height:11em;overflow:hidden;-webkit-mask-image:linear-gradient(#000 60%,transparent);mask-image:linear-gradient(#000 60%,transparent)}
.lb{font:700 11px var(--nc-font);text-transform:uppercase;letter-spacing:.07em;color:var(--dim);margin-bottom:8px}
.by{font-size:11.5px;color:var(--dim2);margin-top:10px}
.more{background:none;border:0;color:var(--b);font:600 13px var(--nc-font);padding:8px 0 0;cursor:pointer}
.stage{display:flex;align-items:center;gap:9px;color:var(--dim);font:600 13.5px var(--nc-font);padding:2px 0}
.spin{width:13px;height:13px;border:2px solid var(--bd2);border-top-color:var(--b);border-radius:50%;animation:sp .7s linear infinite;flex:none}
@keyframes sp{to{transform:rotate(360deg)}}
.caret{display:inline-block;width:8px;height:17px;background:var(--b);vertical-align:-3px;margin-left:2px;border-radius:1px;animation:cb 1s steps(2) infinite}
@keyframes cb{50%{opacity:0}}
.al{display:flex;gap:10px;align-items:flex-start;margin-top:10px;margin-bottom:10px;padding:12px 14px;border-radius:14px;background:var(--at);border:1px solid rgba(245,185,66,.25)}
.al i{width:8px;height:8px;border-radius:50%;background:var(--a);margin-top:6px;flex:none}
.al b{display:block;font-size:14px}.al span{display:block;color:var(--dim);font-size:13px;line-height:1.45;margin-top:1px}
.card{background:var(--p1);border:1px solid var(--bd);border-radius:18px;padding:14px 16px;margin-top:12px;margin-bottom:12px}
.pr{border-color:rgba(228,192,74,.4)}
.pr .top{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.pr .side{font:800 12px var(--nc-font);padding:4px 10px;border-radius:99px;letter-spacing:.02em}
.pr .side.s{background:var(--rt);color:var(--r)}.pr .side.l{background:var(--gt);color:var(--g)}
.pr .sym{font:700 17px var(--nc-font);letter-spacing:-.01em;flex:1}
.pr .gr{font:700 12px var(--nc-font);color:var(--dim)}
.lv{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:10px}
.lv div{background:var(--p2);border-radius:12px;padding:8px 11px}.lv span{display:block;font-size:10.5px;color:var(--dim);text-transform:uppercase;letter-spacing:.06em}.lv b{font:700 15px var(--nc-mono)}
.sum{font-size:13.5px;color:var(--tx);margin-bottom:4px}.sum span{color:var(--dim)}
.note{font-size:13px;color:var(--a);margin-top:4px}
details.dt{margin-top:6px}details.dt summary{cursor:pointer;color:var(--b);font:600 12.5px var(--nc-font);list-style:none}details.dt summary::-webkit-details-marker{display:none}
.sz{width:100%;border-collapse:collapse;font-size:13px;margin-top:6px}.sz td{padding:6px 2px;border-top:1px solid var(--bd)}.sz td:not(:first-child){text-align:right;font-family:var(--nc-mono)}
.why{color:var(--dim);font-size:13px;line-height:1.5;margin-top:6px}
.acts{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px}.acts .nc-btn{padding:10px 14px;border-radius:12px}
.done{margin-top:10px;font:600 12.5px var(--nc-font);color:var(--dim)}.done.g{color:var(--g)}
.hero{margin-top:auto;margin-bottom:auto;padding:24px 0}
.hero h2{font:700 24px var(--nc-font);letter-spacing:-.02em;margin:0 0 6px}.hero p{color:var(--dim);font-size:14.5px;line-height:1.5;margin:0 0 18px}
.hq{display:flex;flex-direction:column;border:1px solid var(--bd);border-radius:16px;overflow:hidden}
.hq button{display:flex;align-items:center;justify-content:space-between;gap:10px;background:var(--p1);border:0;border-top:1px solid var(--bd);color:var(--tx);font:500 15px var(--nc-font);padding:14px 16px;text-align:left;cursor:pointer}
.hq button:first-child{border-top:0}.hq button:hover{background:var(--p2)}
.hq svg{width:16px;height:16px;fill:none;stroke:var(--dim);stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
.hd .nm span b.r{color:var(--r);font-weight:700;display:inline;font-size:12px}
.cp{padding:8px 14px 16px;padding-bottom:max(12px,env(safe-area-inset-bottom));background:var(--bg)}
.cpr{display:flex;align-items:flex-end;gap:6px;border:1px solid var(--bd2);background:var(--p1);border-radius:22px;padding:8px 8px 8px 6px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 8px 24px rgba(16,24,40,.06)}
.cpr:focus-within{border-color:var(--dim2)}.cp textarea:focus,.cp textarea:focus-visible{outline:none!important;box-shadow:none!important;border:0!important;background:transparent!important}
.cp textarea{flex:1;resize:none;max-height:260px;min-height:72px;border:0;background:transparent;color:var(--tx);padding:10px 8px;font:500 16px/1.5 var(--nc-font);outline:none}
.sb{width:44px;height:44px;border-radius:50%;border:0;background:var(--tx);color:var(--p1);display:grid;place-items:center;cursor:pointer;flex:none;transition:opacity .15s}
.sb:disabled{opacity:.3;cursor:default}
.sb svg,.mic svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.mic{width:44px;height:44px;border-radius:50%;border:0;background:transparent;color:var(--dim);display:grid;place-items:center;cursor:pointer;flex:none}
.mic:hover{color:var(--tx)}.mic.on{background:var(--r);color:#fff}
.sh{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;z-index:40}.sh.on{display:block}
.pn{position:fixed;top:0;right:0;bottom:0;width:min(520px,100vw);background:var(--bg);border-left:1px solid var(--bd);transform:translateX(100%);transition:transform .22s;z-index:41;display:flex;flex-direction:column}
.pn.on{transform:none}
.pnh{display:flex;align-items:center;gap:10px;padding:14px 16px;padding-top:max(14px,env(safe-area-inset-top));border-bottom:1px solid var(--bd)}.pnh b{flex:1;font:700 16px var(--nc-font)}
.seg{display:flex;gap:2px;padding:3px;margin:12px 16px 0;border-radius:10px;background:var(--p2);border:1px solid var(--bd);overflow-x:auto}
.seg button{flex:1;border:0;background:none;color:var(--dim);font:600 12.5px var(--nc-font);padding:7px 8px;border-radius:7px;cursor:pointer;white-space:nowrap}
.seg button.on{background:var(--p1);color:var(--tx)}
.pb{overflow-y:auto;padding:12px 16px 40px;flex:1}
.row{display:flex;align-items:center;gap:10px;padding:12px 0;border-top:1px solid var(--bd);flex-wrap:wrap}.row:first-child{border-top:0}
.row .t{flex:1;min-width:160px}.row .t b{display:block;font-weight:600;font-size:14px}.row .t span{color:var(--dim);font-size:12px}
.sw{position:relative;width:40px;height:24px;flex:none}.sw input{opacity:0;width:0;height:0}
.sw i{position:absolute;inset:0;border-radius:99px;background:var(--p3);border:1px solid var(--bd2);cursor:pointer}
.sw i::after{content:"";position:absolute;left:3px;top:3px;width:16px;height:16px;border-radius:50%;background:var(--dim);transition:.15s}
.sw input:checked+i{background:var(--g);border-color:var(--g)}.sw input:checked+i::after{left:19px;background:#fff}
.in{background:var(--p2);border:1px solid var(--bd);color:var(--tx);border-radius:9px;padding:8px 10px;font:500 13px var(--nc-font);min-width:0}
.days{display:flex;gap:3px}.days button{width:28px;height:26px;border-radius:7px;border:1px solid var(--bd);background:var(--p2);color:var(--dim);font:600 10.5px var(--nc-font);cursor:pointer}
.days button.on{background:var(--p3);color:var(--tx);border-color:var(--bd2)}
.sub{color:var(--dim);font-size:13px;line-height:1.5;margin:0 0 10px}
.h2{font:700 15px var(--nc-font);margin:16px 0 4px}
ol.st{margin:4px 0 10px;padding-left:18px;color:var(--dim);font-size:13px;line-height:1.6}
.pin{font:700 30px var(--nc-mono);letter-spacing:.25em}
.toast{position:fixed;left:50%;bottom:110px;transform:translateX(-50%);background:var(--tx);color:var(--p1);padding:9px 15px;border-radius:10px;font:600 13px var(--nc-font);opacity:0;transition:.2s;pointer-events:none;z-index:60}.toast.on{opacity:1}
</style></head><body>
<div class="ap">
  <header class="hd"><div class="mk"><svg viewBox="0 0 64 64"><g fill="none" stroke="#e4c04a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 52.5 L12.5 26.5 L42.5 48.5 L42.5 13.5"/><path d="M33.5 20.5 L42.5 11.5 L51.5 20.5"/></g></svg></div>
    <div class="nm"><b>Advisor</b><span id="sub"><span class="dot"></span>Online</span></div>
    <button class="ib" id="gear" title="Settings" aria-label="Settings"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/></svg></button>
  </header>
  <main class="th" id="th" aria-live="polite"></main>
  <div class="cp">
    <div class="cpr"><button class="mic" id="mic" title="Speak" aria-label="Speak"><svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button>
      <textarea id="q" rows="3" placeholder="Ask your Advisor"></textarea>
      <button class="sb" id="send" aria-label="Send" disabled><svg viewBox="0 0 24 24"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></div></div>
</div>
<div class="sh" id="sh"></div>
<aside class="pn" id="pn" aria-label="Settings"><div class="pnh"><b>Settings</b><button class="ib" id="close" aria-label="Close"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>
  <div class="seg" id="seg"><button data-t="routines" class="on">Routines</button><button data-t="watches">Watches</button><button data-t="memory">Memory</button><button data-t="channels">Channels</button><button data-t="phone">Phone</button></div>
  <div class="pb" id="pb"></div></aside>
<div class="toast" id="toast"></div>
<script>
(function(){
var NC=window.NC_ADV||{cloud:false,name:'',sw:'/sw.js',scope:'/'},CLOUD=!!NC.cloud;
var $=function(i){return document.getElementById(i)};var S={items:[],known:{},rev:{},carry:{},raf:0,prev:0,sent:0,live:null,loaded:false,cfg:null,meta:null,sec:{},speak:false,tab:'routines',busy:false};
try{S.speak=localStorage.getItem('adv-speak')==='1'}catch(e){}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function toast(t){var e=$('toast');e.textContent=t;e.classList.add('on');clearTimeout(e._t);e._t=setTimeout(function(){e.classList.remove('on')},2400)}
function J(u,b){return fetch(u,b!==undefined?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}).then(function(r){return r.json()})}
function fx(v,dp){return v==null?'-':Number(v).toLocaleString('en-GB',{minimumFractionDigits:dp,maximumFractionDigits:dp})}
function tm(ts){return new Date(ts*1000).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})}
function dayOf(ts){var d=new Date(ts*1000),t=new Date();if(d.toDateString()===t.toDateString())return'Today';var y=new Date(t-864e5);if(d.toDateString()===y.toDateString())return'Yesterday';return d.toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'short'})}
var SIDE={LONG:'Long',SHORT:'Short'};
function prop(it){var p=it.data||{},dp=p.dp||2,st=it.status,sz=p.sizes||[];
  var same=sz.length&&sz.every(function(x){return x.lots===sz[0].lots});
  var sum=same?fx(sz[0].lots,2)+' lots on each of '+sz.length+' accounts':sz.length+' accounts';
  var rows='<table class="sz">'+sz.map(function(s){return '<tr><td>'+esc(s.name)+'</td><td>'+fx(s.lots,2)+'</td><td>$'+fx(s.risk_usd,0)+'</td></tr>'}).join('')+'</table>';
  var why=(p.reasons||[]).length?'<div class="why">'+esc(p.reasons.join('. '))+'.</div>':'';
  var foot=st==='new'?'<div class="acts"><button class="nc-btn pri" data-dec="approved" data-id="'+it.id+'">Approve</button><button class="nc-btn" data-dec="dismissed" data-id="'+it.id+'">Dismiss</button></div>':
    '<div class="done '+(st==='approved'?'g':'')+'">'+({approved:'Approved. Watching the entry for you.',dismissed:'Dismissed',expired:'Expired'}[st]||st)+'</div>';
  return '<div class="card pr"><div class="top"><span class="side '+(p.direction==='LONG'?'l':'s')+'">'+(SIDE[p.direction]||'')+'</span><span class="sym">'+esc(p.sym)+'</span><span class="gr">Grade '+esc(p.grade)+'</span></div>'+
    '<div class="lv"><div><span>Entry</span><b>'+fx(p.entry,dp)+'</b></div><div><span>Stop</span><b style="color:var(--r)">'+fx(p.sl,dp)+'</b></div><div><span>Target</span><b style="color:var(--g)">'+fx(p.tp2,dp)+'</b></div></div>'+
    '<div class="sum">'+sum+' <span>· $'+fx(p.total_risk_usd,0)+' total risk</span></div>'+(p.notes||[]).map(function(n){return '<div class="note">'+esc(n)+'</div>'}).join('')+
    '<details class="dt"><summary>Details</summary>'+rows+why+'</details>'+foot+'</div>'}
function paras(t){t=String(t||'').trim();return t?esc(t).split(/\n{2,}/).map(function(p){return '<p>'+p.replace(/\n/g,'<br>')+'</p>'}).join(''):''}
var CARET='<span class="caret"></span>';
function withCaret(h){return h?h.replace(/<\/p>$/,CARET+'</p>'):'<p>'+CARET+'</p>'}
function shown(id,full){var n=S.rev[id];return n!=null&&n<full.length?withCaret(paras(full.slice(0,n))):paras(full)}
function alertLine(it){var b=(it.body||'').split('\n')[0];return '<div class="al"><i></i><div><b>'+esc(it.title)+'</b>'+(b?'<span>'+esc(b)+'</span>':'')+'</div></div>'}
function liveBlock(label){var L=S.live||{},t=L.text||'';
  if(t||S.rev.live!=null)return '<div class="tx" data-rev="live">'+shown('live',t)+'</div>';
  return '<div class="stage"><span class="spin"></span>'+label+'</div>'}
function by(it){return it.data&&it.data.by==='claude'?'<div class="by">Claude · '+tm(it.ts)+'</div>':''}
function render(stick){var th=$('th'),atEnd=th.scrollHeight-th.scrollTop-th.clientHeight<80,h='',lastDay='',it=S.items;
  if(!it.length&&!S.busy){h='<div class="hero"><h2>'+greet()+(NC.name?', '+esc(NC.name.split(' ')[0]):'')+'</h2><p>I watch the markets for you all day and size ideas for your accounts. Ask me anything.</p><div class="hq">'+
    QK.map(function(q){return '<button data-q="'+esc(q)+'">'+esc(q)+'<svg viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg></button>'}).join('')+'</div></div>'}
  for(var i=0;i<it.length;i++){var x=it[i],d=dayOf(x.ts);if(d!==lastDay){h+='<div class="day">'+d+'</div>';lastDay=d}
    if(x.kind==='you'){var nx=it[i+1];h+='<section class="qa"><h3>'+esc(x.body)+'</h3>';
      if(nx&&nx.kind==='reply'){h+='<div class="tx" data-rev="'+nx.id+'">'+shown(nx.id,nx.body||'')+'</div>'+by(nx);i++}
      else if(nx&&['you','alert','proposal'].indexOf(nx.kind)<0&&nx.ts-x.ts<600){h+='<div class="lb">'+esc(nx.title)+' · '+tm(nx.ts)+'</div><div class="tx" data-rev="'+nx.id+'">'+shown(nx.id,nx.body||'')+'</div>'+by(nx);i++}
      else if(i===it.length-1&&S.busy)h+=liveBlock('Reading the desk');
      h+='</section>'}
    else if(x.kind==='reply')h+='<section class="qa"><div class="tx" data-rev="'+x.id+'">'+shown(x.id,x.body||'')+'</div>'+by(x)+'</section>';
    else if(x.kind==='proposal')h+=prop(x);
    else if(x.kind==='alert')h+=alertLine(x);
    else{var long=S.rev[x.id]==null&&((x.body||'').split('\n').length>8||(x.body||'').length>520);
      h+='<section class="qa"><div class="lb">'+esc(x.title)+' · '+tm(x.ts)+'</div><div class="tx'+(long?' clip':'')+'" data-rev="'+x.id+'">'+shown(x.id,x.body||'')+'</div>'+(long?'<button class="more">Show all</button>':'')+by(x)+'</section>'}}
  if(S.busy&&it.length&&it[it.length-1].kind!=='you')h+='<section class="qa">'+liveBlock('Writing it now')+'</section>';
  th.innerHTML=h;
  th.querySelectorAll('[data-q]').forEach(function(b){b.onclick=function(){send(b.dataset.q)}});
  th.querySelectorAll('[data-dec]').forEach(function(b){b.onclick=function(){J('/api/advisor/decide',{id:b.dataset.id,status:b.dataset.dec}).then(function(){toast(b.dataset.dec==='approved'?'Approved. I will tell you when price reaches the entry.':'Dismissed');poll(true)})}});
  th.querySelectorAll('.more').forEach(function(b){b.onclick=function(){var x=b.previousElementSibling;x.classList.toggle('clip');b.textContent=x.classList.contains('clip')?'Show all':'Show less'}});
  if(stick||atEnd){th.scrollTop=th.scrollHeight;requestAnimationFrame(function(){th.scrollTop=th.scrollHeight})}}
// stream text in word by word: replies that arrive while the app is open, and the live answer while it is written
function kick(){if(!S.raf){S.prev=performance.now();S.raf=requestAnimationFrame(tick)}}
function tick(now){var dt=Math.min(64,now-S.prev),any=false,th=$('th'),atEnd=th.scrollHeight-th.scrollTop-th.clientHeight<120;S.prev=now;
  Object.keys(S.rev).forEach(function(id){var full=id==='live'?((S.live||{}).text||''):((S.items.filter(function(x){return x.id===id})[0]||{}).body||''),n=S.rev[id];
    if(id==='live'&&!S.busy){delete S.rev.live;return}
    if(n>=full.length){if(id!=='live'){delete S.rev[id];var e0=th.querySelector('[data-rev="'+id+'"]');if(e0)e0.innerHTML=paras(full)}return}
    any=true;var back=full.length-n,m=Math.min(full.length,n+Math.max(1,Math.floor((170+Math.max(0,back-600)*.4)*dt/1000+((S.carry[id]||0)))));
    var sp=full.indexOf(' ',m);if(sp>-1&&sp-m<6)m=sp+1;S.carry[id]=0;S.rev[id]=Math.min(m,full.length);
    var el=th.querySelector('[data-rev="'+id+'"]');if(el)el.innerHTML=withCaret(paras(full.slice(0,S.rev[id])))});
  if(atEnd)th.scrollTop=th.scrollHeight;
  S.raf=any?requestAnimationFrame(tick):0}
function greet(){var h=new Date().getHours();return h<12?'Good morning':h<17?'Good afternoon':'Good evening'}
function ctx(c){var o=[];if(c.stopped)o.push('<b class="r">Stop for today</b>');if(!c.desk)o.push('<b class="r">Desk offline</b>');
  if(c.regime)o.push(esc('Gold '+(c.favoured==='SHORT'?'short bias':c.favoured==='LONG'?'long bias':'no bias')+(c.half?', half size':'')));
  if(!c.stopped&&c.risk_usd!=null)o.push('$'+Math.round(c.risk_usd)+' a trade');
  if(c.queue)o.push(c.queue+' to review');
  if(c.next)o.push('Next: '+esc(c.next.name)+' '+esc(c.next.at));
  $('sub').innerHTML='<span class="dot"></span>'+(o.join(' · ')||'Online');
  S.busy=!!c.thinking||(Date.now()-S.sent<3000);S.live=c.live||null;
  if(S.busy&&S.live&&S.live.text){if(S.rev.live==null)S.rev.live=0;kick()}}
var QK=['Can I trade today?','Brief me','Best setup right now?'];
function speakNew(items){if(!S.speak||!window.speechSynthesis)return;items.filter(function(i){return i.kind==='reply'||i.kind==='alert'}).slice(-1).forEach(function(i){var u=new SpeechSynthesisUtterance((i.title?i.title+'. ':'')+i.body);u.lang='en-GB';speechSynthesis.speak(u)})}
function poll(stick){var wasBusy=S.busy;return J('/api/advisor/thread?since=0').then(function(d){var first=!S.loaded;S.loaded=true;
    var fresh=d.items.filter(function(i){return !S.known[i.id]});d.items.forEach(function(i){S.known[i.id]=1});
    var from=S.rev.live||0;ctx(d.context);
    if(!first)fresh.forEach(function(i){if(i.kind==='reply'||(i.kind!=='you'&&i.kind!=='alert'&&i.kind!=='proposal')){S.rev[i.id]=i.kind==='reply'?Math.min(from,(i.body||'').length):0;delete S.rev.live;from=0}});
    var changed=first||fresh.length||wasBusy!==S.busy||d.items.length!==S.items.length;S.items=d.items;
    if(changed)render(stick||first||fresh.length>0);
    else if(S.busy&&S.live){var el=$('th').querySelector('[data-rev="live"]');if(!el)render(true)}
    if(Object.keys(S.rev).length)kick();if(!first)speakNew(fresh)})}
function loop(){poll(false).then(function(){setTimeout(loop,S.busy?450:4000)},function(){setTimeout(loop,6000)})}
function send(t){t=(t||$('q').value).trim();if(!t)return;$('q').value='';grow();$('send').disabled=true;S.sent=Date.now();
  S.items.push({kind:'you',body:t,ts:Date.now()/1000,id:'tmp'+Date.now()});S.busy=true;S.live=null;delete S.rev.live;render(true);
  J('/api/advisor/chat',{text:t}).then(function(r){if(!r.ok)toast(r.error||'Not sent');setTimeout(function(){poll(true)},500)})}
$('send').onclick=function(){send()};
var q=$('q');function grow(){q.style.height='auto';q.style.height=Math.min(260,Math.max(72,q.scrollHeight))+'px'}
q.addEventListener('input',function(){grow();$('send').disabled=!q.value.trim()});q.addEventListener('keydown',function(e){if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}});
var SR=window.SpeechRecognition||window.webkitSpeechRecognition,rec=null;
$('mic').onclick=function(){if(!SR)return toast('Voice input needs Chrome or Edge');if(rec){rec.stop();return}
  rec=new SR();rec.lang='en-GB';rec.interimResults=true;var base=q.value;
  rec.onresult=function(e){var t='';for(var i=0;i<e.results.length;i++)t+=e.results[i][0].transcript;q.value=(base?base+' ':'')+t;grow()};
  rec.onend=function(){$('mic').classList.remove('on');rec=null;if(q.value.trim())send()};rec.start();$('mic').classList.add('on')};

// ---------- settings
function open(v){$('pn').classList.toggle('on',v);$('sh').classList.toggle('on',v);if(v)loadSettings()}
$('gear').onclick=function(){open(true)};$('close').onclick=function(){open(false)};$('sh').onclick=function(){open(false)};
$('seg').querySelectorAll('button').forEach(function(b){b.onclick=function(){S.tab=b.dataset.t;$('seg').querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b)});tab()}});
function save(m){return J('/api/advisor/config',S.cfg).then(function(){if(m)toast(m)})}
function loadSettings(){return J('/api/advisor/state').then(function(d){S.cfg=d.config;S.meta=d.meta;S.sec=d.secrets||{};S.st=d.status;S.bot=!!d.telegram_bot;tab()})}
var DN=['Mo','Tu','We','Th','Fr','Sa','Su'];
function sw(id,on){return '<label class="sw"><input type="checkbox" id="'+id+'" '+(on?'checked':'')+'><i></i></label>'}
function tab(){var pb=$('pb'),c=S.cfg,t=S.tab;if(!c)return;
 if(t==='routines'){var m=S.meta.routines,last=(S.st||{}).last_runs||{};
  pb.innerHTML='<p class="sub">Scheduled work in Nairobi time. A routine missed while the computer was off runs if it is under three hours late.</p>'+Object.keys(m).map(function(k){var r=c.routines[k];
   return '<div class="row" data-r="'+k+'"><div class="t"><b>'+esc(m[k].name)+'</b><span>'+esc(m[k].about)+(last[k]?' · Last '+esc(last[k]):'')+'</span></div><div class="days">'+DN.map(function(d,i){return '<button class="'+(r.days.indexOf(i)>=0?'on':'')+'" data-d="'+i+'">'+d+'</button>'}).join('')+'</div><input class="in" type="time" value="'+esc(r.time)+'">'+sw('r-'+k,r.on)+'<button class="nc-btn" data-run>Run</button></div>'}).join('');
  pb.querySelectorAll('[data-r]').forEach(function(row){var k=row.dataset.r,r=c.routines[k];row.querySelector('input[type=time]').onchange=function(){r.time=this.value;save('Saved')};
   row.querySelector('input[type=checkbox]').onchange=function(){r.on=this.checked;save('Saved')};
   row.querySelectorAll('[data-d]').forEach(function(b){b.onclick=function(){var d=+b.dataset.d,i=r.days.indexOf(d);if(i>=0)r.days.splice(i,1);else r.days.push(d);r.days.sort();b.classList.toggle('on');save('Saved')}});
   row.querySelector('[data-run]').onclick=function(){J('/api/advisor/run',{routine:k}).then(function(){toast('Running. It will appear here shortly.');open(false);S.sent=Date.now();S.busy=true;render(true)})}})}
 else if(t==='watches'){var WT=S.meta.watch_types;
  pb.innerHTML='<p class="sub">Checked every minute. You can also type "watch gold above 3700" in the chat.</p>'+c.watches.map(function(w,i){var l=WT[w.type]+(w.sym?' · '+w.sym:'')+(w.level!=null?' '+w.level:'')+(w.grade?' · '+w.grade+' or better':'')+(w.count?' · '+w.count+'+':'');
   return '<div class="row"><div class="t"><b>'+esc(l)+'</b></div>'+sw('w'+i,w.on)+'<button class="nc-btn" data-del="'+i+'">Remove</button></div>'}).join('');
  c.watches.forEach(function(w,i){$('w'+i).onchange=function(){w.on=this.checked;save('Saved')}});
  pb.querySelectorAll('[data-del]').forEach(function(b){b.onclick=function(){c.watches.splice(+b.dataset.del,1);save('Removed');tab()}})}
 else if(t==='memory'){pb.innerHTML='<div class="h2">Your rules</div><p class="sub">One per line. Read before every brief, answer and proposal.</p><textarea class="in" id="rules" style="width:100%;min-height:180px;box-sizing:border-box"></textarea>'+
  '<div class="h2">Notes</div><p class="sub">Things that change week to week. You can also say "remember that FTMO is in phase 2".</p><textarea class="in" id="notes" style="width:100%;min-height:110px;box-sizing:border-box"></textarea>'+
  '<div class="row"><div class="t"><b>Make proposals</b><span>Sized ideas at the morning, London and New York checks</span></div>'+sw('pOn',c.proposals.on)+'</div>'+
  '<div class="row"><div class="t"><b>Lowest grade</b></div><select class="in" id="pGrade"><option>A+</option><option>A</option><option>B</option></select></div><button class="nc-btn pri" id="saveMem" style="margin-top:12px">Save</button>';
  $('rules').value=(c.memory.rules||[]).join('\n');$('notes').value=c.memory.notes||'';$('pGrade').value=c.proposals.min_grade||'B';
  $('saveMem').onclick=function(){c.memory.rules=$('rules').value.split('\n').map(function(s){return s.trim()}).filter(Boolean);c.memory.notes=$('notes').value.trim();c.proposals.on=$('pOn').checked;c.proposals.min_grade=$('pGrade').value;save('Memory saved')}}
 else if(t==='channels'&&CLOUD){var ch=c.channels,st=S.st||{},tg=ch.telegram||{};
  pb.innerHTML='<div class="h2">Brain</div><p class="sub">'+(st.brain==='api'?'Claude, run by Northcharts.':'The desk\'s rules engine and specialist team.')+'</p>'+
   '<div class="h2">Voice</div><div class="row"><div class="t"><b>Read replies aloud</b><span>On this device</span></div>'+sw('spk',S.speak)+'</div>'+
   '<div class="h2">Telegram</div><p class="sub">Text your Advisor from anywhere, get briefs and alerts, and approve proposals with a tap.</p>'+
   (S.bot?'<div class="row"><div class="t"><b>'+(tg.chat_id?'Linked'+(tg.name?' to '+esc(tg.name):''):'Not linked')+'</b><span>'+(tg.chat_id?'Messages come from the Northcharts bot':'One tap opens Telegram and links your chat')+'</span></div><button class="nc-btn'+(tg.chat_id?'':' pri')+'" id="tgLink">'+(tg.chat_id?'Link again':'Connect Telegram')+'</button></div>'+(tg.chat_id?'<div class="row"><div class="t"><b>Send briefs and alerts</b></div>'+sw('cTg',tg.on)+'</div>':''):'<p class="sub">Coming soon.</p>')+
   '<button class="nc-btn" id="test" style="margin-top:8px">Send a test</button>';
  $('spk').onchange=function(){S.speak=this.checked;try{localStorage.setItem('adv-speak',S.speak?'1':'0')}catch(e){}};
  if($('tgLink'))$('tgLink').onclick=function(){J('/api/advisor/telegram_link',{}).then(function(r){if(r.url){window.open(r.url,'_blank');toast('Press Start in Telegram to finish');setTimeout(loadSettings,15000)}else toast(r.error||'Telegram is not set up yet')})};
  if($('cTg'))$('cTg').onchange=function(){tg.on=this.checked;save('Saved')};
  $('test').onclick=function(){J('/api/advisor/test',{}).then(function(){toast('Test sent. It appears here and on Telegram within a minute.')})}}
 else if(t==='phone'&&CLOUD){var u=location.origin+'/advisor/app';
  pb.innerHTML='<p class="sub">Put the Advisor on your phone\'s home screen. It is the same Advisor, with the same chat and settings.</p>'+
   '<div class="h2">Open this on your phone</div><div class="row"><div class="t"><b style="font-family:var(--nc-mono)">'+esc(u)+'</b></div><button class="nc-btn" id="cp">Copy</button></div>'+
   '<ol class="st"><li>Sign in with the same account.</li><li>iPhone: Share, then Add to Home Screen. Android: the menu, then Install app.</li></ol>'+
   (S.cfg.channels.telegram.chat_id?'<button class="nc-btn" id="sendTg">Send the link to my Telegram</button>':'');
  $('cp').onclick=function(){(navigator.clipboard?navigator.clipboard.writeText(u):Promise.reject()).then(function(){toast('Copied')},function(){toast(u)})};
  if($('sendTg'))$('sendTg').onclick=function(){J('/api/advisor/send_link',{}).then(function(r){toast(r.ok?'Sent to your Telegram':(r.error||'Not sent'))})}}
 else if(t==='channels'){var ch=c.channels,st=S.st||{};
  pb.innerHTML='<div class="h2">Brain</div><p class="sub">'+(st.brain==='claude'?'Claude Code on this computer, through your Claude subscription.':esc(st.brain_note||'The desk rules engine answers until Claude Code is signed in.'))+'</p>'+
   (st.brain==='claude'?'':'<ol class="st"><li>Open PowerShell on the computer.</li><li>Type <span class="nc-kbd">claude</span>, press Enter, then type <span class="nc-kbd">/login</span>.</li><li>Sign in, then press Check again.</li></ol>')+'<button class="nc-btn" id="bc">Check again</button>'+
   '<div class="h2">Voice</div><div class="row"><div class="t"><b>Read replies aloud</b><span>On this device</span></div>'+sw('spk',S.speak)+'</div>'+
   '<div class="h2">Windows notifications</div><div class="row"><div class="t"><b>Pop-ups on this computer</b><span>Even with this window closed</span></div>'+sw('cWin',ch.windows)+'</div>'+
   '<div class="h2">Telegram</div><p class="sub">Text the Advisor from your phone like a person: ask questions, send /brief, approve proposals with a tap.</p><ol class="st"><li>In Telegram, message @BotFather, send /newbot and copy the token.</li><li>Paste it below and save.</li><li>Send your new bot any message, then press Link my chat.</li></ol>'+
   '<div class="row"><input class="in" id="tgTok" type="password" placeholder="'+(S.sec.telegram?'Token saved':'Bot token')+'" style="flex:1"><button class="nc-btn" id="tgSave">Save</button></div>'+
   '<div class="row"><div class="t"><b>Chat</b><span>'+(ch.telegram.chat_id?'Linked'+(ch.telegram.name?' to '+esc(ch.telegram.name):''):'Not linked')+'</span></div><button class="nc-btn" id="tgFind">Link my chat</button>'+sw('cTg',ch.telegram.on)+'</div>'+
   '<div class="h2">Gmail drafts</div><p class="sub">Briefs saved as drafts. Nothing is ever sent. Needs a Google app password (myaccount.google.com/apppasswords).</p>'+
   '<div class="row"><input class="in" id="emA" placeholder="Gmail address" value="'+esc(ch.email.address||'')+'" style="flex:1"><input class="in" id="emP" type="password" placeholder="'+(S.sec.email?'Saved':'App password')+'" style="width:130px"><button class="nc-btn" id="emS">Save</button></div>'+
   '<div class="row"><div class="t"><b>Save briefs as drafts</b></div>'+sw('cEm',ch.email.on)+'</div><button class="nc-btn" id="test" style="margin-top:8px">Send a test to every channel</button>';
  $('bc').onclick=function(){J('/api/advisor/brain',{}).then(function(){toast('Checking…');setTimeout(loadSettings,8000)})};
  $('cWin').onchange=function(){ch.windows=this.checked;save('Saved')};
  $('spk').onchange=function(){S.speak=this.checked;try{localStorage.setItem('adv-speak',S.speak?'1':'0')}catch(e){}};
  $('tgSave').onclick=function(){var v=$('tgTok').value.trim();if(v)J('/api/advisor/secret',{telegram_token:v}).then(function(){toast('Token saved');loadSettings()})};
  $('tgFind').onclick=function(){J('/api/advisor/telegram_find',{}).then(function(r){toast(r.ok?'Linked':(r.error||'Not found'));loadSettings()})};
  $('cTg').onchange=function(){if(this.checked&&!ch.telegram.chat_id){this.checked=false;return toast('Link your chat first')}ch.telegram.on=this.checked;save('Saved')};
  $('emS').onclick=function(){ch.email.address=$('emA').value.trim();var pw=$('emP').value.replace(/\s/g,'');(pw?J('/api/advisor/secret',{email_app_password:pw}):Promise.resolve()).then(function(){return save('Saved')}).then(loadSettings)};
  $('cEm').onchange=function(){if(this.checked&&!(ch.email.address&&S.sec.email)){this.checked=false;return toast('Save the address and app password first')}ch.email.on=this.checked;save('Saved')};
  $('test').onclick=function(){J('/api/advisor/test',{}).then(function(){toast('Test sent')})}}
 else if(t==='phone'){J('/api/phone').then(function(p){
  if(!p.local){pb.innerHTML='<p class="sub">This phone is paired. To change phone access, use the Advisor on your computer.</p>';return}
  var urls=p.ips.map(function(x){return '<div class="row"><div class="t"><b>http://'+esc(x.ip)+':'+p.port+'</b><span>'+esc(x.kind)+'</span></div></div>'}).join('')||'<p class="sub">No Wi-Fi or Tailscale address found on this computer.</p>';
  pb.innerHTML='<p class="sub">Use the Advisor app on your phone. On the same Wi-Fi it works at home; with Tailscale on both devices it works anywhere. Telegram works everywhere without this.</p>'+
   '<div class="row"><div class="t"><b>Allow my phone</b><span>Phones must enter the PIN once</span></div>'+sw('ph',p.on)+'</div>'+
   (p.on?'<div class="h2">PIN</div><div class="pin">'+esc(p.pin)+'</div><button class="nc-btn" id="np" style="margin-top:8px">New PIN (signs out paired phones)</button>'+
   '<div class="h2">Open on your phone</div>'+urls+'<ol class="st"><li>Open one of these addresses in Chrome or Safari on your phone.</li><li>Enter the PIN.</li><li>Use Add to Home Screen to install it as an app.</li></ol>'+
   '<div class="h2">Windows firewall</div><p class="sub">Windows blocks phones until you allow the Advisor on private networks. This asks for your approval once.</p><button class="nc-btn" id="fw">Allow phones on my network</button>':'');
  $('ph').onchange=function(){J('/api/phone',{on:this.checked}).then(function(){toast('Saved. Phone access changes within a minute.');tab()})};
  if($('np'))$('np').onclick=function(){J('/api/phone',{new_pin:true}).then(function(){tab()})};
  if($('fw'))$('fw').onclick=function(){J('/api/firewall',{}).then(function(r){toast(r.ok?'Approve the Windows prompt to finish':(r.error||'Could not start'))})}})}
}
var hs=(location.hash||'').match(/^#settings-(\w+)/);
if(hs){S.tab=hs[1];$('seg').querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x.dataset.t===S.tab)});open(true);history.replaceState(null,'','/')}
loop();
if('serviceWorker' in navigator)navigator.serviceWorker.register(NC.sw,{scope:NC.scope}).catch(function(){});
})();
</script></body></html>"""
