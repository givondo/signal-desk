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
.nc-mark{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;flex:none;background:#0b0d10;box-shadow:inset 0 0 0 1px rgba(255,255,255,.08)}
.nc-mark svg{width:24px;height:24px;display:block}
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
function paint(){var b=document.getElementById('nc-theme');if(b){var d=cur()==='dark';
b.title=d?'Light mode':'Dark mode';b.setAttribute('aria-label',b.title)}
var m=document.querySelector('meta[name=theme-color]');if(m)m.content=cur()==='dark'?'#090b0f':'#f4f5f7'}
window.ncToggleTheme=function(){var t=cur()==='dark'?'light':'dark';document.documentElement.setAttribute('data-theme',t);
try{localStorage.setItem('sd-theme-v2',t)}catch(e){}paint();window.dispatchEvent(new CustomEvent('nc-theme',{detail:t}))};
window.addEventListener('storage',function(e){if(e.key==='sd-theme-v2'){document.documentElement.setAttribute('data-theme',
e.newValue==='light'?'light':'dark');paint()}});
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',paint);else paint();})();</script>"""

PAGES = {
    "today": ("Today", "Can you trade, on which accounts, and what"),
    "journal": ("Journal", "Every trade you take, journalled automatically"),
    "playbook": ("Playbook", "Prop risk room, edge lab and the rules the best funds use"),
    "screener": ("Screener", "Rule-based ranking of US stocks, ETFs, gold and crypto"),
    "advisor": ("Advisor", "Routines, alerts and trade proposals"),
    "account": ("Account", "Settings"),
    "billing": ("Plan", "Plans, payments and receipts"),
}



import northchart_pwa as _pwa  # noqa: E402
MARK = _pwa.mark_svg()

def head() -> str:
    return (FONTS + '<meta name="theme-color" content="#ffffff">'
            '<link rel="manifest" href="/manifest.webmanifest">'
            '<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">'
            '<link rel="icon" type="image/svg+xml" href="/icons/mark.svg">'
            '<link rel="icon" type="image/x-icon" href="/favicon.ico" sizes="16x16 32x32 48x48">'
            + THEME_BOOT + "<style>" + CSS + SYSTEM_CSS + "</style>")


# ------------------------------------------------------------------ design system and shell (Nov 2026 remake)
# Calm cockpit: one type scale, one spacing scale, one set of components. Every page gets the same left rail
# (desktop), bottom tabs (phone) and Ctrl+K command palette from here, so no page draws its own menu.

SYSTEM_CSS = """
:root{--fs-xs:12px;--fs-sm:13px;--fs-md:15px;--fs-lg:18px;--fs-xl:24px;--fs-2xl:32px;
--s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:32px;--s7:48px;
--r-sm:8px;--r-md:12px;--r-lg:16px;--ease:cubic-bezier(.2,.8,.2,1);--rail:76px;--tabbar:64px}
html[data-theme="dark"]{--dim:#9aa4b4}
body.nc-shell{padding-left:var(--rail)}
@media(max-width:899px){body.nc-shell{padding-left:0;padding-bottom:calc(var(--tabbar) + env(safe-area-inset-bottom))}}
.nc-rail{position:fixed;inset:0 auto 0 0;width:var(--rail);z-index:60;display:flex;flex-direction:column;align-items:center;gap:4px;
padding:14px 0 12px;background:var(--p1);border-right:1px solid var(--bd)}
.nc-rail .nc-mark{margin-bottom:14px;text-decoration:none}
.nc-ri{position:relative;width:60px;display:flex;flex-direction:column;align-items:center;gap:3px;padding:8px 0 7px;border-radius:12px;
color:var(--dim);text-decoration:none;font:600 11px var(--nc-font);border:0;background:none;cursor:pointer;transition:background .15s var(--ease),color .15s}
.nc-ri svg{width:21px;height:21px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.nc-ri:hover{color:var(--tx);background:var(--p2)}
.nc-ri.on{color:var(--tx);background:var(--p3)}
.nc-ri.on::before{content:"";position:absolute;left:-8px;top:12px;bottom:12px;width:3px;border-radius:3px;background:var(--gold)}
.nc-ri .nc-dot{position:absolute;top:4px;right:9px;min-width:17px;height:17px;padding:0 4px;border-radius:9px;background:var(--b);color:#fff;
font:700 10px var(--nc-font);display:grid;place-items:center}
.nc-rail .nc-sp{flex:1}
.nc-av{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font:700 13px var(--nc-font);color:#0b0d10;
background:linear-gradient(140deg,#f3d774,#c9a227);text-decoration:none;margin-top:6px}
.nc-tabs{display:none}
@media(max-width:899px){
.nc-rail{display:none}
.nc-tabs{display:grid;grid-template-columns:repeat(5,1fr);position:fixed;inset:auto 0 0 0;z-index:60;height:calc(var(--tabbar) + env(safe-area-inset-bottom));
padding-bottom:env(safe-area-inset-bottom);background:var(--header-bg);backdrop-filter:saturate(1.6) blur(18px);-webkit-backdrop-filter:saturate(1.6) blur(18px);
border-top:1px solid var(--bd)}
.nc-tabs .nc-ri{width:auto;border-radius:0;padding:9px 0 6px}
.nc-tabs .nc-ri.on{background:none;color:var(--gold)}
.nc-tabs .nc-ri.on::before{display:none}}
/* palette */
.nc-pal{position:fixed;inset:0;z-index:90;display:none;align-items:flex-start;justify-content:center;padding:12vh 16px 16px;background:rgba(5,7,10,.55);backdrop-filter:blur(3px)}
.nc-pal.open{display:flex}
.nc-palbox{width:min(620px,100%);background:var(--p1);border:1px solid var(--bd2);border-radius:var(--r-lg);box-shadow:var(--shadow-lg);overflow:hidden}
.nc-palbox input{width:100%;box-sizing:border-box;border:0!important;border-bottom:1px solid var(--bd)!important;border-radius:0!important;background:transparent!important;
padding:18px 20px;font:500 var(--fs-md) var(--nc-font);color:var(--tx);box-shadow:none!important}
.nc-pallist{max-height:50vh;overflow-y:auto;padding:6px}
.nc-palgrp{font:600 11px var(--nc-font);color:var(--dim2);text-transform:uppercase;letter-spacing:.06em;padding:10px 12px 4px}
.nc-palit{display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:10px;color:var(--tx);text-decoration:none;cursor:pointer;font-size:var(--fs-sm)}
.nc-palit small{margin-left:auto;color:var(--dim);font-size:var(--fs-xs)}
.nc-palit.sel{background:var(--p3)}
.nc-palfoot{display:flex;gap:14px;padding:10px 16px;border-top:1px solid var(--bd);color:var(--dim);font-size:var(--fs-xs)}
.nc-palfoot kbd,.nc-kbd{font:600 11px var(--nc-mono);padding:1px 6px;border-radius:5px;border:1px solid var(--bd2);background:var(--p2);color:var(--dim)}
/* shared components */
.nc-page{max-width:1320px;margin:0 auto;padding:var(--s5) var(--s5) var(--s7)}
@media(max-width:700px){.nc-page{padding:var(--s4) var(--s3) var(--s6)}}
.nc-h1{font:700 var(--fs-xl)/1.2 var(--nc-font);letter-spacing:-.02em;margin:0}
.nc-h2{font:700 var(--fs-md)/1.3 var(--nc-font);letter-spacing:-.01em;margin:0}
.nc-lede{color:var(--dim);font-size:var(--fs-sm);margin:var(--s1) 0 0;max-width:760px;line-height:1.5}
.nc-label{font:600 var(--fs-xs) var(--nc-font);color:var(--dim)}
.nc-card{background:var(--p1);border:1px solid var(--bd);border-radius:var(--r-lg);padding:var(--s4) var(--s5)}
@media(max-width:700px){.nc-card{padding:var(--s4)}}
.nc-row{display:flex;align-items:center;gap:var(--s3)}
.nc-badge{display:inline-flex;align-items:center;gap:5px;font:600 var(--fs-xs) var(--nc-font);padding:3px 9px;border-radius:99px;background:var(--p3);color:var(--dim);white-space:nowrap}
.nc-badge.g{background:var(--gt);color:var(--g)}.nc-badge.r{background:var(--rt);color:var(--r)}.nc-badge.a{background:var(--at);color:var(--a)}.nc-badge.b{background:var(--bt);color:var(--b)}
.nc-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;font:600 var(--fs-sm) var(--nc-font);padding:9px 16px;border-radius:10px;
border:1px solid var(--bd2);background:var(--p2);color:var(--tx);cursor:pointer;text-decoration:none;transition:filter .15s,border-color .15s}
.nc-btn:hover{border-color:var(--dim2)}
.nc-btn.pri{background:var(--tx);color:var(--p1);border-color:var(--tx)}
.nc-btn.pri:hover{filter:brightness(.92)}
.nc-banner{display:flex;align-items:flex-start;gap:var(--s3);padding:var(--s3) var(--s4);border-radius:var(--r-md);border:1px solid var(--bd);background:var(--p2);font-size:var(--fs-sm)}
.nc-banner.a{border-color:rgba(245,185,66,.35);background:var(--at)}.nc-banner.r{border-color:rgba(255,107,107,.35);background:var(--rt)}.nc-banner.g{border-color:rgba(47,211,143,.3);background:var(--gt)}
.nc-banner b{display:block;font-size:var(--fs-md);margin-bottom:2px}
.nc-tw{overflow-x:auto;-webkit-overflow-scrolling:touch}
.up{color:var(--g)}.dn{color:var(--r)}
"""

ICONS = {
    "today": '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    "home": '<svg viewBox="0 0 24 24"><path d="M4 19V5M4 19h16"/><path d="M8 15l3-4 3 2 5-6"/></svg>',
    "journal": '<svg viewBox="0 0 24 24"><path d="M6 3h11a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6z"/><path d="M6 3v18M10 8h6M10 12h6M10 16h3"/></svg>',
    "playbook": '<svg viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M9 12l2 2 4-4"/></svg>',
    "screener": '<svg viewBox="0 0 24 24"><path d="M4 5h16M7 12h10M10 19h4"/></svg>',
    "advisor": '<svg viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0-6 6v3l-2 3h16l-2-3V9a6 6 0 0 0-6-6z"/><path d="M10 19a2 2 0 0 0 4 0"/></svg>',
    "agents": '<svg viewBox="0 0 24 24"><path d="M12 3l1.8 4.2L18 9l-4.2 1.8L12 15l-1.8-4.2L6 9l4.2-1.8z"/><path d="M18 15l.9 2.1L21 18l-2.1.9L18 21l-.9-2.1L15 18l2.1-.9z"/></svg>',
    "search": '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>',
    "more": '<svg viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.4"/><circle cx="12" cy="12" r="1.4"/><circle cx="19" cy="12" r="1.4"/></svg>',
    "theme": '<svg viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>',
}

RAIL = [("/", "Desk", "home"), ("/today", "Today", "today"), ("/journal", "Journal", "journal"),
        ("/playbook", "Playbook", "playbook"), ("/screener", "Screener", "screener"), ("/#advisor", "Advisor", "advisor")]
TABS = [("/", "Desk", "home"), ("/today", "Today", "today"), ("/journal", "Journal", "journal"),
        ("/playbook", "Playbook", "playbook")]

SHELL_JS = r"""<script>(function(){
document.body.classList.add('nc-shell');
var PAGES=[['Desk','/','Chart and the trade plan'],['Today','/today','Readiness, accounts and the best setup'],
['Journal','/journal','Every trade, review queue'],['Playbook','/playbook','Risk room, edge lab, pass odds'],
['Screener','/screener','Stocks, ETFs, gold and crypto ranked'],['Advisor','/#advisor','Ask anything, with your briefs, alerts and proposals'],['Advisor app','/advisor','Get it on your phone, desktop and Telegram'],
['Account','/account','Profile, brokers, security'],['Plans','/pricing','Free, Plus and Pro']];
var pal=document.getElementById('nc-pal'),inp=document.getElementById('nc-palq'),list=document.getElementById('nc-pallist'),syms=null,sel=0,items=[];
function go(h){ if(h==='/#advisor'&&window.ncOpenAgents){ window.ncOpenAgents(); close(); return } location.href=h }
document.querySelectorAll('a[href="/#advisor"]').forEach(function(a){ a.addEventListener('click',function(e){ if(window.ncOpenAgents){ e.preventDefault(); window.ncOpenAgents() } }) });
function render(){ var q=(inp.value||'').trim().toLowerCase(), out=[];
  PAGES.forEach(function(p){ if(!q||p[0].toLowerCase().indexOf(q)>=0||p[2].toLowerCase().indexOf(q)>=0) out.push({g:'Go to',t:p[0],s:p[2],h:p[1]}) });
  (syms||[]).forEach(function(s){ if(!q||s.sym.toLowerCase().indexOf(q)>=0||(s.name||'').toLowerCase().indexOf(q)>=0)
    out.push({g:'Instruments',t:s.sym,s:(s.name||'')+(s.direction&&s.direction!=='NEUTRAL'?' · '+(s.direction==='LONG'?'Long':'Short'):''),h:'/?sym='+encodeURIComponent(s.sym)}) });
  out.push({g:'Actions',t:'Switch light or dark',s:'Theme',a:function(){window.ncToggleTheme();close()}});
  items=out.slice(0,40); if(sel>=items.length) sel=0; var g='', html='';
  items.forEach(function(it,i){ if(it.g!==g){ g=it.g; html+='<div class="nc-palgrp">'+g+'</div>' }
    html+='<div class="nc-palit'+(i===sel?' sel':'')+'" data-i="'+i+'"><span>'+it.t.replace(/</g,'&lt;')+'</span><small>'+it.s.replace(/</g,'&lt;')+'</small></div>' });
  list.innerHTML=html||'<div class="nc-palit">Nothing matches</div>' }
function open(){ pal.classList.add('open'); inp.value=''; sel=0; render(); setTimeout(function(){inp.focus()},10);
  if(!syms) fetch('/api/roster').then(function(r){return r.json()}).then(function(j){ syms=j.symbols||[]; render() }).catch(function(){}) }
function close(){ pal.classList.remove('open') }
function pick(i){ var it=items[i]; if(!it) return; if(it.a) it.a(); else go(it.h) }
window.ncPalette=open;
inp.addEventListener('input',function(){sel=0;render()});
list.addEventListener('click',function(e){ var el=e.target.closest('.nc-palit'); if(el&&el.dataset.i) pick(+el.dataset.i) });
pal.addEventListener('click',function(e){ if(e.target===pal) close() });
var gk=0;
window.addEventListener('keydown',function(e){
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){ e.preventDefault(); e.stopImmediatePropagation(); pal.classList.contains('open')?close():open(); return }
  if(pal.classList.contains('open')){
    if(e.key==='Escape'){ close(); return }
    if(e.key==='ArrowDown'){ e.preventDefault(); sel=Math.min(items.length-1,sel+1); render(); return }
    if(e.key==='ArrowUp'){ e.preventDefault(); sel=Math.max(0,sel-1); render(); return }
    if(e.key==='Enter'){ e.preventDefault(); pick(sel); return }
    return }
  var t=e.target.tagName; if(t==='INPUT'||t==='TEXTAREA'||t==='SELECT'||e.target.isContentEditable||e.ctrlKey||e.metaKey||e.altKey) return;
  if(e.key==='g'){ gk=Date.now(); return }
  if(Date.now()-gk<900){ var m={t:'/today',d:'/',j:'/journal',p:'/playbook',s:'/screener'}[e.key]; gk=0; if(m){ e.preventDefault(); go(m) } }
},true);
fetch('/api/journal/queue').then(function(r){return r.ok?r.json():null}).then(function(j){ var n=j&&(j.count!=null?j.count:(j.items||j.queue||[]).length);
  if(n) document.querySelectorAll('[data-nc="journal"]').forEach(function(a){ var d=document.createElement('span'); d.className='nc-dot'; d.textContent=n>99?'99+':n; a.appendChild(d) }) }).catch(function(){});
fetch('/api/advisor/unread').then(function(r){return r.ok?r.json():null}).then(function(j){ var n=j&&j.count;
  if(n) document.querySelectorAll('[data-nc="advisor"]').forEach(function(a){ var d=document.createElement('span'); d.className='nc-dot'; d.textContent=n>99?'99+':n; a.appendChild(d) }) }).catch(function(){});
fetch('/api/auth/me').then(function(r){return r.json()}).then(function(j){ var u=j&&j.user; var a=document.getElementById('nc-av'); if(!a||!u) return;
  var n=(u.name||'').trim(); a.textContent=n?n.charAt(0).toUpperCase():'N'; a.title=n?n+' · Account':'Account' }).catch(function(){});
})();</script>"""


def nav(page: str) -> str:
    def item(href, label, key, cls="nc-ri"):
        on = ' on" aria-current="page' if key == page else ""
        return (f'<a class="{cls}{on}" href="{href}" data-nc="{key}">{ICONS[key]}'
                f'<span>{html.escape(label)}</span></a>')
    rail = "".join(item(h, l, k) for h, l, k in RAIL)
    tabs = "".join(item(h, l, k) for h, l, k in TABS)
    return (
        '<nav class="nc-rail" aria-label="Main">'
        '<a class="nc-mark" href="/" aria-label="Northcharts, the Desk">' + MARK + '</a>' + rail +
        '<span class="nc-sp"></span>'
        f'<button type="button" class="nc-ri" onclick="ncPalette()" title="Search (Ctrl+K)">{ICONS["search"]}<span>Search</span></button>'
        f'<button type="button" class="nc-ri" id="nc-theme" onclick="ncToggleTheme()">{ICONS["theme"]}<span>Theme</span></button>'
        '<a class="nc-av" id="nc-av" href="/account" aria-label="Account">·</a></nav>'
        '<nav class="nc-tabs" aria-label="Main">' + tabs +
        f'<button type="button" class="nc-ri" onclick="ncPalette()">{ICONS["more"]}<span>More</span></button></nav>'
        '<div class="nc-pal" id="nc-pal" role="dialog" aria-modal="true" aria-label="Search Northcharts">'
        '<div class="nc-palbox"><input id="nc-palq" placeholder="Go to a page or an instrument…" autocomplete="off" aria-label="Search">'
        '<div class="nc-pallist" id="nc-pallist"></div>'
        '<div class="nc-palfoot"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> open</span>'
        '<span><kbd>G</kbd> then <kbd>T</kbd> <kbd>D</kbd> <kbd>J</kbd> <kbd>P</kbd> <kbd>S</kbd> to jump</span><span><kbd>Esc</kbd> close</span></div>'
        '</div></div>' + THEME_SWITCH + SHELL_JS)


def inject(doc: bytes, page: str) -> bytes:
    text = doc.decode("utf-8")
    text = text.replace("<!--NC:HEAD-->", head(), 1).replace("<!--NC:NAV-->", nav(page), 1)
    return text.encode("utf-8")
