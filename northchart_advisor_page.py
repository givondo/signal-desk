"""Advisor on the desk site: where you get the Northcharts Advisor app. The Advisor itself is a
separate app (northcharts_advisor_app.py) that runs on your computer and your phone."""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Advisor · Northcharts</title><!--NC:HEAD-->
<style>
.ga{max-width:980px;margin:0 auto}
.ga-hero{display:flex;gap:var(--s5);align-items:center;padding:var(--s6) var(--s5);border:1px solid var(--bd);border-radius:22px;background:radial-gradient(120% 140% at 0% 0%,rgba(228,192,74,.10),transparent 55%),var(--p1);flex-wrap:wrap}
.ga-icon{width:104px;height:104px;border-radius:26px;background:#0b0d10;display:grid;place-items:center;box-shadow:inset 0 0 0 1px rgba(255,255,255,.08),0 18px 40px rgba(0,0,0,.35);flex:none}
.ga-icon svg{width:66px;height:66px}
.ga-hero .t{flex:1;min-width:260px}
.ga-hero h1{font:800 30px/1.1 var(--nc-font);letter-spacing:-.03em;margin:0 0 8px}
.ga-hero p{color:var(--dim);font-size:15px;line-height:1.55;margin:0 0 16px;max-width:560px}
.ga-st{display:inline-flex;align-items:center;gap:8px;font:600 13px var(--nc-font);color:var(--dim);margin-bottom:14px}
.ga-st i{width:8px;height:8px;border-radius:50%;background:var(--dim2)}.ga-st i.g{background:var(--g);box-shadow:0 0 0 3px var(--gt)}
.ga-acts{display:flex;gap:10px;flex-wrap:wrap}
.ga-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:var(--s4);margin-top:var(--s4)}
.ga-card{border:1px solid var(--bd);border-radius:var(--r-lg);background:var(--p1);padding:var(--s5)}
.ga-card h2{font:700 16px var(--nc-font);margin:0 0 6px}.ga-card p{color:var(--dim);font-size:13.5px;line-height:1.55;margin:0 0 10px}
.ga-card ol{margin:0;padding-left:18px;color:var(--dim);font-size:13px;line-height:1.7}
.ga-feat{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:1px;background:var(--bd);border:1px solid var(--bd);border-radius:var(--r-lg);overflow:hidden;margin-top:var(--s4)}
.ga-feat div{background:var(--p1);padding:var(--s4)}.ga-feat b{display:block;font-size:14px;margin-bottom:4px}.ga-feat span{color:var(--dim);font-size:12.5px;line-height:1.5}
</style></head><body><!--NC:NAV-->
<main class="nc-page"><div class="ga">
  <section class="ga-hero">
    <div class="ga-icon"><svg viewBox="0 0 64 64"><g fill="none" stroke="#e4c04a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 52.5 L12.5 26.5 L42.5 48.5 L42.5 13.5"/><path d="M33.5 20.5 L42.5 11.5 L51.5 20.5"/></g></svg></div>
    <div class="t"><h1>Northcharts Advisor</h1>
      <p>Your trading advisor in an app of its own. Text it like a person on your computer or your phone. It works all day with this site closed: briefs before each session, alerts when something you care about moves, and sized ideas for your accounts that you approve.</p>
      <div class="ga-st" id="st"><i></i>Checking this computer…</div>
      <div class="ga-acts" id="acts"></div></div>
  </section>
  <div class="ga-feat">
    <div><b>Talks like a head trader</b><span>Ask "can I trade gold today?" and get the decision first, then the reasons. Voice works too.</span></div>
    <div><b>Works while you are away</b><span>Six routines a day, from the morning brief to the evening review, on your schedule.</span></div>
    <div><b>Ideas you approve</b><span>Entry, stop, targets and lots for each account. Approve and it watches the entry for you.</span></div>
    <div><b>Remembers your rules</b><span>Risk limits, accounts and the regime rules, plus anything you tell it to remember.</span></div>
  </div>
  <div class="ga-grid">
    <div class="ga-card"><h2>On this computer</h2><p>Installs for your Windows account and starts when you sign in. It opens in its own window from the desktop or the Start menu.</p>
      <ol><li>Press Install on this PC, or run the downloaded installer.</li><li>Open Northcharts Advisor from the desktop.</li><li>In Chrome, use Install app in the address bar to pin it to the taskbar.</li></ol></div>
    <div class="ga-card"><h2>On your phone: Telegram</h2><p>Text your Advisor from anywhere and tap Approve on proposals. Works without opening anything on the computer.</p>
      <ol><li>In the Advisor, open Settings, then Channels.</li><li>Create a bot with @BotFather and paste its token.</li><li>Message your bot, then press Link my chat.</li></ol></div>
    <div class="ga-card"><h2>On your phone: the app</h2><p>The same app on your phone's home screen, over your Wi-Fi at home, or anywhere with Tailscale.</p>
      <ol><li>In the Advisor, open Settings, then Phone, and switch it on.</li><li>Open the address it shows on your phone and enter the PIN.</li><li>Use Add to Home Screen.</li></ol></div>
  </div>
</div></main>
<script>
(function(){
function J(u,b){return fetch(u,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}).then(function(r){return r.json()})}
var st=document.getElementById('st'),acts=document.getElementById('acts');
function load(){J('/api/advisor/state').then(function(d){var on=d.status&&d.status.running,port=(d.config&&d.config.app_port)||8897;
  var url='http://localhost:'+port+'/';
  st.innerHTML='<i class="'+(on?'g':'')+'"></i>'+(on?'Installed and running on this computer':'Not installed on this computer yet');
  acts.innerHTML=on?'<button class="nc-btn pri" id="open">Open the Advisor</button><a class="nc-btn" href="/advisor/install.cmd">Download installer</a>':
    '<button class="nc-btn pri" id="inst">Install on this PC</button><a class="nc-btn" href="/advisor/install.cmd">Download installer</a>';
  var o=document.getElementById('open');if(o)o.onclick=function(){window.open(url,'northcharts-advisor','width=460,height=860')};
  var i=document.getElementById('inst');if(i)i.onclick=function(){i.disabled=true;i.textContent='Installing…';J('/api/advisor/install',{}).then(function(r){
    st.innerHTML='<i></i>'+(r.ok?'Installed. Starting the Advisor…':(r.error||'Could not install here. Use the installer.'));setTimeout(load,8000)})}
}).catch(function(){st.textContent='Could not check this computer.'})}
load();
})();
</script></body></html>"""
