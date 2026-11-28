"""Today: the first screen of a session. Answers, in order: can you trade, on which accounts and how
big, what is the best setup, and what needs your attention. Markup and script only; data comes from
/api/signal, /api/roster, /api/playbook, /api/journal/queue and /api/auth/me."""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Today · Northcharts</title><!--NC:HEAD-->
<style>
.td-top{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:var(--s5)}
.td-date{font:600 var(--fs-xs) var(--nc-font);color:var(--dim);letter-spacing:.06em;text-transform:uppercase}
.td-grid{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:var(--s4)}
@media(max-width:1000px){.td-grid{grid-template-columns:1fr}}
.td-ready{display:flex;gap:var(--s4);align-items:center;padding:var(--s5);border-radius:var(--r-lg);border:1px solid var(--bd);background:var(--p1);margin-bottom:var(--s4)}
.td-ring{width:64px;height:64px;flex:none;border-radius:50%;display:grid;place-items:center;font:800 22px var(--nc-font)}
.td-ready h2{font:700 var(--fs-xl)/1.15 var(--nc-font);letter-spacing:-.02em;margin:0}
.td-ready p{margin:4px 0 0;color:var(--dim);font-size:var(--fs-sm);line-height:1.5}
.td-checks{list-style:none;margin:0;padding:0;display:grid;gap:2px}
.td-checks li{display:flex;align-items:center;gap:var(--s3);padding:11px 0;border-top:1px solid var(--bd);font-size:var(--fs-sm)}
.td-checks li:first-child{border-top:0}
.td-checks .ic{width:24px;height:24px;flex:none;border-radius:50%;display:grid;place-items:center;font:800 12px var(--nc-font)}
.td-checks .ic.g{background:var(--gt);color:var(--g)}.td-checks .ic.a{background:var(--at);color:var(--a)}.td-checks .ic.r{background:var(--rt);color:var(--r)}.td-checks .ic.n{background:var(--p3);color:var(--dim)}
.td-checks .t{flex:1;min-width:0}.td-checks .t b{display:block;font-weight:600}.td-checks .t span{color:var(--dim);font-size:var(--fs-xs)}
.td-checks a{font-size:var(--fs-xs);color:var(--b);text-decoration:none;white-space:nowrap}
.td-hero{display:flex;flex-direction:column;gap:var(--s3)}
.td-sym{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.td-sym .px{font:700 var(--fs-2xl)/1 var(--nc-mono);letter-spacing:-.03em}
.td-call{display:flex;align-items:center;gap:var(--s3);flex-wrap:wrap}
.td-call .dir{font:800 28px/1 var(--nc-font);letter-spacing:-.02em}
.td-lv{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--bd);border:1px solid var(--bd);border-radius:var(--r-md);overflow:hidden}
.td-lv div{background:var(--p2);padding:10px 12px}.td-lv span{display:block;font-size:var(--fs-xs);color:var(--dim)}.td-lv b{font:700 var(--fs-md) var(--nc-mono)}
.td-meter{height:6px;border-radius:99px;background:var(--p3);overflow:hidden}.td-meter i{display:block;height:100%;border-radius:99px}
.td-accts{display:grid;gap:8px}
.td-acct{display:grid;grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:var(--s3);padding:10px 12px;border-radius:var(--r-md);background:var(--p2);border:1px solid var(--bd);font-size:var(--fs-sm)}
.td-acct small{display:block;color:var(--dim);font-size:var(--fs-xs)}
.td-acct .m{font:600 var(--fs-sm) var(--nc-mono)}
.td-setups{display:grid;gap:6px}
.td-set{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:var(--s3);align-items:center;padding:10px 12px;border-radius:var(--r-md);text-decoration:none;color:var(--tx);border:1px solid var(--bd);background:var(--p2)}
.td-set:hover{border-color:var(--bd2)}
.td-set small{display:block;color:var(--dim);font-size:var(--fs-xs)}
.td-sec{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:var(--s3);gap:8px}
.td-sec a{font-size:var(--fs-xs);color:var(--b);text-decoration:none}
.td-col{display:flex;flex-direction:column;gap:var(--s4)}
.td-empty{color:var(--dim);font-size:var(--fs-sm);padding:6px 0}
.td-skel{height:14px;border-radius:6px;background:linear-gradient(90deg,var(--p2),var(--p3),var(--p2));background-size:200% 100%;animation:sk 1.2s infinite}
@keyframes sk{to{background-position:-200% 0}}
</style></head><body><!--NC:NAV-->
<main class="nc-page">
 <div class="td-top"><div><div class="td-date" id="date"></div><h1 class="nc-h1" id="hello">Today</h1></div>
  <div class="nc-row"><span class="nc-label" id="upd"></span><a class="nc-btn" href="/">Open the desk</a></div></div>

 <section class="td-ready" id="ready"><div class="td-ring" style="background:var(--p3)"></div><div style="flex:1"><div class="td-skel" style="width:40%"></div><div class="td-skel" style="width:70%;margin-top:10px"></div></div></section>

 <div class="td-grid">
  <div class="td-col">
   <section class="nc-card"><div class="td-sec"><h2 class="nc-h2">Gold, from the desk</h2><a href="/?sym=XAUUSD">Chart and full plan</a></div><div class="td-hero" id="gold"><div class="td-skel"></div></div></section>
   <section class="nc-card"><div class="td-sec"><h2 class="nc-h2">Before you trade</h2><span class="nc-label">Checked every 30 seconds</span></div><ul class="td-checks" id="checks"></ul></section>
  </div>
  <div class="td-col">
   <section class="nc-card"><div class="td-sec"><h2 class="nc-h2">Your accounts</h2><a href="/playbook">Risk room</a></div><div id="accts" class="td-accts"></div></section>
   <section class="nc-card"><div class="td-sec"><h2 class="nc-h2">Best setups now</h2><a href="/screener">Screener</a></div><div id="setups" class="td-setups"></div></section>
  </div>
 </div>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const usd=(v,d=0)=>v==null?'n/a':'$'+Number(v).toLocaleString('en-GB',{minimumFractionDigits:d,maximumFractionDigits:d});
const fx=(v)=>v==null?'n/a':Number(v).toLocaleString('en-GB',{maximumFractionDigits:v>=100?2:4});
const title=s=>String(s||'').toLowerCase().replace(/(^|\s)\S/g,m=>m.toUpperCase());
const J=u=>fetch(u).then(r=>r.ok?r.json():null).catch(()=>null);
const dirWord=d=>d==='LONG'?'Long':d==='SHORT'?'Short':'Wait';
const dirCol=d=>d==='LONG'?'var(--g)':d==='SHORT'?'var(--r)':'var(--a)';
const arrow=d=>d==='LONG'?'▲':d==='SHORT'?'▼':'■';

function greet(name){const h=new Date().getHours();const g=h<12?'Good morning':h<17?'Good afternoon':'Good evening';return g+(name?', '+name.split(' ')[0]:'')}

async function load(){
  const [sig,roster,pb,q,me]=await Promise.all([J('/api/signal?sym=XAUUSD'),J('/api/roster'),J('/api/playbook'),J('/api/journal/queue'),J('/api/auth/me')]);
  $('date').textContent=new Date().toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long'});
  $('hello').textContent=greet(me&&me.user&&me.user.name);
  $('upd').textContent='Updated '+new Date().toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'});
  const gov=(roster&&roster.governor)||{}, R=pb&&pb.risk_room, G=pb&&pb.regime, E=pb&&pb.edge;
  const closed=sig&&sig.session&&/closed/i.test(sig.session.name||'');
  const qn=(q&&q.count)||0;

  // checks: each is [state g|a|r|n, title, detail, link]
  const checks=[];
  if(!sig||!sig.session) checks.push(['n','Waiting for the signal engine','Market status appears within a minute.']);
  else checks.push(closed?['n','Market closed',sig.desk_action&&sig.desk_action.detail?sig.desk_action.detail:'Gold reopens Sunday 17:00 New York.']
                    :['g','Market open',sig&&sig.session?title(sig.session.name)+(sig.session.liq==='high'?', high liquidity':sig.session.liq==='low'?', thin liquidity':''):'']);
  if(gov.halted) checks.push(['r','Daily stop hit','The desk is halted for today. No new trades.']);
  else if(gov.daily_stop_r!=null) checks.push([gov.risk_left_r!=null&&gov.risk_left_r<gov.daily_stop_r?'a':'g','Daily risk left',(gov.risk_left_r??'n/a')+'R of '+(gov.daily_stop_r??'n/a')+'R'+(gov.loss_streak?' · loss streak '+gov.loss_streak:'')]);
  if(G&&G.horizons&&G.horizons.length) checks.push([G.vol_mult<1?'a':'g','Gold regime',`${G.verdict}. ${G.vol_mult<1?'Volatility is high: half size.':'Volatility is normal.'}`,'/playbook']);
  if(R){ const st=R.stopped.length?'r':R.prebuy.length?'a':'g';
    checks.push([R.trading?st:'n','Prop accounts',R.trading?`${R.trading} of ${R.accounts.length} trading · ${R.losses_before_first_breach} losses before the first breach`:(R.accounts.length?'No evaluations bought yet':'No prop accounts yet: add them in the Playbook'),'/playbook']) }
  checks.push(qn?['a',`${qn} trade${qn>1?'s':''} to review`,'Statistics only count reviewed trades with a stop.','/journal']:['g','Journal is clear','Nothing waiting for review.']);
  if(E) checks.push([E.n>=E.gate?'g':'a','Edge validation',`${E.n} of ${E.gate} trades · ${E.verdict}`,'/playbook']);
  $('checks').innerHTML=checks.map(c=>`<li><span class="ic ${c[0]}">${{g:'✓',a:'!',r:'✕',n:'·'}[c[0]]}</span><span class="t"><b>${esc(c[1])}</b><span>${esc(c[2])}</span></span>${c[3]?`<a href="${c[3]}">Open</a>`:''}</li>`).join('');

  // overall readiness
  let st,head,sub;
  if(!sig||!sig.session){st='n';head='Starting up';sub='The desk is reading the markets. This page fills in within a minute.'}
  else if(closed){st='n';head='Market closed';sub='Use the time to review your journal and plan the week.'}
  else if(gov.halted||(R&&R.stopped.length&&R.stopped.length===R.trading&&R.trading)){st='r';head='Stand aside';sub='A hard stop is hit. Write the review; no new trades today.'}
  else if(checks.some(c=>c[0]==='a')){st='a';head='Trade small';sub='You can trade, but something calls for care: '+checks.filter(c=>c[0]==='a').map(c=>c[1].toLowerCase()).join(', ')+'.'}
  else{st='g';head='Ready to trade';sub='Every check is green. Take only the desk\'s graded setups.'}
  const ring={g:['var(--gt)','var(--g)','✓'],a:['var(--at)','var(--a)','!'],r:['var(--rt)','var(--r)','✕'],n:['var(--p3)','var(--dim)','☾']}[st];
  $('ready').innerHTML=`<div class="td-ring" style="background:${ring[0]};color:${ring[1]}">${ring[2]}</div><div><h2>${esc(head)}</h2><p>${esc(sub)}</p></div>`;

  // gold hero
  if(sig&&sig.price!=null){
    const d=sig.direction, lv=sig.levels||{}, fav=G&&G.favoured;
    const align=!fav||d==='NEUTRAL'?'':fav===d?['g','With the trend on every horizon']:fav==='NEUTRAL'?['a','No time-series trend']:['a','Against the trend: A+ only, half size'];
    $('gold').innerHTML=`<div class="td-sym"><span class="px">${fx(sig.price)}</span><span class="${sig.change_pct>0?'up':sig.change_pct<0?'dn':''}">${sig.change_pct>0?'+':''}${sig.change_pct}%</span><span class="nc-badge">${esc(title(sig.regime&&sig.regime.state))}</span></div>
     <div class="td-call"><span class="dir" style="color:${dirCol(d)}">${arrow(d)} ${dirWord(d)}</span>${sig.grade?`<span class="nc-badge">Grade ${esc(sig.grade)}</span>`:''}${align?`<span class="nc-badge ${align[0]}">${esc(align[1])}</span>`:''}</div>
     ${sig.desk_action?`<p class="nc-lede" style="margin:0"><b style="color:var(--tx)">${esc(sig.desk_action.title)}.</b> ${esc(sig.desk_action.detail)}</p>`:''}
     <div><div class="td-meter"><i style="width:${sig.confidence||0}%;background:${dirCol(d)}"></i></div><div class="nc-label" style="margin-top:6px">Confidence ${sig.confidence??0}%</div></div>
     ${lv.entry!=null&&d!=='NEUTRAL'?`<div class="td-lv"><div><span>Entry</span><b>${fx(lv.entry)}</b></div><div><span>Stop</span><b class="dn">${fx(lv.sl)}</b></div><div><span>Target</span><b class="up">${fx(lv.tp2)}</b></div></div>`:''}`;
  } else $('gold').innerHTML='<p class="td-empty">The signal engine is starting. This fills in within a minute.</p>';

  // accounts
  if(R&&!R.accounts.length){ $('accts').innerHTML='<p class="nc-label" style="margin:2px">No prop accounts yet. <a href="/playbook" style="color:var(--b);text-decoration:none;font-weight:600">Add them in the Playbook</a> and every setup is sized for each firm\'s rules.</p>' }
  else if(R){ $('accts').innerHTML=R.accounts.map(a=>{const L=a.ladder, c=L.mult>=1?'g':L.mult>0?'a':'r';
      return `<div class="td-acct"><div><b>${esc(a.name)}</b><small>${esc(a.phase)} · ${a.rules.daily_pct}% day, ${a.rules.max_pct}% max</small></div>
       <div style="text-align:right"><span class="m">${usd(a.risk_per_trade_usd,2)}</span><small>a trade</small></div><span class="nc-badge ${c}">${esc(L.label)}</span></div>`}).join('')+
     `<p class="nc-label" style="margin:6px 2px 0">Same trade on every account: ${usd(R.combined_risk_usd)} at risk in total.</p>` }
  else $('accts').innerHTML='<p class="td-empty">Risk room unavailable.</p>';

  // setups
  const rows=((roster&&roster.symbols)||[]).filter(s=>s.direction&&s.direction!=='NEUTRAL'&&s.price!=null)
     .sort((a,b)=>(b.tradeable?1:0)-(a.tradeable?1:0)||(b.confidence||0)-(a.confidence||0)).slice(0,6);
  $('setups').innerHTML=rows.length?rows.map(s=>`<a class="td-set" href="/?sym=${encodeURIComponent(s.sym)}"><div><b>${esc(s.sym)}</b><small>${esc(s.name||'')}</small></div>
     <span class="nc-badge ${s.direction==='LONG'?'g':'r'}">${arrow(s.direction)} ${dirWord(s.direction)}${s.grade?' · '+esc(s.grade):''}</span><span class="nc-label">${s.confidence??0}%</span></a>`).join('')
     :'<p class="td-empty">No instrument has a call right now. Waiting is a position.</p>';
}
load(); setInterval(load,30000);
</script></body></html>"""
