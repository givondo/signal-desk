"""Shared Northcharts look for every page: one source of design, injected by the server.

The home page (dashboard.html) defines the design. This module carries the same
tokens (colours, fonts, radii, light and dark themes), the same app bar and the
theme switch, and maps the older variable names used by the tracker and router
onto them, so those pages restyle without rewriting every rule.

Pages opt in with two markers: ``<!--NC:HEAD-->`` inside <head> and
``<!--NC:NAV-->`` where the app bar goes. Standard library only, so it deploys
with the ``*.py`` copy step like the rest of the server.
"""

from __future__ import annotations

import html

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,600;'
         '9..40,700;9..40,800&family=JetBrains+Mono:wght@400;500;600;700&display=swap" rel="stylesheet">')

# Same values as dashboard.html :root and html[data-theme="dark"].
CSS = """
:root{--bg:#f4f5f7;--p1:#ffffff;--p2:#F9FAFB;--p3:#F3F4F6;--bd:#E5E7EB;--bd2:#D1D5DB;--tx:#111827;--dim:#6B7280;--dim2:#9CA3AF;
--g:#0d9b6e;--r:#d04438;--a:#b8860b;--gold:#c9a227;--b:#2563eb;
--gt:rgba(13,155,110,.12);--rt:rgba(208,68,56,.12);--at:rgba(184,134,11,.14);--bt:rgba(37,99,235,.12);
--shadow:0 1px 2px rgba(16,24,40,.06),0 4px 16px rgba(16,24,40,.06);--shadow-lg:0 8px 32px rgba(16,24,40,.12);
--radius:10px;--radius-sm:6px;--header-bg:rgba(255,255,255,.94);
--nc-font:'DM Sans',system-ui,-apple-system,sans-serif;--nc-mono:'JetBrains Mono',Consolas,monospace}
html[data-theme="dark"]{--bg:#090b0f;--p1:#10141a;--p2:#161b23;--p3:#1e2530;--bd:rgba(255,255,255,.07);--bd2:rgba(255,255,255,.12);
--tx:#eef1f5;--dim:#8d97a7;--dim2:#5f6878;--g:#2fd38f;--r:#ff6b6b;--a:#f5b942;--gold:#e4c04a;--b:#5aa2ff;
--gt:rgba(47,211,143,.13);--rt:rgba(255,107,107,.13);--at:rgba(245,185,66,.14);--bt:rgba(90,162,255,.14);
--shadow:0 1px 2px rgba(0,0,0,.25),0 4px 20px rgba(0,0,0,.35);--shadow-lg:0 12px 40px rgba(0,0,0,.5);--header-bg:rgba(9,11,15,.82)}
/* older page variables, mapped onto the shared tokens (tracker and router) */
:root,html[data-theme="dark"]{--font:var(--nc-font);--mono:var(--nc-mono);
--card:var(--p1);--soft:var(--p2);--soft2:var(--p3);--line:var(--bd);--line2:var(--bd2);--ink:var(--tx);--ink2:var(--tx);
--mute:var(--dim);--mute2:var(--dim2);--brand:var(--b);--brand2:var(--bt);--good:var(--g);--goodbg:var(--gt);
--warn:var(--a);--warnbg:var(--at);--bad:var(--r);--badbg:var(--rt);--info:var(--b);--infobg:var(--bt)}
html{background:var(--bg)}
body{margin:0}
body{background:var(--bg)!important;color:var(--tx)!important;font-family:var(--nc-font)!important;font-size:13.5px}
.mono,.num,td.n{font-family:var(--nc-mono);font-variant-numeric:tabular-nums}
::-webkit-scrollbar{width:7px;height:7px}::-webkit-scrollbar-thumb{background:var(--bd2);border-radius:99px}
:focus-visible{outline:2px solid var(--b);outline-offset:2px}

/* app bar, same as the home page */
.nc-head{position:sticky;top:0;z-index:40;background:var(--header-bg);backdrop-filter:saturate(1.6) blur(18px);-webkit-backdrop-filter:saturate(1.6) blur(18px);border-bottom:1px solid var(--bd)}
.nc-bar{display:flex;align-items:center;gap:20px;height:56px;padding:0 20px}
.nc-brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:15px;color:var(--tx);text-decoration:none;letter-spacing:-.01em}
.nc-mark{width:28px;height:28px;border-radius:8px;display:grid;place-items:center;font-weight:800;font-size:13px;color:#0b0d10;background:linear-gradient(140deg,#f3d774,#c9a227)}
.nc-nav{display:flex;gap:2px;padding:3px;border-radius:10px;background:var(--p2);border:1px solid var(--bd)}
.nc-nav a{color:var(--dim);font:600 13px var(--nc-font);padding:6px 14px;border-radius:7px;text-decoration:none}
.nc-nav a:hover{color:var(--tx)}
.nc-nav a.on{background:var(--p1);color:var(--tx);box-shadow:0 1px 2px rgba(0,0,0,.25)}
.nc-actions{margin-left:auto;display:flex;align-items:center;gap:10px}
.nc-icon{width:32px;height:32px;border-radius:8px;border:1px solid var(--bd);background:var(--p1);color:var(--dim);cursor:pointer;font-size:14px}
.nc-icon:hover{color:var(--tx);border-color:var(--bd2)}
.nc-pill{font:600 12.5px var(--nc-font);color:var(--tx);padding:7px 12px;border-radius:8px;border:1px solid var(--bd);background:var(--p1);cursor:pointer;white-space:nowrap;text-decoration:none;display:inline-flex;align-items:center;gap:6px}
.nc-pill:hover{border-color:var(--bd2);background:var(--p2)}
.nc-sec{display:flex;align-items:center;gap:6px;padding:8px 20px;border-top:1px solid var(--bd);overflow-x:auto;scrollbar-width:thin}
@media(max-width:700px){.nc-bar{padding:0 12px;gap:10px}.nc-nav a{padding:6px 9px}}

/* shared components so older page markup matches the home page */
.btn{font-family:var(--nc-font)!important;background:var(--p2)!important;color:var(--tx)!important;border:1px solid var(--bd2)!important;
border-radius:var(--radius-sm)!important;font-weight:600!important}
.btn:hover{border-color:var(--b)!important;color:var(--b)!important}
.btn.pri{background:var(--b)!important;border-color:var(--b)!important;color:#fff!important}
.btn.pri:hover{filter:brightness(1.06);color:#fff!important}
.card{background:var(--p1)!important;border:1px solid var(--bd)!important;border-radius:var(--radius)!important;box-shadow:var(--shadow)!important}
.card.flat{background:var(--p2)!important;box-shadow:none!important}
input,select,textarea{font-family:var(--nc-font);background:var(--p2);color:var(--tx);border:1px solid var(--bd2);border-radius:var(--radius-sm)}
input:focus,select:focus,textarea:focus{outline:none;border-color:var(--b);box-shadow:0 0 0 3px var(--bt)}
table{color:var(--tx)}th{color:var(--dim)}
h1{font-weight:800;letter-spacing:-.2px}
"""

THEME_BOOT = """<script>(function(){try{var t=localStorage.getItem('sd-theme-v2')==='light'?'light':'dark';
document.documentElement.setAttribute('data-theme',t);}catch(e){}})();</script>"""

THEME_SWITCH = """<script>(function(){
function cur(){return document.documentElement.getAttribute('data-theme')==='dark'?'dark':'light'}
function paint(){var b=document.getElementById('nc-theme');if(b){var d=cur()==='dark';b.textContent=d?'\\u2600':'\\u263E';
b.title=d?'Light mode':'Dark mode';b.setAttribute('aria-label',b.title)}
var m=document.querySelector('meta[name=theme-color]');if(m)m.content=cur()==='dark'?'#090b0f':'#f4f5f7'}
window.ncToggleTheme=function(){var t=cur()==='dark'?'light':'dark';document.documentElement.setAttribute('data-theme',t);
try{localStorage.setItem('sd-theme-v2',t)}catch(e){}paint();window.dispatchEvent(new CustomEvent('nc-theme',{detail:t}))};
window.addEventListener('storage',function(e){if(e.key==='sd-theme-v2'){document.documentElement.setAttribute('data-theme',
e.newValue==='light'?'light':'dark');paint()}});
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',paint);else paint();})();</script>"""

PAGES = {
    "journal": ("Journal", "Every trade you take, journalled automatically"),
    "playbook": ("Playbook", "Prop risk room, edge lab and the rules the best funds use"),
    "screener": ("Screener", "Rule-based ranking of US stocks, ETFs, gold and crypto"),
    "account": ("Account", "Settings"),
    "billing": ("Plan", "Plans, payments and receipts"),
}


def head() -> str:
    return (FONTS + '<meta name="theme-color" content="#ffffff">'
            '<link rel="manifest" href="/manifest.webmanifest">'
            '<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">'
            '<link rel="icon" type="image/png" href="/icons/icon-192.png">'
            + THEME_BOOT + "<style>" + CSS + "</style>")


def nav(page: str) -> str:
    links = [("/", "Desk", "home"), ("/screener", "Screener", "screener"), ("/playbook", "Playbook", "playbook"),
             ("/journal", "Journal", "journal"),
             ("/#agents", "Agents", "agents")]
    cur = ' class="on" aria-current="page"'
    pills = "".join(f'<a href="{href}"{cur if key == page else ""}>{html.escape(label)}</a>' for href, label, key in links)
    return (f'<header class="nc-head"><div class="nc-bar">'
            f'<a class="nc-brand" href="/" aria-label="Northcharts home"><span class="nc-mark" aria-hidden="true">N</span>Northcharts</a>'
            f'<nav class="nc-nav" aria-label="Main">{pills}</nav>'
            f'<div class="nc-actions"><button type="button" class="nc-icon" id="nc-theme" onclick="ncToggleTheme()">☾</button></div>'
            f'</div></header>' + THEME_SWITCH)


def inject(doc: bytes, page: str) -> bytes:
    text = doc.decode("utf-8")
    text = text.replace("<!--NC:HEAD-->", head(), 1).replace("<!--NC:NAV-->", nav(page), 1)
    return text.encode("utf-8")
