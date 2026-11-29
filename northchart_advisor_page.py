"""Advisor on the desk site: the product page for the Northcharts Advisor app. The Advisor itself is a
separate app (northcharts_advisor_app.py) that runs on your computer and your phone, or in the cloud."""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Advisor · Northcharts</title><!--NC:HEAD-->
<style>
.av{max-width:1080px;margin:0 auto}
.av-hero{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr);gap:56px;align-items:center;padding:48px 8px 40px}
@media(max-width:900px){.av-hero{grid-template-columns:1fr;gap:36px;padding:24px 0 24px}.av-shot{order:2}}
.av-badge{display:inline-flex;align-items:center;gap:8px;font:600 12.5px var(--nc-font);color:var(--dim);background:var(--p2);border:1px solid var(--bd);padding:5px 12px 5px 10px;border-radius:99px}
.av-badge i{width:7px;height:7px;border-radius:50%;background:var(--dim2)}.av-badge i.g{background:var(--g);box-shadow:0 0 0 3px var(--gt)}
.av-hero h1{font:800 clamp(34px,5vw,52px)/1.04 var(--nc-font);letter-spacing:-.04em;margin:18px 0 14px}
.av-lede{color:var(--dim);font-size:18px;line-height:1.55;margin:0 0 26px;max-width:540px}
.av-acts{display:flex;gap:10px;flex-wrap:wrap}
.av-acts .nc-btn{padding:13px 24px;border-radius:12px;font-size:15px}
.av-small{color:var(--dim2);font-size:13px;margin-top:16px}
/* product preview */
.av-shot{display:flex;justify-content:center}
.av-phone{width:300px;border-radius:44px;background:#0b0d10;padding:10px;box-shadow:0 40px 80px rgba(15,23,42,.28),0 0 0 1px rgba(255,255,255,.06) inset}
.av-scr{border-radius:35px;background:#fff;color:#0f172a;overflow:hidden;height:560px;display:flex;flex-direction:column;font-family:var(--nc-font)}
.av-sb{display:flex;justify-content:space-between;padding:12px 24px 4px;font:600 12px var(--nc-font)}
.av-ah{display:flex;align-items:center;gap:10px;padding:8px 18px 12px;border-bottom:1px solid #eef0f3}
.av-ah .mk{width:30px;height:30px;border-radius:9px;background:#0b0d10;display:grid;place-items:center}.av-ah .mk svg{width:19px;height:19px}
.av-ah b{display:block;font-size:14px}.av-ah span{display:block;font-size:10.5px;color:#6b7280}
.av-ah span i{display:inline-block;width:6px;height:6px;border-radius:50%;background:#0d9b6e;margin-right:5px}
.av-th{flex:1;padding:12px 18px;display:flex;flex-direction:column;gap:12px;overflow:hidden}
.av-lb{font:700 9.5px var(--nc-font);letter-spacing:.08em;text-transform:uppercase;color:#6b7280;margin-bottom:5px}
.av-tx{font-size:12.5px;line-height:1.55}
.av-q{font:700 15px var(--nc-font);letter-spacing:-.01em;margin-bottom:6px;padding-top:12px;border-top:1px solid #eef0f3}
.av-car{display:inline-block;width:6px;height:13px;background:#2563eb;vertical-align:-2px;margin-left:2px;border-radius:1px;animation:avb 1s steps(2) infinite}
@keyframes avb{50%{opacity:0}}
.av-pr{border:1px solid rgba(201,162,39,.45);border-radius:14px;padding:10px 12px}
.av-pr .t{display:flex;align-items:center;gap:6px;margin-bottom:8px;font:700 13px var(--nc-font)}
.av-pr .t em{font-style:normal;font:800 10px var(--nc-font);padding:2px 8px;border-radius:99px;background:rgba(208,68,56,.1);color:#d04438}
.av-pr .t small{margin-left:auto;color:#6b7280;font-weight:700;font-size:10.5px}
.av-pr .l{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;margin-bottom:8px}
.av-pr .l div{background:#f3f4f6;border-radius:8px;padding:5px 7px;font:700 11.5px var(--nc-mono)}.av-pr .l span{display:block;font:600 8.5px var(--nc-font);color:#6b7280;text-transform:uppercase;letter-spacing:.05em}
.av-pr .b{display:grid;grid-template-columns:1fr 1fr;gap:6px}.av-pr .b span{text-align:center;font:600 11.5px var(--nc-font);padding:7px;border-radius:9px;background:#f3f4f6}
.av-pr .b span:first-child{background:#0f172a;color:#fff}
.av-in{margin:0 12px 14px;border:1px solid #dcdfe4;border-radius:18px;padding:12px 14px;font-size:12px;color:#a0a6b1}
/* features */
.av-feats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;border:1px solid var(--bd);border-radius:20px;background:var(--p1);overflow:hidden;margin:8px 0 0}
@media(max-width:760px){.av-feats{grid-template-columns:1fr}}
.av-feats>div{padding:24px 24px 26px;border-left:1px solid var(--bd)}.av-feats>div:first-child{border-left:0}
@media(max-width:760px){.av-feats>div{border-left:0;border-top:1px solid var(--bd)}.av-feats>div:first-child{border-top:0}}
.av-fi{width:36px;height:36px;border-radius:10px;background:var(--p2);display:grid;place-items:center;margin-bottom:14px}
.av-fi svg,.av-wi svg{width:19px;height:19px;fill:none;stroke:var(--tx);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.av-feats h3{font:700 16px var(--nc-font);margin:0 0 6px;letter-spacing:-.01em}
.av-feats p{color:var(--dim);font-size:14px;line-height:1.55;margin:0}
/* ways to use it */
.av-h{font:700 26px var(--nc-font);letter-spacing:-.025em;margin:56px 0 6px}
.av-hs{color:var(--dim);font-size:15px;margin:0 0 20px}
.av-ways{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
@media(max-width:900px){.av-ways{grid-template-columns:1fr}}
.av-w{border:1px solid var(--bd);border-radius:20px;background:var(--p1);padding:22px;display:flex;flex-direction:column}
.av-wt{display:flex;align-items:center;justify-content:space-between;margin-bottom:16px}
.av-wi{width:42px;height:42px;border-radius:12px;background:var(--p2);display:grid;place-items:center}
.av-st{display:inline-flex;align-items:center;gap:6px;font:600 12px var(--nc-font);color:var(--dim)}
.av-st i{width:7px;height:7px;border-radius:50%;background:var(--dim2)}.av-st.g{color:var(--g)}.av-st.g i{background:var(--g)}
.av-w h3{font:700 17px var(--nc-font);margin:0 0 6px;letter-spacing:-.01em}
.av-w p{color:var(--dim);font-size:14px;line-height:1.55;margin:0 0 18px;flex:1}
.av-wa{display:flex;gap:8px;flex-wrap:wrap}.av-wa .nc-btn{padding:9px 16px;font-size:13.5px;border-radius:10px}
.av-foot{display:flex;align-items:center;justify-content:center;gap:10px;color:var(--dim);font-size:13px;margin:40px 0 56px;text-align:center}
.av-foot svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.8;flex:none}
/* setup sheet */
.av-scrim{position:fixed;inset:0;z-index:80;background:rgba(5,7,10,.5);display:none;align-items:flex-start;justify-content:center;padding:8vh 16px 16px;overflow:auto}
.av-scrim.on{display:flex}
.av-dlg{width:min(520px,100%);background:var(--p1);border:1px solid var(--bd2);border-radius:20px;box-shadow:var(--shadow-lg)}
.av-dh{display:flex;align-items:center;gap:10px;padding:18px 20px;border-bottom:1px solid var(--bd)}.av-dh b{flex:1;font:700 17px var(--nc-font)}
.av-x{width:34px;height:34px;border-radius:50%;border:0;background:var(--p2);color:var(--dim);cursor:pointer;font-size:16px}
.av-db{padding:18px 20px 22px;display:flex;flex-direction:column;gap:14px}
.av-p{color:var(--dim);font-size:13.5px;line-height:1.55;margin:0}
.av-step{display:grid;grid-template-columns:24px 1fr;gap:12px;align-items:start;font-size:14px;line-height:1.5}
.av-step>b{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;background:var(--p2);font:700 11.5px var(--nc-font);color:var(--dim)}
.av-step.done>b{background:var(--gt);color:var(--g)}
.av-step a{color:var(--b);font-weight:600;text-decoration:none}
.av-in2{display:flex;gap:6px;margin-top:8px}.av-in2 input{flex:1;min-width:0;background:var(--p2);border:1px solid var(--bd);color:var(--tx);border-radius:10px;padding:9px 11px;font:500 13.5px var(--nc-font)}
.av-row{display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:14px;padding:12px 0;border-top:1px solid var(--bd)}
.av-row:first-child{border-top:0;padding-top:0}.av-row span{color:var(--dim)}
.av-sw{position:relative;width:42px;height:25px;flex:none}.av-sw input{opacity:0;width:0;height:0}
.av-sw i{position:absolute;inset:0;border-radius:99px;background:var(--p3);border:1px solid var(--bd2);cursor:pointer}
.av-sw i::after{content:"";position:absolute;left:3px;top:3px;width:17px;height:17px;border-radius:50%;background:var(--dim);transition:.15s}
.av-sw input:checked+i{background:var(--g);border-color:var(--g)}.av-sw input:checked+i::after{left:20px;background:#fff}
.av-pin{font:700 30px var(--nc-mono,monospace);letter-spacing:.24em}
.av-addr{word-break:break-all;font:600 13px var(--nc-mono,monospace);background:var(--p2);border-radius:10px;padding:9px 12px;display:flex;justify-content:space-between;gap:10px;align-items:center;margin-top:8px}
.av-addr small{font:600 11px var(--nc-font);color:var(--dim);white-space:nowrap}
.av-btns{display:flex;gap:8px;flex-wrap:wrap}.av-btns .nc-btn{padding:8px 14px;font-size:13px}
.av-msg{font-size:13px;color:var(--dim);min-height:18px}
.av-kbd{font:600 12px var(--nc-mono,monospace);padding:1px 6px;border-radius:6px;border:1px solid var(--bd2);background:var(--p2)}
</style></head><body><!--NC:NAV-->
<main class="nc-page"><div class="av">
  <section class="av-hero">
    <div class="av-copy">
      <div class="av-badge"><i id="stDot"></i><span id="st">Checking</span></div>
      <h1>Northcharts Advisor</h1>
      <p class="av-lede">Your desk keeps working when you step away. Briefs before each session, alerts when your levels hit, and trade ideas sized for every prop account. You approve, you place the trade.</p>
      <div class="av-acts" id="acts"><button class="nc-btn pri" disabled>Checking</button></div>
      <div class="av-small">On your computer, your phone and Telegram. One Advisor, one conversation.</div>
    </div>
    <div class="av-shot" aria-hidden="true"><div class="av-phone"><div class="av-scr">
      <div class="av-sb"><span>9:41</span><span>●●●</span></div>
      <div class="av-ah"><div class="mk"><svg viewBox="0 0 64 64"><g fill="none" stroke="#e4c04a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 52.5 L12.5 26.5 L42.5 48.5 L42.5 13.5"/><path d="M33.5 20.5 L42.5 11.5 L51.5 20.5"/></g></svg></div>
        <div><b>Advisor</b><span><i></i>Gold short bias · $313 a trade</span></div></div>
      <div class="av-th">
        <div><div class="av-lb">Morning brief · 07:30</div><div class="av-tx">Gold is trending down on every timeframe. Shorts only today, at half size. London opens at 10:00.</div></div>
        <div class="av-pr"><div class="t"><em>SHORT</em>XAUUSD<small>Grade A</small></div>
          <div class="l"><div><span>Entry</span>3,660</div><div><span>Stop</span>3,688</div><div><span>Target</span>3,602</div></div>
          <div class="b"><span>Approve</span><span>Dismiss</span></div></div>
        <div><div class="av-q">Can I trade today?</div><div class="av-tx">Yes, after the London open. Wait for the pullback to 3,660 and size it at 0.11 lots per account<span class="av-car"></span></div></div>
      </div>
      <div class="av-in">Ask your Advisor</div>
    </div></div></div>
  </section>

  <section class="av-feats">
    <div><div class="av-fi"><svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h10M4 18h7"/></svg></div><h3>Briefs before every session</h3><p>The morning, London and New York checks arrive on time: bias, the levels that matter and what to skip.</p></div>
    <div><div class="av-fi"><svg viewBox="0 0 24 24"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 20a2 2 0 0 0 4 0"/></svg></div><h3>Alerts on your levels</h3><p>Tell it "watch gold above 3,700" and it messages you the moment price gets there, and when a new setup appears.</p></div>
    <div><div class="av-fi"><svg viewBox="0 0 24 24"><path d="M12 3v18M17 7.5c0-1.9-2.2-3-5-3s-5 1.1-5 3 2.2 2.6 5 3 5 1.1 5 3-2.2 3-5 3-5-1.1-5-3"/></svg></div><h3>Ideas sized for your accounts</h3><p>Every proposal comes with lots per account under each firm's loss rules. Approve it with a tap, then place it yourself.</p></div>
  </section>

  <h2 class="av-h">Use it anywhere</h2>
  <p class="av-hs">Set it up once. The same Advisor follows you to every screen.</p>
  <section class="av-ways">
    <div class="av-w"><div class="av-wt"><div class="av-wi"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg></div><span class="av-st" id="pcSt"><i></i>Checking</span></div>
      <h3>On your computer</h3><p>Its own window on your taskbar, with notifications that pop up even when the window is closed.</p><div class="av-wa" id="pcAct"></div></div>
    <div class="av-w"><div class="av-wt"><div class="av-wi"><svg viewBox="0 0 24 24"><rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/></svg></div><span class="av-st" id="phSt"><i></i>Checking</span></div>
      <h3>On your phone</h3><p>The same app on your home screen. Ask questions and approve ideas from wherever you are.</p><div class="av-wa" id="phAct"></div></div>
    <div class="av-w"><div class="av-wt"><div class="av-wi"><svg viewBox="0 0 24 24"><path d="M21 4L3 11l6 2 2 6 3-4 5 4z"/><path d="M9 13l8-6"/></svg></div><span class="av-st" id="tgSt"><i></i>Checking</span></div>
      <h3>In Telegram</h3><p>Briefs and alerts in your chats. Reply to ask a question, or approve a proposal with one tap.</p><div class="av-wa" id="tgAct"></div></div>
  </section>
  <p class="av-foot"><svg viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6z"/></svg>The Advisor never places orders. It suggests, you decide, and you trade by hand. Research, not financial advice.</p>
</div></main>
<div class="av-scrim" id="dlg" role="dialog" aria-modal="true" aria-labelledby="dT"><div class="av-dlg"><div class="av-dh"><b id="dT"></b><button class="av-x" id="dX" aria-label="Close">✕</button></div><div class="av-db" id="dB"></div></div></div>
<script>
(function(){
function J(u,b){return fetch(u,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}).then(function(r){return r.json()})}
function $(i){return document.getElementById(i)}
function esc(x){return String(x==null?'':x).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function stat(id,on,txt){var e=$(id);e.className='av-st'+(on?' g':'');e.innerHTML='<i></i>'+esc(txt)}
function badge(on,txt){$('stDot').className=on?'g':'';$('st').textContent=txt}
function step(n,done,html){return '<div class="av-step'+(done?' done':'')+'"><b>'+(done?'✓':n)+'</b><div>'+html+'</div></div>'}
function sw(id,on,label,sub){return '<div class="av-row"><div>'+label+(sub?'<br><span style="font-size:12.5px">'+sub+'</span>':'')+'</div><label class="av-sw"><input type="checkbox" id="'+id+'"'+(on?' checked':'')+'><i></i></label></div>'}
function msg(t){var e=$('dMsg');if(e)e.textContent=t}
function save(c){return J('/api/advisor/config',c)}
var S={},url='/advisor/app',DLG=null,CLOUD=false;
function openApp(){window.open(url,'northcharts-advisor','width=480,height=880')}
function dlg(name){DLG=name;$('dlg').classList.add('on');draw()}
function close(){DLG=null;$('dlg').classList.remove('on')}
$('dX').onclick=close;$('dlg').onclick=function(e){if(e.target.id==='dlg')close()};
document.addEventListener('keydown',function(e){if(e.key==='Escape'&&DLG)close()});
function btn(id,label,pri){return '<button class="nc-btn'+(pri?' pri':'')+'" id="'+id+'">'+label+'</button>'}
function draw(){if(!DLG)return;var d=S,c=d.config||{},ch=c.channels||{},tg=ch.telegram||{},st=d.status||{},b=$('dB');
  if(DLG==='pc'&&!CLOUD){$('dT').textContent='Advisor on this computer';
    b.innerHTML='<div><div class="av-row"><span>Writes answers with</span><b>'+(st.brain==='claude'?'Claude':'The desk team')+'</b></div>'+
      sw('pcWin',ch.windows,'Windows notifications','Pop-ups even with the window closed')+'</div>'+
      (st.brain==='claude'?'':'<p class="av-p">To have Claude write your briefs and answers, sign in to Claude Code on this computer once: open PowerShell, type <span class="av-kbd">claude</span>, then <span class="av-kbd">/login</span>. Then press Check Claude.</p>')+
      '<div class="av-btns">'+btn('pcTest','Send a test')+btn('pcBrain','Check Claude')+'<a class="nc-btn" href="/advisor/install.cmd">Download installer</a></div><div class="av-msg" id="dMsg"></div>';
    $('pcWin').onchange=function(){d.config.channels.windows=this.checked;save(d.config).then(function(){msg('Saved')})};
    $('pcTest').onclick=function(){J('/api/advisor/test',{}).then(function(r){msg(r.ok?'Sent. Look for the notification.':(r.error||'Not sent'))})};
    $('pcBrain').onclick=function(){msg('Checking Claude Code. This takes a few seconds.');J('/api/advisor/brain',{}).then(function(){setTimeout(load,9000)})}}
  else if(DLG==='pc'){$('dT').textContent='Install on your computer';
    b.innerHTML=step(1,false,'Open the Advisor. It opens in its own window.')+step(2,false,'In Chrome or Edge, choose <b>Install</b> in the address bar. It stays on your taskbar and desktop.')+
      '<div class="av-btns">'+btn('pcOpen','Open the Advisor',true)+btn('pcTest','Send a test')+'</div><div class="av-msg" id="dMsg"></div>';
    $('pcOpen').onclick=openApp;$('pcTest').onclick=function(){J('/api/advisor/test',{}).then(function(r){msg(r.ok?'Sent. It appears in the Advisor within a minute.':(r.error||'Not sent'))})}}
  else if(DLG==='ph'&&!CLOUD){var p=d.phone||{};$('dT').textContent='Advisor on your phone';
    var urls=(p.ips||[]).map(function(x){return '<div class="av-addr">http://'+esc(x.ip)+':'+p.port+'<small>'+esc(x.kind)+'</small></div>'}).join('')||'<p class="av-p">No Wi-Fi or Tailscale address found on this computer.</p>';
    b.innerHTML='<div>'+sw('phOn',p.on,'Allow my phone','Works on your Wi-Fi, or anywhere with Tailscale')+'</div>'+(p.on?
      step(1,false,'Let phones through Windows Firewall. This asks for your approval once.<div class="av-btns" style="margin-top:8px">'+btn('phFw','Allow on my network')+'</div>')+
      step(2,false,'On your phone, open:'+urls)+
      step(3,false,'Enter this PIN, then choose <b>Add to Home Screen</b>.<div class="av-pin">'+esc(p.pin)+'</div><div class="av-btns">'+btn('phPin','New PIN')+'</div>')
      :'<p class="av-p">Switch this on to get a PIN and the address to open on your phone.</p>')+'<div class="av-msg" id="dMsg"></div>';
    $('phOn').onchange=function(){J('/api/advisor/phone',{on:this.checked}).then(load)};
    if($('phPin'))$('phPin').onclick=function(){if(confirm('Make a new PIN? Phones already paired will need it.'))J('/api/advisor/phone',{new_pin:true}).then(load)};
    if($('phFw'))$('phFw').onclick=function(){J('/api/advisor/firewall',{}).then(function(r){msg(r.ok?'Approve the Windows prompt to finish.':(r.error||'Could not start'))})}}
  else if(DLG==='ph'){var app=location.origin+'/advisor/app';$('dT').textContent='Get it on your phone';
    b.innerHTML=step(1,false,'On your phone, open this address:<div class="av-addr">'+esc(app)+btn('phCopy','Copy')+'</div>')+step(2,false,'Sign in with this account.')+
      step(3,false,'iPhone: Share, then <b>Add to Home Screen</b>. Android: the menu, then <b>Install app</b>.')+
      (tg.chat_id?'<div class="av-btns">'+btn('phTg','Send the link to my Telegram')+'</div>':'')+'<div class="av-msg" id="dMsg"></div>';
    $('phCopy').onclick=function(){(navigator.clipboard?navigator.clipboard.writeText(app):Promise.reject()).then(function(){msg('Copied')},function(){msg(app)})};
    if($('phTg'))$('phTg').onclick=function(){J('/api/advisor/send_link',{}).then(function(r){msg(r.ok?'Sent to your Telegram.':(r.error||'Not sent'))})}}
  else if(DLG==='tg'&&!CLOUD){var tok=(d.secrets||{}).telegram;$('dT').textContent='Connect Telegram';
    b.innerHTML=step(1,tok,'In Telegram, open <a href="https://t.me/BotFather" target="_blank" rel="noopener">@BotFather</a>, send <b>/newbot</b> and copy the token it gives you.')+
      step(2,tok,tok?'Token saved.':'Paste the token here:<div class="av-in2"><input id="tgTok" type="password" placeholder="123456:ABC…" autocomplete="off">'+btn('tgSave','Save')+'</div>')+
      step(3,!!tg.chat_id,tg.chat_id?'Linked'+(tg.name?' to '+esc(tg.name):'')+'.':'Send your new bot any message, then:<div class="av-btns" style="margin-top:8px"><button class="nc-btn" id="tgFind"'+(tok?'':' disabled')+'>Link my chat</button></div>')+
      (tg.chat_id?'<div>'+sw('tgOn',tg.on,'Send briefs and alerts to Telegram')+'</div>':'')+'<div class="av-msg" id="dMsg"></div>';
    if($('tgSave'))$('tgSave').onclick=function(){var v=$('tgTok').value.trim();if(!v)return msg('Paste the token first');J('/api/advisor/secret',{telegram_token:v}).then(load)};
    if($('tgFind'))$('tgFind').onclick=function(){msg('Looking for your message…');J('/api/advisor/telegram_find',{}).then(function(r){msg(r.ok?'Linked. Check Telegram for a hello.':(r.error||'Not found'));if(r.ok)load()})};
    if($('tgOn'))$('tgOn').onchange=function(){d.config.channels.telegram.on=this.checked;save(d.config).then(load)}}
  else if(DLG==='tg'){$('dT').textContent='Telegram';
    b.innerHTML='<div><div class="av-row"><span>Chat</span><b>Linked'+(tg.name?' to '+esc(tg.name):'')+'</b></div>'+sw('tgOn',tg.on,'Send briefs and alerts to Telegram')+'</div>'+
      '<div class="av-btns">'+btn('tgLink','Link a different chat')+'</div><div class="av-msg" id="dMsg"></div>';
    $('tgOn').onchange=function(){d.config.channels.telegram.on=this.checked;save(d.config).then(load)};$('tgLink').onclick=tgConnect}}
function tgConnect(){J('/api/advisor/telegram_link',{}).then(function(r){if(r.url){window.open(r.url,'_blank');badge(true,'Press Start in Telegram to finish linking');setTimeout(load,15000);setTimeout(load,40000)}else alert(r.error||'Telegram is not available yet')})}
function acts(id,html){$(id).innerHTML=html}
function load(){J('/api/advisor/state').then(function(d){if(d&&d.ok===false&&!d.config)return preview();S=d;CLOUD=d.mode==='cloud';
  var c=d.config||{},tg=((c.channels||{}).telegram)||{},st=d.status||{};
  if(CLOUD){url='/advisor/app';badge(true,'Always on. Works with this site closed.');
    $('acts').innerHTML=btn('open','Open the Advisor',true)+btn('getPh','Get it on your phone');
    stat('pcSt',true,'Ready');acts('pcAct',btn('pcO','Open',true)+btn('pcI','How to install'));
    stat('phSt',true,'Ready');acts('phAct',btn('phG','Get the link',true));
    if(!d.telegram_bot){stat('tgSt',false,'Coming soon');acts('tgAct','<button class="nc-btn" disabled>Coming soon</button>')}
    else if(tg.chat_id){stat('tgSt',!!tg.on,tg.on?'Connected':'Paused');acts('tgAct',btn('tgS','Settings'))}
    else{stat('tgSt',false,'Not connected');acts('tgAct',btn('tgC','Connect Telegram',true))}}
  else{var on=st.running;url='http://localhost:'+(c.app_port||8897)+'/';
    badge(on,on?'Running on this computer':'Not installed on this computer yet');
    $('acts').innerHTML=on?btn('open','Open the Advisor',true)+btn('getPh','Get it on your phone'):btn('inst','Install on this computer',true)+'<a class="nc-btn" href="/advisor/install.cmd">Download installer</a>';
    stat('pcSt',on,on?'Running':'Not installed');acts('pcAct',on?btn('pcO','Open',true)+btn('pcS','Settings'):btn('inst2','Install',true));
    var p=d.phone||{};stat('phSt',!!p.on,p.on?'On':'Not set up');acts('phAct',on?btn('phG',p.on?'Settings':'Set up',!p.on):'<button class="nc-btn" disabled>Install first</button>');
    stat('tgSt',!!(tg.chat_id&&tg.on),tg.chat_id?(tg.on?'Connected':'Paused'):'Not set up');acts('tgAct',on?btn('tgS',tg.chat_id?'Settings':'Set up',!tg.chat_id):'<button class="nc-btn" disabled>Install first</button>')}
  [['open',openApp],['pcO',openApp],['getPh',function(){dlg('ph')}],['pcI',function(){dlg('pc')}],['pcS',function(){dlg('pc')}],['phG',function(){dlg('ph')}],['tgS',function(){dlg('tg')}],['tgC',tgConnect],
   ['inst',function(){install(this)}],['inst2',function(){install(this)}]].forEach(function(x){var e=$(x[0]);if(e)e.onclick=x[1]});
  draw()}).catch(preview)}
function install(b){b.disabled=true;b.textContent='Installing';J('/api/advisor/install',{}).then(function(r){badge(!!r.ok,r.ok?'Installed. Starting the Advisor':(r.error||'Could not install here. Use the installer.'));setTimeout(load,8000)})}
function preview(){badge(false,'Private preview');$('acts').innerHTML='<a class="nc-btn pri" href="/pricing">See what is included</a>';
  ['pc','ph','tg'].forEach(function(k){stat(k+'St',false,'Coming soon');acts(k+'Act','')})}
load();
})();
</script></body></html>"""
