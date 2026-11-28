"""Advisor: the always-on agent's home. Inbox (briefs, alerts, proposals to approve), routines,
watches, memory and channels. Markup and script only; data comes from /api/advisor/*."""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Advisor · Northcharts</title><!--NC:HEAD-->
<style>
.av-top{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:var(--s4)}
.av-stat{display:flex;align-items:center;gap:var(--s4);padding:var(--s4) var(--s5);border:1px solid var(--bd);border-radius:var(--r-lg);background:var(--p1);margin-bottom:var(--s4);flex-wrap:wrap}
.av-orb{width:46px;height:46px;border-radius:14px;flex:none;display:grid;place-items:center;background:#0b0d10;box-shadow:inset 0 0 0 1px rgba(255,255,255,.08)}
.av-orb svg{width:28px;height:28px}
.av-stat .t{flex:1;min-width:220px}.av-stat .t b{display:block;font:700 var(--fs-md) var(--nc-font)}.av-stat .t span{color:var(--dim);font-size:var(--fs-sm)}
.av-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;vertical-align:1px;background:var(--dim2)}
.av-dot.g{background:var(--g);box-shadow:0 0 0 3px var(--gt)}.av-dot.a{background:var(--a)}.av-dot.r{background:var(--r)}
.av-next{display:flex;gap:6px;flex-wrap:wrap}
.av-seg{display:inline-flex;gap:2px;padding:3px;border-radius:10px;background:var(--p2);border:1px solid var(--bd);margin-bottom:var(--s4);overflow-x:auto;max-width:100%}
.av-seg button{border:0;background:none;color:var(--dim);font:600 13px var(--nc-font);padding:7px 14px;border-radius:7px;cursor:pointer;white-space:nowrap}
.av-seg button.on{background:var(--p1);color:var(--tx);box-shadow:0 1px 2px rgba(0,0,0,.25)}
.av-seg .n{margin-left:6px;font-size:11px;padding:1px 6px;border-radius:8px;background:var(--b);color:#fff}
.av-filters{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:var(--s3)}
.av-chip{border:1px solid var(--bd);background:var(--p2);color:var(--dim);font:600 12px var(--nc-font);padding:5px 11px;border-radius:99px;cursor:pointer}
.av-chip.on{color:var(--tx);border-color:var(--bd2);background:var(--p3)}
.av-list{display:grid;gap:var(--s3)}
.av-item{border:1px solid var(--bd);background:var(--p1);border-radius:var(--r-lg);padding:var(--s4) var(--s5);position:relative}
.av-item.unread::before{content:"";position:absolute;left:-1px;top:16px;bottom:16px;width:3px;border-radius:3px;background:var(--b)}
.av-item.proposal{border-color:rgba(228,192,74,.35)}
.av-ih{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.av-ih h3{margin:0;font:700 var(--fs-md) var(--nc-font);flex:1;min-width:180px}
.av-ih small{color:var(--dim);font-size:12px}
.av-body{white-space:pre-wrap;line-height:1.55;font-size:var(--fs-sm);color:var(--tx)}
.av-body.clip{max-height:9.5em;overflow:hidden;-webkit-mask-image:linear-gradient(#000 70%,transparent)}
.av-more{background:none;border:0;color:var(--b);font:600 12px var(--nc-font);cursor:pointer;padding:6px 0 0}
.av-levels{display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:1px;background:var(--bd);border:1px solid var(--bd);border-radius:12px;overflow:hidden;margin:var(--s3) 0}
.av-levels div{background:var(--p2);padding:9px 12px}.av-levels span{display:block;color:var(--dim);font-size:11px;text-transform:uppercase;letter-spacing:.05em}
.av-levels b{font:700 15px var(--nc-mono)}
.av-sizes{width:100%;border-collapse:collapse;font-size:13px;margin-bottom:var(--s3)}
.av-sizes td,.av-sizes th{padding:7px 8px;border-top:1px solid var(--bd);text-align:left}.av-sizes th{color:var(--dim);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.05em;border-top:0}
.av-sizes td.n{font-family:var(--nc-mono);text-align:right}.av-sizes th.n{text-align:right}
.av-acts{display:flex;gap:8px;flex-wrap:wrap;margin-top:var(--s3)}
.av-empty{text-align:center;color:var(--dim);padding:48px 16px;border:1px dashed var(--bd2);border-radius:var(--r-lg)}
.av-row{display:flex;align-items:center;gap:var(--s3);padding:14px 0;border-top:1px solid var(--bd);flex-wrap:wrap}
.av-row:first-child{border-top:0}
.av-row .t{flex:1;min-width:200px}.av-row .t b{display:block;font-weight:600}.av-row .t span{color:var(--dim);font-size:12.5px}
.av-sw{position:relative;width:40px;height:24px;flex:none}
.av-sw input{opacity:0;width:0;height:0}.av-sw i{position:absolute;inset:0;border-radius:99px;background:var(--p3);border:1px solid var(--bd2);cursor:pointer;transition:.15s}
.av-sw i::after{content:"";position:absolute;left:3px;top:3px;width:16px;height:16px;border-radius:50%;background:var(--dim);transition:.15s}
.av-sw input:checked+i{background:var(--g);border-color:var(--g)}.av-sw input:checked+i::after{left:19px;background:#fff}
.av-in{background:var(--p2);border:1px solid var(--bd);color:var(--tx);border-radius:9px;padding:8px 10px;font:500 13px var(--nc-font);min-width:0}
.av-in:focus{outline:none;border-color:var(--b)}
.av-days{display:flex;gap:3px}.av-days button{width:30px;height:28px;border-radius:7px;border:1px solid var(--bd);background:var(--p2);color:var(--dim);font:600 11px var(--nc-font);cursor:pointer}
.av-days button.on{background:var(--p3);color:var(--tx);border-color:var(--bd2)}
.av-add{display:flex;gap:8px;flex-wrap:wrap;align-items:center;padding-top:var(--s3);border-top:1px solid var(--bd);margin-top:var(--s2)}
.av-mem textarea{width:100%;min-height:200px;resize:vertical;line-height:1.55;font:500 13px var(--nc-font)}
.av-h2{font:700 var(--fs-md) var(--nc-font);margin:0 0 4px}
.av-sub{color:var(--dim);font-size:13px;margin:0 0 var(--s3);line-height:1.5}
.av-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:var(--s4)}
.av-steps{margin:6px 0 0;padding-left:18px;color:var(--dim);font-size:13px;line-height:1.6}
.av-toast{position:fixed;left:50%;bottom:90px;transform:translateX(-50%);background:var(--tx);color:var(--p1);padding:10px 16px;border-radius:10px;font:600 13px var(--nc-font);opacity:0;transition:.2s;pointer-events:none;z-index:60}
.av-toast.on{opacity:1}
</style></head><body><!--NC:NAV-->
<main class="nc-page">
  <div class="av-top"><div><h1 class="nc-h1">Advisor</h1>
    <p class="nc-lede">Your always-on trading advisor. It runs on this computer with the app closed, writes the briefs, watches the market for you and sizes ideas for your five accounts. It never places orders.</p></div>
    <div style="display:flex;gap:8px;flex-wrap:wrap"><a class="nc-btn" href="/#agents">Ask the desk team</a><button class="nc-btn pri" id="runBrief">Brief me now</button></div></div>

  <div class="av-stat" id="stat"><div class="av-orb" id="orb"></div><div class="t"><b id="stTitle">Checking the Advisor…</b><span id="stSub"></span></div><div class="av-next" id="next"></div><div id="stAct"></div></div>

  <div class="av-seg" role="tablist">
    <button data-tab="inbox" class="on">Inbox<span class="n" id="unread" hidden></span></button>
    <button data-tab="routines">Routines</button><button data-tab="watches">Watches</button>
    <button data-tab="memory">Memory</button><button data-tab="channels">Channels</button>
  </div>

  <section data-pane="inbox">
    <div class="av-filters" id="filters"></div>
    <div class="av-list" id="list"></div>
  </section>

  <section data-pane="routines" hidden><div class="nc-card"><h2 class="av-h2">Routines</h2>
    <p class="av-sub">Scheduled work, in Nairobi time. Briefs land in the inbox and reach you on the channels you switched on. A routine missed while the computer was off runs if it is less than three hours late.</p>
    <div id="routines"></div></div></section>

  <section data-pane="watches" hidden><div class="nc-card"><h2 class="av-h2">Watches</h2>
    <p class="av-sub">Checked every minute while the Advisor runs. Price watches fire once, then reset when price moves back.</p>
    <div id="watches"></div>
    <div class="av-add"><select class="av-in" id="wType"></select><input class="av-in" id="wSym" placeholder="Symbol, e.g. XAUUSD" style="width:150px"><input class="av-in" id="wVal" placeholder="Level" style="width:110px"><button class="nc-btn" id="wAdd">Add watch</button></div>
    </div></section>

  <section data-pane="memory" hidden><div class="av-grid">
    <div class="nc-card av-mem"><h2 class="av-h2">Your rules</h2><p class="av-sub">One rule per line. The Advisor reads these before every brief and proposal, and will not suggest anything that breaks them.</p>
      <textarea class="av-in" id="rules"></textarea></div>
    <div class="nc-card av-mem"><h2 class="av-h2">Notes for the Advisor</h2><p class="av-sub">Context that changes week to week: news you are watching, accounts in a phase, setups you are working on.</p>
      <textarea class="av-in" id="notes" placeholder="For example: FundingPips 1 is in phase 2, so trade it at half size this week."></textarea></div>
    <div class="nc-card"><h2 class="av-h2">Proposals</h2><p class="av-sub">Sized ideas from the desk's live calls, checked against the gold regime and your risk room.</p>
      <div class="av-row"><div class="t"><b>Make proposals</b><span>At the morning, London and New York checks</span></div><label class="av-sw"><input type="checkbox" id="pOn"><i></i></label></div>
      <div class="av-row"><div class="t"><b>Lowest grade</b><span>Ideas below this grade are left out</span></div><select class="av-in" id="pGrade"><option>A+</option><option>A</option><option>B</option></select></div>
      <div class="av-row"><div class="t"><b>Valid for</b><span>Hours before an idea expires</span></div><select class="av-in" id="pHours"><option>1</option><option>2</option><option>3</option><option>4</option><option>6</option></select></div></div>
  </div><div style="margin-top:var(--s4)"><button class="nc-btn pri" id="saveMem">Save memory</button></div></section>

  <section data-pane="channels" hidden><div class="av-grid">
    <div class="nc-card"><h2 class="av-h2">Brain</h2><p class="av-sub" id="brainSub"></p>
      <ol class="av-steps" id="brainSteps" hidden><li>Open Windows Terminal or PowerShell.</li><li>Type <span class="nc-kbd">claude</span> and press Enter.</li><li>Type <span class="nc-kbd">/login</span> and sign in with your Claude account in the browser.</li><li>Come back here and press Check again.</li></ol>
      <div class="av-acts"><button class="nc-btn" id="brainCheck">Check again</button></div></div>
    <div class="nc-card"><h2 class="av-h2">Windows notifications</h2><p class="av-sub">Pop-ups on this computer for alerts, briefs and proposals, even with the app closed. Click one to open the Advisor.</p>
      <div class="av-row"><div class="t"><b>Show notifications</b></div><label class="av-sw"><input type="checkbox" id="cWin"><i></i></label></div>
      <div class="av-acts"><button class="nc-btn" data-test>Send a test</button></div></div>
    <div class="nc-card"><h2 class="av-h2">Telegram</h2><p class="av-sub">Alerts and briefs on your phone.</p>
      <ol class="av-steps"><li>In Telegram, message <b>@BotFather</b>, send <span class="nc-kbd">/newbot</span> and copy the token it gives you.</li><li>Paste the token below and save.</li><li>Send any message to your new bot, then press Find my chat.</li></ol>
      <div class="av-add" style="border:0"><input class="av-in" id="tgTok" type="password" placeholder="Bot token" style="flex:1;min-width:200px"><button class="nc-btn" id="tgSave">Save token</button></div>
      <div class="av-row"><div class="t"><b>Chat</b><span id="tgChat">Not linked yet</span></div><button class="nc-btn" id="tgFind">Find my chat</button></div>
      <div class="av-row"><div class="t"><b>Send to Telegram</b></div><label class="av-sw"><input type="checkbox" id="cTg"><i></i></label></div></div>
    <div class="nc-card"><h2 class="av-h2">Gmail drafts</h2><p class="av-sub">Each brief saved as a draft in your Gmail. Drafts only: nothing is ever sent.</p>
      <ol class="av-steps"><li>Turn on 2-Step Verification for your Google account if it is off.</li><li>Create an app password at myaccount.google.com/apppasswords (name it Northcharts).</li><li>Enter your Gmail address and the 16-letter app password below.</li></ol>
      <div class="av-add" style="border:0"><input class="av-in" id="emAddr" placeholder="Gmail address" style="flex:1;min-width:180px"><input class="av-in" id="emPw" type="password" placeholder="App password" style="width:170px"><button class="nc-btn" id="emSave">Save</button></div>
      <div class="av-row"><div class="t"><b>Save briefs as drafts</b></div><label class="av-sw"><input type="checkbox" id="cEm"><i></i></label></div></div>
  </div></section>
</main>
<div class="av-toast" id="toast"></div>
<script>
(function(){
var MARK='<svg viewBox="0 0 64 64"><g fill="none" stroke="#e4c04a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"><path d="M12.5 52.5 L12.5 26.5 L42.5 48.5 L42.5 13.5"/><path d="M33.5 20.5 L42.5 11.5 L51.5 20.5"/></g></svg>';
document.getElementById('orb').innerHTML=MARK;
var S={cfg:null,st:null,items:[],filter:'all',meta:null,sec:{}};
var $=function(id){return document.getElementById(id)};
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function toast(t){var e=$('toast');e.textContent=t;e.classList.add('on');clearTimeout(e._t);e._t=setTimeout(function(){e.classList.remove('on')},2400)}
function api(p,b){return fetch('/api/advisor/'+p,b?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}:{}).then(function(r){return r.json()})}
function ago(ts){var s=Date.now()/1000-ts;if(s<60)return'just now';if(s<3600)return Math.floor(s/60)+' min ago';if(s<86400)return Math.floor(s/3600)+' h ago';return new Date(ts*1000).toLocaleDateString('en-GB',{day:'numeric',month:'short'})}
function fx(v,dp){return v==null?'-':Number(v).toLocaleString('en-GB',{minimumFractionDigits:dp,maximumFractionDigits:dp})}

document.querySelectorAll('.av-seg button').forEach(function(b){b.onclick=function(){
  document.querySelectorAll('.av-seg button').forEach(function(x){x.classList.toggle('on',x===b)});
  document.querySelectorAll('[data-pane]').forEach(function(p){p.hidden=p.dataset.pane!==b.dataset.tab});
  history.replaceState(null,'','#'+b.dataset.tab)}});
if(location.hash){var hb=document.querySelector('.av-seg [data-tab="'+location.hash.slice(1)+'"]');if(hb)hb.click()}

function renderStatus(){var st=S.st||{};var on=st.running;
  $('stTitle').innerHTML='<span class="av-dot '+(on?'g':'r')+'"></span>'+(on?'Running on this computer':'Not running');
  $('stSub').textContent=on?('Brain: '+(st.brain==='claude'?'Claude Code':'desk rules engine')+(st.brain!=='claude'&&st.brain_note?'. '+st.brain_note:'')):'Install it once and it starts with Windows, even when the app is closed.';
  $('next').innerHTML=(on&&st.next||[]).slice(0,3).map(function(n){return '<span class="nc-badge">'+esc(n.name)+' · '+esc(n.at)+'</span>'}).join('');
  $('stAct').innerHTML=on?'':'<button class="nc-btn pri" id="install">Install on this PC</button> <a class="nc-btn" href="/advisor/install.cmd">Download installer</a>';
  if(!on&&$('install'))$('install').onclick=function(){this.disabled=true;this.textContent='Installing…';api('install',{}).then(function(r){toast(r.ok?'Installed. Starting the Advisor…':(r.error||'Could not install'));setTimeout(load,6000)})};
  $('brainSub').textContent=st.brain==='claude'?'Claude Code on this computer writes your briefs, using your Claude subscription. No extra cost.':(st.brain_note||'The desk rules engine writes your briefs until Claude Code is ready.');
  $('brainSteps').hidden=st.brain==='claude';
}
function filters(){var F=[['all','All'],['proposal','Proposals'],['alert','Alerts'],['brief','Briefs']];
  $('filters').innerHTML=F.map(function(f){var n=f[0]==='all'?S.items.length:S.items.filter(function(i){return i.kind===f[0]}).length;
    return '<button class="av-chip'+(S.filter===f[0]?' on':'')+'" data-f="'+f[0]+'">'+f[1]+' '+n+'</button>'}).join('')+
    '<span style="flex:1"></span><button class="av-chip" id="readAll">Mark all read</button>';
  $('filters').querySelectorAll('[data-f]').forEach(function(b){b.onclick=function(){S.filter=b.dataset.f;render()}});
  $('readAll').onclick=function(){api('read_all',{}).then(load)};
}
function stBadge(it){if(it.kind!=='proposal')return '';var m={new:['b','Waiting for you'],approved:['g','Approved'],dismissed:['','Dismissed'],expired:['','Expired']}[it.status]||['',''];
  return '<span class="nc-badge '+m[0]+'">'+m[1]+'</span>'}
function kindBadge(it){var m={brief:['','Brief'],alert:['a','Alert'],proposal:['b','Proposal'],note:['','Note']}[it.kind]||['',it.kind];
  var by=it.data&&it.data.by?' · '+(it.data.by==='claude'?'Claude':'rules'):'';return '<span class="nc-badge '+m[0]+'">'+m[1]+by+'</span>'}
function propBody(it){var p=it.data||{},dp=p.dp||2;
  var lv='<div class="av-levels"><div><span>Entry</span><b>'+fx(p.entry,dp)+'</b></div><div><span>Pullback</span><b>'+fx(p.pullback,dp)+'</b></div><div><span>Stop</span><b style="color:var(--r)">'+fx(p.sl,dp)+'</b></div><div><span>Target 1</span><b>'+fx(p.tp1,dp)+'</b></div><div><span>Target 2</span><b style="color:var(--g)">'+fx(p.tp2,dp)+'</b></div><div><span>Target 3</span><b>'+fx(p.tp3,dp)+'</b></div></div>';
  var sz='<div class="nc-tw"><table class="av-sizes"><tr><th>Account</th><th class="n">Lots</th><th class="n">Risk</th></tr>'+(p.sizes||[]).map(function(s){return '<tr><td>'+esc(s.name)+'</td><td class="n">'+fx(s.lots,2)+'</td><td class="n">$'+fx(s.risk_usd,0)+'</td></tr>'}).join('')+'<tr><td><b>Total</b></td><td></td><td class="n"><b>$'+fx(p.total_risk_usd,0)+'</b></td></tr></table></div>';
  var why=(p.reasons||[]).length?'<div class="av-body" style="color:var(--dim)">'+esc(p.reasons.join(' · '))+'</div>':'';
  var notes=(p.notes||[]).map(function(n){return '<div class="nc-banner a" style="margin-top:8px"><div>'+esc(n)+'</div></div>'}).join('');
  var acts=it.status==='new'?'<div class="av-acts"><button class="nc-btn pri" data-dec="approved" data-id="'+it.id+'">Approve and watch the entry</button><button class="nc-btn" data-dec="dismissed" data-id="'+it.id+'">Dismiss</button><a class="nc-btn" href="/?sym='+encodeURIComponent(p.sym)+'">Open on the desk</a></div>':'';
  return lv+sz+why+notes+(p.size_note?'<p class="av-sub" style="margin:8px 0 0">'+esc(p.size_note)+'. Check your broker\'s contract size before placing.</p>':'')+acts}
function render(){filters();var L=S.items.filter(function(i){return S.filter==='all'||i.kind===S.filter});
  var un=S.items.filter(function(i){return !i.read}).length;$('unread').hidden=!un;$('unread').textContent=un;
  if(!L.length){$('list').innerHTML='<div class="av-empty">'+(S.items.length?'Nothing here.':'No briefs yet. Press <b>Brief me now</b>, or wait for the next routine.')+'</div>';return}
  $('list').innerHTML=L.map(function(it){var long=(it.body||'').length>420&&it.kind!=='proposal';
    return '<article class="av-item '+it.kind+(it.read?'':' unread')+'" data-id="'+it.id+'"><div class="av-ih">'+kindBadge(it)+'<h3>'+esc(it.title)+'</h3>'+stBadge(it)+'<small>'+ago(it.ts)+'</small></div>'+
      (it.kind==='proposal'?propBody(it):'<div class="av-body'+(long?' clip':'')+'">'+esc(it.body)+'</div>'+(long?'<button class="av-more">Show all</button>':''))+'</article>'}).join('');
  $('list').querySelectorAll('[data-dec]').forEach(function(b){b.onclick=function(){api('decide',{id:b.dataset.id,status:b.dataset.dec}).then(function(){toast(b.dataset.dec==='approved'?'Approved. I will tell you when price reaches the entry.':'Dismissed');load()})}});
  $('list').querySelectorAll('.av-more').forEach(function(b){b.onclick=function(){var bd=b.previousElementSibling;bd.classList.toggle('clip');b.textContent=bd.classList.contains('clip')?'Show all':'Show less'}});
  $('list').querySelectorAll('.av-item.unread').forEach(function(a){a.addEventListener('mouseenter',function once(){a.removeEventListener('mouseenter',once);api('decide',{id:a.dataset.id,status:'read'});a.classList.remove('unread')})});
}
var DN=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'];
function renderRoutines(){var c=S.cfg,m=S.meta.routines,last=(S.st||{}).last_runs||{};
  $('routines').innerHTML=Object.keys(m).map(function(k){var r=c.routines[k]||{};
    return '<div class="av-row" data-r="'+k+'"><div class="t"><b>'+esc(m[k].name)+'</b><span>'+esc(m[k].about)+(last[k]?' · Last run '+esc(last[k]):'')+'</span></div>'+
    '<div class="av-days">'+DN.map(function(d,i){return '<button class="'+((r.days||[]).indexOf(i)>=0?'on':'')+'" data-d="'+i+'">'+d.slice(0,2)+'</button>'}).join('')+'</div>'+
    '<input class="av-in" type="time" value="'+esc(r.time)+'" style="width:110px"><label class="av-sw"><input type="checkbox" '+(r.on?'checked':'')+'><i></i></label><button class="nc-btn" data-run>Run now</button></div>'}).join('');
  $('routines').querySelectorAll('[data-r]').forEach(function(row){var k=row.dataset.r,r=S.cfg.routines[k];
    row.querySelector('input[type=time]').onchange=function(){r.time=this.value;save('Saved')};
    row.querySelector('input[type=checkbox]').onchange=function(){r.on=this.checked;save(this.checked?'Switched on':'Switched off')};
    row.querySelectorAll('[data-d]').forEach(function(b){b.onclick=function(){var d=+b.dataset.d,i=r.days.indexOf(d);if(i>=0)r.days.splice(i,1);else r.days.push(d);r.days.sort();b.classList.toggle('on');save('Saved')}});
    row.querySelector('[data-run]').onclick=function(){api('run',{routine:k}).then(function(){toast('Running '+m[k].name+'. It will appear in the inbox shortly.')})}})}
function wLabel(w){var t=S.meta.watch_types[w.type]||w.type;
  if(w.type==='price_above'||w.type==='price_below')return t+' '+fx(w.level,String(w.level).split('.')[1]?String(w.level).split('.')[1].length:0)+' on '+w.sym;
  if(w.type==='call_change')return t+' on '+w.sym;if(w.type==='grade')return 'Grade '+w.grade+' or better on any instrument';
  if(w.type==='journal')return t+': '+w.count+' or more';return t}
function renderWatches(){$('watches').innerHTML=S.cfg.watches.map(function(w,i){return '<div class="av-row"><div class="t"><b>'+esc(wLabel(w))+'</b><span>'+esc(S.meta.watch_types[w.type]||'')+'</span></div><label class="av-sw"><input type="checkbox" data-i="'+i+'" '+(w.on?'checked':'')+'><i></i></label><button class="nc-btn" data-del="'+i+'">Remove</button></div>'}).join('')||'<p class="av-sub">No watches yet.</p>';
  $('watches').querySelectorAll('[data-i]').forEach(function(x){x.onchange=function(){S.cfg.watches[+x.dataset.i].on=x.checked;save('Saved')}});
  $('watches').querySelectorAll('[data-del]').forEach(function(x){x.onclick=function(){S.cfg.watches.splice(+x.dataset.del,1);save('Removed');renderWatches()}});
  $('wType').innerHTML=Object.keys(S.meta.watch_types).map(function(k){return '<option value="'+k+'">'+esc(S.meta.watch_types[k])+'</option>'}).join('');wForm()}
function wForm(){var t=$('wType').value;$('wSym').style.display=(t.indexOf('price')===0||t==='call_change')?'':'none';
  $('wVal').style.display=(t.indexOf('price')===0||t==='grade'||t==='journal')?'':'none';$('wVal').placeholder=t==='grade'?'Grade, e.g. A':t==='journal'?'How many':'Level'}
$('wType').onchange=wForm;
$('wAdd').onclick=function(){var t=$('wType').value,w={id:'w-'+Date.now().toString(36),type:t,on:true},sym=$('wSym').value.trim().toUpperCase(),v=$('wVal').value.trim();
  if(t.indexOf('price')===0){if(!sym||!v||isNaN(+v))return toast('Add a symbol and a level');w.sym=sym;w.level=+v}
  else if(t==='call_change'){if(!sym)return toast('Add a symbol');w.sym=sym}
  else if(t==='grade'){w.grade=(v||'A').toUpperCase()}else if(t==='journal'){w.count=+v||5}
  S.cfg.watches.push(w);$('wSym').value='';$('wVal').value='';save('Watch added');renderWatches()};
function renderMemory(){var c=S.cfg;$('rules').value=(c.memory.rules||[]).join('\n');$('notes').value=c.memory.notes||'';
  $('pOn').checked=!!c.proposals.on;$('pGrade').value=c.proposals.min_grade||'B';$('pHours').value=String(c.proposals.valid_hours||3)}
$('saveMem').onclick=function(){S.cfg.memory.rules=$('rules').value.split('\n').map(function(s){return s.trim()}).filter(Boolean);S.cfg.memory.notes=$('notes').value.trim();
  S.cfg.proposals.on=$('pOn').checked;S.cfg.proposals.min_grade=$('pGrade').value;S.cfg.proposals.valid_hours=+$('pHours').value;save('Memory saved')};
function renderChannels(){var ch=S.cfg.channels;$('cWin').checked=!!ch.windows;$('cTg').checked=!!ch.telegram.on;$('cEm').checked=!!ch.email.on;
  $('tgChat').textContent=ch.telegram.chat_id?('Linked: chat '+ch.telegram.chat_id+(ch.telegram.name?' ('+ch.telegram.name+')':'')):(S.sec.telegram?'Token saved. Message your bot, then press Find my chat.':'Not linked yet');
  $('emAddr').value=ch.email.address||'';$('emPw').placeholder=S.sec.email?'App password saved':'App password';$('tgTok').placeholder=S.sec.telegram?'Token saved':'Bot token'}
$('cWin').onchange=function(){S.cfg.channels.windows=this.checked;save('Saved')};
$('cTg').onchange=function(){if(this.checked&&!S.cfg.channels.telegram.chat_id){this.checked=false;return toast('Link your chat first')}S.cfg.channels.telegram.on=this.checked;save('Saved')};
$('cEm').onchange=function(){if(this.checked&&!(S.cfg.channels.email.address&&S.sec.email)){this.checked=false;return toast('Save your Gmail address and app password first')}S.cfg.channels.email.on=this.checked;save('Saved')};
$('tgSave').onclick=function(){var t=$('tgTok').value.trim();if(!t)return;api('secret',{telegram_token:t}).then(function(){$('tgTok').value='';toast('Token saved');load()})};
$('tgFind').onclick=function(){api('telegram_find',{}).then(function(r){if(r.ok){toast('Linked to '+(r.name||'your chat'));load()}else toast(r.error||'No message found. Send your bot a message first.')})};
$('emSave').onclick=function(){var a=$('emAddr').value.trim(),p=$('emPw').value.replace(/\s/g,'');S.cfg.channels.email.address=a;
  (p?api('secret',{email_app_password:p}):Promise.resolve()).then(function(){$('emPw').value='';return save('Saved')}).then(load)};
document.querySelectorAll('[data-test]').forEach(function(b){b.onclick=function(){api('test',{}).then(function(r){toast(r.ok?'Test sent to every channel that is on':(r.error||'The Advisor is not running'))})}});
$('brainCheck').onclick=function(){api('brain',{}).then(function(){toast('Checking Claude Code…');setTimeout(load,8000)})};
$('runBrief').onclick=function(){var h=new Date().getHours(),k=h<10?'morning':h<14?'london':h<19?'newyork':'evening';api('run',{routine:k}).then(function(r){toast(r.ok?'Working on it. The brief appears here in a minute.':(r.error||'The Advisor is not running'))})};
function save(msg){return api('config',S.cfg).then(function(){if(msg)toast(msg)})}
function load(){return api('state').then(function(d){S.cfg=d.config;S.st=d.status;S.items=d.inbox;S.meta=d.meta;S.sec=d.secrets||{};
  renderStatus();render();if(!load._once){load._once=1;renderRoutines();renderWatches();renderMemory()}renderChannels()})}
load();setInterval(function(){api('state').then(function(d){S.st=d.status;var n=d.inbox.length!==S.items.length;S.items=d.inbox;renderStatus();if(n)render()})},20000);
})();
</script></body></html>"""
