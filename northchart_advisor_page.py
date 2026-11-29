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
.ga-grid{display:grid;align-items:start;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:var(--s4)}
.ga-card{display:flex;flex-direction:column;border:1px solid var(--bd);border-radius:20px;background:var(--p1);padding:22px;transition:border-color .15s,transform .15s}
.ga-card:hover{border-color:var(--bd2);transform:translateY(-1px)}
.ga-ic{width:44px;height:44px;border-radius:12px;display:grid;place-items:center;background:var(--p2);margin-bottom:14px}
.ga-ic svg{width:22px;height:22px;fill:none;stroke:var(--tx);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.ga-card h2{font:700 17px var(--nc-font);letter-spacing:-.01em;margin:0 0 4px}
.ga-card p{color:var(--dim);font-size:13.5px;line-height:1.5;margin:0 0 14px}
.ga-row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-top:14px;border-top:1px solid var(--bd)}
.ga-pill{display:inline-flex;align-items:center;gap:6px;font:600 12px var(--nc-font);color:var(--dim)}
.ga-pill i{width:7px;height:7px;border-radius:50%;background:var(--dim2)}.ga-pill.g{color:var(--g)}.ga-pill.g i{background:var(--g)}
.ga-row .nc-btn{padding:7px 14px;font-size:13px}
.ga-how{margin-top:12px}.ga-how summary{cursor:pointer;list-style:none;font:600 12.5px var(--nc-font);color:var(--b)}
.ga-how summary::-webkit-details-marker{display:none}
.ga-how ol{margin:8px 0 0;padding-left:18px;color:var(--dim);font-size:13px;line-height:1.65}
.ga-top{display:flex;align-items:center;justify-content:space-between;margin-bottom:14px}.ga-top .ga-ic{margin:0}
.ga-body{border-top:1px solid var(--bd);padding-top:14px;display:flex;flex-direction:column;gap:10px}
.ga-step{display:grid;grid-template-columns:22px 1fr;gap:10px;align-items:start;font-size:13px;line-height:1.45}
.ga-step>b{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;background:var(--p2);font:700 11px var(--nc-font);color:var(--dim)}
.ga-step.done>b{background:var(--gt);color:var(--g)}
.ga-step a{color:var(--b);font-weight:600;text-decoration:none}
.ga-in{display:flex;gap:6px;margin-top:6px}.ga-in input{flex:1;min-width:0;background:var(--p2);border:1px solid var(--bd);color:var(--tx);border-radius:9px;padding:8px 10px;font:500 13px var(--nc-font)}
.ga-in .nc-btn{padding:7px 12px;font-size:12.5px}
.ga-sw{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:13px}
.ga-sw label{position:relative;width:40px;height:24px;flex:none}.ga-sw input{opacity:0;width:0;height:0}
.ga-sw i{position:absolute;inset:0;border-radius:99px;background:var(--p3);border:1px solid var(--bd2);cursor:pointer}
.ga-sw i::after{content:"";position:absolute;left:3px;top:3px;width:16px;height:16px;border-radius:50%;background:var(--dim);transition:.15s}
.ga-sw input:checked+i{background:var(--g);border-color:var(--g)}.ga-sw input:checked+i::after{left:19px;background:#fff}
.ga-pin{font:700 26px var(--nc-mono,monospace);letter-spacing:.22em}
.ga-addr{word-break:break-all;font:600 13px var(--nc-mono,monospace);background:var(--p2);border-radius:8px;padding:7px 10px;display:flex;justify-content:space-between;gap:8px;align-items:center}
.ga-addr small{font:600 11px var(--nc-font);color:var(--dim);white-space:nowrap}
.ga-btns{display:flex;gap:8px;flex-wrap:wrap}.ga-btns .nc-btn{padding:7px 12px;font-size:12.5px}
.ga-msg{font-size:12.5px;color:var(--dim);min-height:16px}
.ga-kv{display:flex;justify-content:space-between;font-size:13px}.ga-kv span{color:var(--dim)}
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
      <div class="ga-top"><div class="ga-ic"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg></div><span class="ga-pill" id="pcSt"><i></i>Checking</span></div>
      <h2>On your computer</h2><p>The Advisor in its own window, kept on your taskbar. It keeps working when the window is closed.</p>
      <div class="ga-body" id="pcBody"></div>
    </div>
    <div class="ga-card">
      <div class="ga-top"><div class="ga-ic"><svg viewBox="0 0 24 24"><path d="M21 4L3 11l6 2 2 6 3-4 5 4z"/><path d="M9 13l8-6"/></svg></div><span class="ga-pill" id="tgSt"><i></i>Checking</span></div>
      <h2>Telegram</h2><p>Text your Advisor from anywhere and approve proposals with a tap.</p>
      <div class="ga-body" id="tgBody"></div>
    </div>
    <div class="ga-card">
      <div class="ga-top"><div class="ga-ic"><svg viewBox="0 0 24 24"><rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/></svg></div><span class="ga-pill" id="phSt"><i></i>Checking</span></div>
      <h2>Phone app</h2><p id="phDesc">The same Advisor on your phone's home screen, with the same chat and settings.</p>
      <div class="ga-body" id="phBody"></div>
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
var S={};
function esc(x){return String(x==null?'':x).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function step(n,done,html){return '<div class="ga-step'+(done?' done':'')+'"><b>'+(done?'✓':n)+'</b><div>'+html+'</div></div>'}
function sw(id,on,label){return '<div class="ga-sw"><span>'+label+'</span><label><input type="checkbox" id="'+id+'"'+(on?' checked':'')+'><i></i></label></div>'}
function msg(id,t){var e=$(id);if(e)e.textContent=t}
function save(c){return J('/api/advisor/config',c)}
function drawPc(d,on){var st=d.status||{},b=$('pcBody'),ch=(d.config||{}).channels||{};
  if(!on){b.innerHTML='<div class="ga-btns"><button class="nc-btn pri" id="pcInst">Install on this PC</button><a class="nc-btn" href="/advisor/install.cmd">Download installer</a></div><div class="ga-msg" id="pcMsg"></div>';
    $('pcInst').onclick=function(){install(this)};return}
  b.innerHTML='<div class="ga-kv"><span>Brain</span><b>'+(st.brain==='claude'?'Claude Code':'Desk rules engine')+'</b></div>'+
    (st.brain==='claude'?'':'<div class="ga-msg">For Claude: open PowerShell, run <b>claude</b>, then <b>/login</b>.</div>')+
    sw('pcWin',ch.windows,'Windows notifications')+
    '<div class="ga-btns"><button class="nc-btn pri" id="pcOpen">Open</button><button class="nc-btn" id="pcTest">Send a test</button><button class="nc-btn" id="pcBrain">Check Claude</button></div><div class="ga-msg" id="pcMsg"></div>';
  $('pcOpen').onclick=function(){openApp()};
  $('pcTest').onclick=function(){J('/api/advisor/test',{}).then(function(r){msg('pcMsg',r.ok?'Sent. Look for a Windows notification.':(r.error||'Not sent'))})};
  $('pcBrain').onclick=function(){J('/api/advisor/brain',{}).then(function(){msg('pcMsg','Checking Claude Code…');setTimeout(load,9000)})};
  $('pcWin').onchange=function(){d.config.channels.windows=this.checked;save(d.config).then(function(){msg('pcMsg','Saved')})}}
function drawTg(d,on){var b=$('tgBody'),tg=((d.config||{}).channels||{}).telegram||{},tok=(d.secrets||{}).telegram;
  if(!on){b.innerHTML='<div class="ga-msg">Install the Advisor on this computer first.</div>';$('tgSt').className='ga-pill';return}
  b.innerHTML=step(1,tok,'Open <a href="https://t.me/BotFather" target="_blank" rel="noopener">@BotFather</a> in Telegram, send <b>/newbot</b> and copy the token.')+
    step(2,tok,tok?'Token saved.':'Paste the token:<div class="ga-in"><input id="tgTok" type="password" placeholder="123456:ABC…" autocomplete="off"><button class="nc-btn" id="tgSave">Save</button></div>')+
    step(3,!!tg.chat_id,tg.chat_id?'Linked'+(tg.name?' to '+esc(tg.name):'')+'.':'Send your new bot any message, then <div class="ga-btns" style="margin-top:6px"><button class="nc-btn" id="tgFind"'+(tok?'':' disabled')+'>Link my chat</button></div>')+
    (tg.chat_id?sw('tgOn',tg.on,'Send briefs and alerts to Telegram'):'')+'<div class="ga-msg" id="tgMsg"></div>';
  if($('tgSave'))$('tgSave').onclick=function(){var v=$('tgTok').value.trim();if(!v)return msg('tgMsg','Paste the token first');J('/api/advisor/secret',{telegram_token:v}).then(function(){load()})};
  if($('tgFind'))$('tgFind').onclick=function(){msg('tgMsg','Looking for your message…');J('/api/advisor/telegram_find',{}).then(function(r){msg('tgMsg',r.ok?'Linked. Check Telegram for a hello.':(r.error||'Not found'));if(r.ok)load()})};
  if($('tgOn'))$('tgOn').onchange=function(){d.config.channels.telegram.on=this.checked;save(d.config).then(load)}}
function drawPh(d,on){var b=$('phBody'),p=d.phone||{};
  $('phDesc').textContent='The same app on your home screen, over your Wi-Fi or anywhere with Tailscale.';
  if(!on){b.innerHTML='<div class="ga-msg">Install the Advisor on this computer first.</div>';$('phSt').className='ga-pill';return}
  var urls=(p.ips||[]).map(function(x){return '<div class="ga-addr">http://'+esc(x.ip)+':'+p.port+'<small>'+esc(x.kind)+'</small></div>'}).join('')||'<div class="ga-msg">No Wi-Fi or Tailscale address found on this computer.</div>';
  b.innerHTML=sw('phOn',p.on,'Allow my phone')+(p.on?
    step(1,false,'Allow phones through Windows Firewall (one approval):<div class="ga-btns" style="margin-top:6px"><button class="nc-btn" id="phFw">Allow on my network</button></div>')+
    step(2,false,'On your phone, open one of these:'+urls)+
    step(3,false,'Enter this PIN, then use Add to Home Screen:<div class="ga-pin">'+esc(p.pin)+'</div><div class="ga-btns"><button class="nc-btn" id="phPin">New PIN</button></div>')
    :'<div class="ga-msg">Switch on to get a PIN and the address to open on your phone. It changes within a minute.</div>')+'<div class="ga-msg" id="phMsg"></div>';
  $('phOn').onchange=function(){J('/api/advisor/phone',{on:this.checked}).then(load)};
  if($('phPin'))$('phPin').onclick=function(){if(confirm('Make a new PIN? Phones already paired will need it.'))J('/api/advisor/phone',{new_pin:true}).then(load)};
  if($('phFw'))$('phFw').onclick=function(){J('/api/advisor/firewall',{}).then(function(r){msg('phMsg',r.ok?'Approve the Windows prompt on this computer to finish.':(r.error||'Could not start'))})}}
function cloudCards(d){var c=d.config||{},tg=((c.channels||{}).telegram)||{},app=location.origin+'/advisor/app',st=d.status||{};
  url='/advisor/app';
  $('acts').innerHTML='<button class="nc-btn pri" id="open">Open the Advisor</button>';$('open').onclick=function(){openApp()};
  $('st').innerHTML='<i class="g"></i>Always on in the Northcharts cloud. Works with this site closed.';
  pill('pcSt',true,'Ready');pill('tgSt',!!(tg.chat_id&&tg.on),tg.chat_id?(tg.on?'Linked':'Linked, off'):(d.telegram_bot?'Not linked':'Coming soon'));pill('phSt',true,'Ready');
  $('pcBody').innerHTML='<div class="ga-kv"><span>Brain</span><b>'+(st.brain==='api'?'Claude':'Desk team')+'</b></div>'+
    step(1,false,'Open the Advisor. It opens in its own window.')+step(2,false,'In Chrome or Edge, press <b>Install</b> in the address bar to keep it on your taskbar and desktop.')+
    '<div class="ga-btns"><button class="nc-btn pri" id="pcOpen">Open the Advisor</button><button class="nc-btn" id="pcTest">Send a test</button></div><div class="ga-msg" id="pcMsg"></div>';
  $('pcOpen').onclick=function(){openApp()};
  $('pcTest').onclick=function(){J('/api/advisor/test',{}).then(function(r){msg('pcMsg',r.ok?'Sent. It appears in the Advisor within a minute.':(r.error||'Not sent'))})};
  if(!d.telegram_bot){$('tgBody').innerHTML='<div class="ga-msg">The Northcharts Telegram bot is coming soon.</div>'}
  else{$('tgBody').innerHTML=(tg.chat_id?'<div class="ga-kv"><span>Chat</span><b>Linked'+(tg.name?' to '+esc(tg.name):'')+'</b></div>'+sw('tgOn',tg.on,'Send briefs and alerts to Telegram'):
      step(1,false,'Press Connect. Telegram opens with the Northcharts bot.')+step(2,false,'Press <b>Start</b>. That links your chat, nothing else to type.'))+
    '<div class="ga-btns"><button class="nc-btn'+(tg.chat_id?'':' pri')+'" id="tgLink">'+(tg.chat_id?'Link again':'Connect Telegram')+'</button></div><div class="ga-msg" id="tgMsg"></div>';
    $('tgLink').onclick=function(){J('/api/advisor/telegram_link',{}).then(function(r){if(r.url){window.open(r.url,'_blank');msg('tgMsg','Press Start in Telegram. This card updates when it is linked.');setTimeout(load,15000);setTimeout(load,40000)}else msg('tgMsg',r.error||'Not available yet')})};
    if($('tgOn'))$('tgOn').onchange=function(){d.config.channels.telegram.on=this.checked;save(d.config).then(load)}}
  $('phBody').innerHTML=step(1,false,'On your phone, open:<div class="ga-addr" style="margin-top:6px">'+esc(app)+'<button class="nc-btn" id="phCopy" style="padding:4px 10px;font-size:12px">Copy</button></div>')+
    step(2,false,'Sign in with this account.')+step(3,false,'iPhone: Share, then <b>Add to Home Screen</b>. Android: the menu, then <b>Install app</b>.')+
    (tg.chat_id?'<div class="ga-btns"><button class="nc-btn" id="phTg">Send the link to my Telegram</button></div>':'')+'<div class="ga-msg" id="phMsg"></div>';
  $('phCopy').onclick=function(){(navigator.clipboard?navigator.clipboard.writeText(app):Promise.reject()).then(function(){msg('phMsg','Copied')},function(){msg('phMsg',app)})};
  if($('phTg'))$('phTg').onclick=function(){J('/api/advisor/send_link',{}).then(function(r){msg('phMsg',r.ok?'Sent to your Telegram chat.':(r.error||'Not sent'))})}}
function load(){J('/api/advisor/state').then(function(d){if(d&&d.ok===false&&!d.config)return preview();if(d.mode==='cloud'){S=d;return cloudCards(d)}var on=d.status&&d.status.running,c=d.config||{},ch=c.channels||{},tg=ch.telegram||{},ph=c.phone||{};
  url='http://localhost:'+(c.app_port||8897)+'/';
  $('acts').innerHTML=on?'<button class="nc-btn pri" id="open">Open the Advisor</button>':'<button class="nc-btn pri" id="inst">Install on this PC</button><a class="nc-btn" href="/advisor/install.cmd">Download installer</a>';
  $('st').innerHTML=on?'<i class="g"></i>Running on this computer · <a href="/advisor/install.cmd">Download installer</a>':'<i></i>Not installed on this computer yet';
  if($('open'))$('open').onclick=function(){openApp()};if($('inst'))$('inst').onclick=function(){install(this)};
  S=d;pill('pcSt',on,on?'Running':'Not installed');var tg=((c.channels||{}).telegram)||{};pill('tgSt',!!(tg.chat_id&&tg.on),tg.chat_id?(tg.on?'Linked':'Linked, off'):'Not set up');pill('phSt',!!(d.phone||{}).on,(d.phone||{}).on?'On':'Off');drawPc(d,on);drawTg(d,on);drawPh(d,on);
}).catch(function(){preview()})}
function preview(){$('acts').innerHTML='<a class="nc-btn pri" href="/pricing">See what is included</a>';
  $('st').innerHTML='<i></i>In private preview. It opens to every trader soon.';
  ['pc','tg','ph'].forEach(function(k){pill(k+'St',false,'Coming soon');$(k+'Body').innerHTML=''})}
load();
})();
</script></body></html>"""
