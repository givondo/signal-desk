"""Advisor on the desk site: where you get the Northcharts Advisor app. The Advisor itself is a
separate app (northcharts_advisor_app.py) that runs on your computer and your phone."""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Advisor · Northcharts</title><!--NC:HEAD-->
<style>
.ga{max-width:920px;margin:0 auto;padding-top:var(--s5)}
.ga-hero{text-align:center;padding:var(--s6) var(--s4) var(--s5)}
.ga-icon{width:112px;height:112px;border-radius:28px;background:#0b0d10;display:grid;place-items:center;margin:0 auto 22px;
  box-shadow:inset 0 0 0 1px rgba(255,255,255,.08),0 24px 50px rgba(15,23,42,.28)}
.ga-icon svg{width:70px;height:70px}
.ga-hero h1{font:800 38px/1.08 var(--nc-font);letter-spacing:-.035em;margin:0 0 10px}
.ga-hero p{color:var(--dim);font-size:17px;line-height:1.5;margin:0 auto 22px;max-width:520px}
.ga-acts{display:flex;gap:10px;justify-content:center;flex-wrap:wrap}
.ga-acts .nc-btn{padding:12px 22px;border-radius:12px;font-size:15px}
.ga-st{display:inline-flex;align-items:center;gap:8px;font:600 13px var(--nc-font);color:var(--dim);margin-top:16px}
.ga-st i{width:8px;height:8px;border-radius:50%;background:var(--dim2)}.ga-st i.g{background:var(--g);box-shadow:0 0 0 3px var(--gt)}
.ga-st a{color:var(--dim);text-decoration:underline;text-underline-offset:3px}
.ga-h{font:700 13px var(--nc-font);letter-spacing:.06em;text-transform:uppercase;color:var(--dim);text-align:center;margin:var(--s6) 0 var(--s4)}
.ga-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:var(--s4)}
.ga-card{display:flex;flex-direction:column;border:1px solid var(--bd);border-radius:20px;background:var(--p1);padding:22px;transition:border-color .15s,transform .15s}
.ga-card:hover{border-color:var(--bd2);transform:translateY(-1px)}
.ga-ic{width:44px;height:44px;border-radius:12px;display:grid;place-items:center;background:var(--p2);margin-bottom:14px}
.ga-ic svg{width:22px;height:22px;fill:none;stroke:var(--tx);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.ga-card h2{font:700 17px var(--nc-font);letter-spacing:-.01em;margin:0 0 4px}
.ga-card p{color:var(--dim);font-size:13.5px;line-height:1.5;margin:0 0 14px;flex:1}
.ga-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-top:14px;border-top:1px solid var(--bd)}
.ga-pill{display:inline-flex;align-items:center;gap:6px;font:600 12px var(--nc-font);color:var(--dim)}
.ga-pill i{width:7px;height:7px;border-radius:50%;background:var(--dim2)}.ga-pill.g{color:var(--g)}.ga-pill.g i{background:var(--g)}
.ga-row .nc-btn{padding:7px 14px;font-size:13px}
.ga-how{margin-top:12px}.ga-how summary{cursor:pointer;list-style:none;font:600 12.5px var(--nc-font);color:var(--b)}
.ga-how summary::-webkit-details-marker{display:none}
.ga-how ol{margin:8px 0 0;padding-left:18px;color:var(--dim);font-size:13px;line-height:1.65}
.ga-note{text-align:center;color:var(--dim);font-size:12.5px;margin:var(--s5) 0 var(--s6)}
</style></head><body><!--NC:NAV-->
<main class="nc-page"><div class="ga">
  <section class="ga-hero">
    <div class="ga-icon"><svg viewBox="0 0 64 64"><g fill="none" stroke="#e4c04a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 52.5 L12.5 26.5 L42.5 48.5 L42.5 13.5"/><path d="M33.5 20.5 L42.5 11.5 L51.5 20.5"/></g></svg></div>
    <h1>Northcharts Advisor</h1>
    <p>Briefs, alerts and sized ideas you approve, on your computer or phone, with this site closed.</p>
    <div class="ga-acts" id="acts"><button class="nc-btn pri" disabled>Checking…</button></div>
    <div><div class="ga-st" id="st"><i></i>Checking this computer…</div></div>
  </section>

  <div class="ga-h">Use it anywhere</div>
  <div class="ga-grid">
    <div class="ga-card">
      <div class="ga-ic"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg></div>
      <h2>This computer</h2><p>Its own window, starting with Windows. Keeps working when the window is closed.</p>
      <div class="ga-row"><span class="ga-pill" id="pcSt"><i></i>Checking</span><span id="pcBtn"></span></div>
      <details class="ga-how"><summary>How it works</summary><ol><li>Install once from this page.</li><li>Open Northcharts Advisor from the desktop or Start menu.</li><li>In Chrome, choose Install app in the address bar to pin it to the taskbar.</li></ol></details>
    </div>
    <div class="ga-card">
      <div class="ga-ic"><svg viewBox="0 0 24 24"><path d="M21 4L3 11l6 2 2 6 3-4 5 4z"/><path d="M9 13l8-6"/></svg></div>
      <h2>Telegram</h2><p>Text your Advisor from anywhere and approve proposals with a tap.</p>
      <div class="ga-row"><span class="ga-pill" id="tgSt"><i></i>Checking</span><span id="tgBtn"></span></div>
      <details class="ga-how"><summary>How to set it up</summary><ol><li>In Telegram, message @BotFather and send /newbot.</li><li>Paste the token in the Advisor under Settings, Channels.</li><li>Message your bot, then press Link my chat.</li></ol></details>
    </div>
    <div class="ga-card">
      <div class="ga-ic"><svg viewBox="0 0 24 24"><rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/></svg></div>
      <h2>Phone app</h2><p>The same app on your home screen, over your Wi-Fi or anywhere with Tailscale.</p>
      <div class="ga-row"><span class="ga-pill" id="phSt"><i></i>Checking</span><span id="phBtn"></span></div>
      <details class="ga-how"><summary>How to set it up</summary><ol><li>In the Advisor, open Settings, then Phone, and switch it on.</li><li>Open the address it shows on your phone and enter the PIN.</li><li>Use Add to Home Screen.</li></ol></details>
    </div>
  </div>
  <p class="ga-note">The Advisor never places orders. You approve ideas and place them by hand.</p>
</div></main>
<script>
(function(){
function J(u,b){return fetch(u,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}).then(function(r){return r.json()})}
function $(i){return document.getElementById(i)}
function pill(id,on,txt){var e=$(id);e.className='ga-pill'+(on?' g':'');e.innerHTML='<i></i>'+txt}
var url='http://localhost:8897/';
function openApp(hash){window.open(url+(hash||''),'northcharts-advisor','width=480,height=880')}
function install(btn){btn.disabled=true;btn.textContent='Installing…';J('/api/advisor/install',{}).then(function(r){
  $('st').innerHTML='<i></i>'+(r.ok?'Installed. Starting the Advisor…':(r.error||'Could not install here. Use the installer.'));setTimeout(load,8000)})}
function load(){J('/api/advisor/state').then(function(d){if(d&&d.ok===false&&!d.config)return preview();var on=d.status&&d.status.running,c=d.config||{},ch=c.channels||{},tg=ch.telegram||{},ph=c.phone||{};
  url='http://localhost:'+(c.app_port||8897)+'/';
  $('acts').innerHTML=on?'<button class="nc-btn pri" id="open">Open the Advisor</button>':'<button class="nc-btn pri" id="inst">Install on this PC</button><a class="nc-btn" href="/advisor/install.cmd">Download installer</a>';
  $('st').innerHTML=on?'<i class="g"></i>Running on this computer · <a href="/advisor/install.cmd">Download installer</a>':'<i></i>Not installed on this computer yet';
  if($('open'))$('open').onclick=function(){openApp()};if($('inst'))$('inst').onclick=function(){install(this)};
  pill('pcSt',on,on?'Running':'Not installed');
  $('pcBtn').innerHTML=on?'<button class="nc-btn" id="pcOpen">Open</button>':'<button class="nc-btn" id="pcInst">Install</button>';
  if($('pcOpen'))$('pcOpen').onclick=function(){openApp()};if($('pcInst'))$('pcInst').onclick=function(){install(this)};
  var tgOn=!!(tg.chat_id&&tg.on);pill('tgSt',tgOn,tg.chat_id?(tg.on?'Linked'+(tg.name?' to '+tg.name:''):'Linked, switched off'):'Not set up');
  $('tgBtn').innerHTML=on?'<button class="nc-btn" id="tgGo">'+(tg.chat_id?'Settings':'Set up')+'</button>':'';
  if($('tgGo'))$('tgGo').onclick=function(){openApp('#settings-channels')};
  pill('phSt',!!ph.on,ph.on?'On':'Off');
  $('phBtn').innerHTML=on?'<button class="nc-btn" id="phGo">'+(ph.on?'Settings':'Set up')+'</button>':'';
  if($('phGo'))$('phGo').onclick=function(){openApp('#settings-phone')};
}).catch(function(){preview()})}
function preview(){$('acts').innerHTML='<a class="nc-btn pri" href="/pricing">See what is included</a>';
  $('st').innerHTML='<i></i>In private preview. It opens to every trader soon.';
  ['pc','tg','ph'].forEach(function(k){pill(k+'St',false,'Coming soon');$(k+'Btn').innerHTML=''})}
load();
})();
</script></body></html>"""
