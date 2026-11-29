"""The Playbook page. Markup and script only; the numbers come from /api/playbook."""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Playbook · Northcharts</title><!--NC:HEAD-->
<style>
.pb{max-width:1440px;margin:0 auto;padding:24px 24px 70px}
@media(max-width:700px){.pb{padding:16px 12px 48px}.pb-card{padding:14px}#odds-table{display:block;overflow-x:auto}}
.pb h1{font-size:24px;font-weight:700;letter-spacing:-.02em;margin:0}
.pb h2{font-size:16px;font-weight:700;margin:0;letter-spacing:-.01em}
.pb-sub{font-size:12.5px;color:var(--dim);margin:4px 0 0;max-width:900px}
.pb-head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:16px}
.pb-sec{margin-top:22px}
.pb-sechead{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:10px}
.pb-card{background:var(--p1);border:1px solid var(--bd);border-radius:14px;padding:16px;box-shadow:var(--shadow)}
.pb-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,150px),1fr));gap:10px}
.pb-kpi{background:var(--p2);border-radius:12px;padding:10px 12px}
.pb-kpi .l{font-size:11px;color:var(--dim);font-weight:600}
.pb-kpi .v{font:700 18px var(--nc-mono);margin-top:3px;letter-spacing:-.02em}
.pb-kpi .s{font-size:11px;color:var(--dim);margin-top:2px}
.pb-strip{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:var(--p1);border:1px solid var(--bd);border-radius:16px;overflow:hidden}
.pb-strip>div{padding:14px 18px;border-left:1px solid var(--bd)}.pb-strip>div:first-child{border-left:0}
.pb-strip .l{font-size:11.5px;color:var(--dim);font-weight:600}.pb-strip .v{font:700 24px var(--nc-mono);letter-spacing:-.02em;margin-top:2px}
.pb-strip .s{font-size:11.5px;color:var(--dim);margin-top:1px}
@media(max-width:820px){.pb-strip{grid-template-columns:1fr 1fr}.pb-strip>div:nth-child(3){border-left:0}.pb-strip>div:nth-child(n+3){border-top:1px solid var(--bd)}}
.pb-tag{font:600 11px var(--nc-font);padding:3px 8px;border-radius:99px;background:var(--p3);color:var(--dim);white-space:nowrap}
.pb-tag.g{background:var(--gt);color:var(--g)}.pb-tag.a{background:var(--at);color:var(--a)}.pb-tag.r{background:var(--rt);color:var(--r)}.pb-tag.b{background:var(--bt);color:var(--b)}
.pb-meter{height:6px;border-radius:99px;background:var(--p3);overflow:hidden;position:relative}
.pb-meter i{position:absolute;inset:0 auto 0 0;border-radius:99px}
.pb-meter .tick{position:absolute;top:0;bottom:0;width:1px;background:var(--bd2)}
.pb-card{background:var(--p1);border:1px solid var(--bd);border-radius:16px;padding:18px}
.pb-cardhead{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px;flex-wrap:wrap}
.pb-cardhead .r{font-size:12px;color:var(--dim)}
.pb-btn2{border:1px solid var(--bd2);background:var(--p2);color:var(--tx);font:600 12.5px var(--nc-font);padding:7px 12px;border-radius:9px;cursor:pointer}
.pb-btn2.pri{background:var(--tx);color:var(--p1);border-color:var(--tx)}.pb-btn2.dn{color:var(--r)}
table.pb-acc{width:100%;border-collapse:collapse;font-size:13px}
.pb-acc th{font-size:11px;color:var(--dim);font-weight:600;text-align:right;padding:0 10px 8px;white-space:nowrap}
.pb-acc td{padding:11px 10px;border-top:1px solid var(--bd);text-align:right;font-family:var(--nc-mono);white-space:nowrap}
.pb-acc th:first-child,.pb-acc td:first-child{text-align:left;font-family:var(--nc-font);padding-left:0}
.pb-acc th:last-child,.pb-acc td:last-child{padding-right:0}
.pb-acc .nm b{display:block;font-weight:650}.pb-acc .nm span{font-size:11.5px;color:var(--dim)}
.pb-acc .used{display:flex;align-items:center;gap:8px;justify-content:flex-end}.pb-acc .used .pb-meter{width:70px}
.pb-acc tr.row{cursor:pointer}.pb-acc tr.row:hover td{background:var(--p2)}
.pb-acc .more{color:var(--dim);font-family:var(--nc-font)}
.pb-edit td{background:var(--p2);text-align:left;white-space:normal}
.pb-form{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end}
.pb-form label{font-size:11px;color:var(--dim);display:flex;flex-direction:column;gap:4px;font-family:var(--nc-font)}
.pb-form input,.pb-form select{width:130px;padding:7px 9px;border-radius:8px;border:1px solid var(--bd2);background:var(--p1);color:var(--tx);font:600 13px var(--nc-mono)}
.pb-form input[name=name]{width:180px;font-family:var(--nc-font)}
.pb-form .sp{flex:1}
.pb-form .note{flex-basis:100%;font-size:12px;color:var(--dim);font-family:var(--nc-font)}
.pb-empty{padding:22px 0 8px;text-align:center;color:var(--dim);font-size:13.5px}
@media(max-width:820px){.pb-acc thead{display:none}.pb-acc,.pb-acc tbody,.pb-acc tr,.pb-acc td{display:block;width:100%}
 .pb-acc tr.row{display:grid;grid-template-columns:minmax(0,1fr) auto auto;grid-template-areas:"nm nm eq" "us sz rk";column-gap:12px;row-gap:8px;align-items:center;border-top:1px solid var(--bd);padding:12px 0}
 .pb-acc tr.row td{border:0;padding:0;width:auto}.pb-acc tr.row td.hide-s,.pb-acc tr.row td.more{display:none}
 .pb-acc td.nm{grid-area:nm}.pb-acc td.eq{grid-area:eq}.pb-acc td.us{grid-area:us;text-align:left}.pb-acc td.sz{grid-area:sz}.pb-acc td.rk{grid-area:rk}
 .pb-acc td.us .used{justify-content:flex-start}.pb-acc td.us .pb-meter{flex:1;width:auto;max-width:140px}
 .pb-acc td.rk::before{content:"Risk ";font:600 11px var(--nc-font);color:var(--dim)}}
.pb-grid2{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;align-items:start}
@media(max-width:1000px){.pb-grid2{grid-template-columns:1fr}}
.pb-big{display:flex;gap:12px;align-items:center;margin-bottom:14px}
.pb-big .dot{width:12px;height:12px;border-radius:50%;flex:none}
.pb-big b{font-size:17px;letter-spacing:-.01em}.pb-big p{margin:2px 0 0;font-size:12.5px;color:var(--dim)}
.pb-hz{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:14px}
.pb-hz>div{background:var(--p2);border-radius:10px;padding:8px 10px}
.pb-hz .l{font-size:10.5px;color:var(--dim);font-weight:600}.pb-hz .v{font:700 15px var(--nc-mono)}
.pb-row{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:12.5px;color:var(--dim);margin-bottom:6px}
.pb-inline{display:flex;gap:18px;flex-wrap:wrap;margin:10px 0 4px}.pb-inline div{font-size:12px;color:var(--dim)}.pb-inline b{display:block;font:700 17px var(--nc-mono);color:var(--tx)}
table.pb-t{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums;margin-top:8px}
table.pb-t th{font-size:11px;color:var(--dim);font-weight:600;text-align:right;padding:6px 8px;border-bottom:1px solid var(--bd)}
table.pb-t td{text-align:right;padding:6px 8px;border-bottom:1px solid var(--bd);font-family:var(--nc-mono)}
table.pb-t th:first-child,table.pb-t td:first-child{text-align:left;font-family:var(--nc-font);padding-left:0}
table.pb-t tr:last-child td{border-bottom:0}
.pb-chip{display:inline-block;min-width:42px;padding:2px 6px;border-radius:6px;font-weight:700;text-align:center}
.pb-rules{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:10px}
.pb-rule{background:var(--p1);border:1px solid var(--bd);border-radius:14px;padding:14px;font-size:12.8px;display:flex;flex-direction:column;gap:6px}
.pb-rule .who{font-weight:700;font-size:13.5px}.pb-rule .k{font-size:11px;color:var(--dim)}
.pb-rule .idea{color:var(--dim)}.pb-rule .rl{border-left:3px solid var(--gold);padding-left:9px}
.pb-rule a{color:var(--b);font-size:11.5px;text-decoration:none}
.up{color:var(--g)}.dn{color:var(--r)}
svg text{font-family:var(--nc-font);fill:var(--dim);font-size:10.5px}
.pb-note{font-size:12px;color:var(--dim);margin:10px 0 0;line-height:1.5}
.pb-more>summary{cursor:pointer;font-weight:600;color:var(--dim);font-size:13px;list-style:none}.pb-more>summary::before{content:'\25B8  '}.pb-more[open]>summary::before{content:'\25BE  '}
details.pb-sub2 summary{cursor:pointer;list-style:none;color:var(--b);font:600 12.5px var(--nc-font);margin-top:10px}
details.pb-sub2 summary::-webkit-details-marker{display:none}
.pb-err{color:var(--r);font-size:12.5px}
</style></head><body><!--NC:NAV-->
<main class="pb">
<div class="pb-head"><div><h1>Playbook</h1>
<p class="pb-sub">Risk, edge and pass odds for your prop accounts.</p></div>
<div class="pb-sub" id="asof">Loading…</div></div>

<div class="pb-strip" id="strip"></div>

<section class="pb-sec pb-card">
 <div class="pb-cardhead"><h2>Accounts</h2><div style="display:flex;gap:10px;align-items:center"><span class="r" id="rr-note"></span><button class="pb-btn2 pri" id="addBtn">+ Add account</button></div></div>
 <table class="pb-acc" id="accts"></table>
 <p class="pb-note">Size steps down at 25%, 50% and 75% of each account's maximum loss, then stops. Click an account to update it after a session.</p>
</section>

<section class="pb-sec pb-grid2">
 <div class="pb-card"><div class="pb-cardhead"><h2>Gold regime</h2><span class="r" id="rg-note"></span></div><div id="regime"></div></div>
 <div class="pb-card"><div class="pb-cardhead"><h2>Odds of passing</h2><span class="r" id="odds-src"></span></div><div id="odds"></div></div>
</section>

<section class="pb-sec pb-card"><div class="pb-cardhead"><h2>Edge lab</h2><span class="r" id="edge-src"></span></div><div id="edge"></div></section>

<details class="pb-sec pb-more"><summary>Where these rules come from</summary>
<div class="pb-rules" id="rules" style="margin-top:12px"></div></details>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const usd=(v,d=0)=>v==null?'n/a':'$'+Number(v).toLocaleString('en-GB',{minimumFractionDigits:d,maximumFractionDigits:d});
const pct=(v,d=1)=>v==null?'n/a':(v>0.995&&v<1&&d===0)?'>99%':(v>0&&v<0.005&&d===0)?'<1%':(100*v).toFixed(d)+'%';
const n2=(v,d=2)=>v==null?'n/a':Number(v).toFixed(d);
const tone=m=>m>=1?'g':m>=0.5?'a':m>0?'a':'r';
const kpi=(l,v,s,cls='')=>`<div class="pb-kpi"><div class="l">${esc(l)}</div><div class="v ${cls}">${v}</div>${s?`<div class="s">${s}</div>`:''}</div>`;
let D=null;

const PH={'Planned':'','Phase 1':'b','Phase 2':'b','Funded':'g','Breached':'r'};
let OPEN=null, ADDING=false;
function strip(){
 const R=D.risk_room,n=R.accounts.length;
 const cell=(l,v,s)=>`<div><div class="l">${esc(l)}</div><div class="v">${v}</div><div class="s">${s||'&nbsp;'}</div></div>`;
 $('strip').innerHTML=
  cell('Accounts live',`${R.trading}<span style="color:var(--dim);font-size:15px"> / ${n}</span>`,n?(R.trading?'Evaluations or funded':'None bought yet'):'Add your accounts below')+
  cell('Risk per trade',n?usd(R.combined_risk_usd):'-',n?`${n2(R.combined_risk_pct_of_capital,2)}% of ${usd(R.capital)}${n>1?', all '+n+' accounts':''}`:'')+
  cell('Losses before a breach',n?(R.losses_before_first_breach??'-'):'-',R.tightest?'Tightest: '+esc(R.tightest):'')+
  cell('Your limits',`${R.plan.risk_pct}<span style="color:var(--dim);font-size:15px">% · ${R.plan.daily_stop_pct}% · ${R.plan.weekly_stop_pct}%</span>`,'Per trade · day · week');
}
function accounts(){
 const R=D.risk_room,firms=Object.keys(D.firms||{}),sizes=[5000,10000,25000,50000,100000,200000];
 const flags=[];if(R.prebuy.length)flags.push('Pre-buy a replacement for '+R.prebuy.join(', '));if(R.stopped.length)flags.push('Stopped: '+R.stopped.join(', '));
 $('rr-note').textContent=flags.join(' · ');
 $('addBtn').textContent=ADDING?'Cancel':'+ Add account';
 const head='<thead><tr><th>Account</th><th class="hide-s">Phase</th><th>Equity</th><th>Max loss used</th><th>Size now</th><th class="hide-s">Headroom</th><th class="hide-s">Losses left</th><th>Risk now</th><th></th></tr></thead>';
 const add=ADDING?`<tr class="pb-edit"><td colspan="9"><form class="pb-form" id="addForm">
   <label>Firm<select name="firm">${firms.map(f=>`<option>${esc(f)}</option>`).join('')}</select></label>
   <label>Size<select name="size">${sizes.map(z=>`<option value="${z}"${z===25000?' selected':''}>$${z/1000}K</option>`).join('')}</select></label>
   <label>Name (optional)<input name="name" maxlength="40" placeholder="For example FTMO Swing"></label>
   <span class="sp"></span><button class="pb-btn2 pri" type="submit">Add account</button><span class="pb-err"></span></form></td></tr>`:'';
 const rows=R.accounts.map(a=>{
  const L=a.ladder,col=L.mult>=1?'var(--g)':L.mult>0?'var(--a)':'var(--r)';
  const row=`<tr class="row" data-id="${esc(a.id)}"><td class="nm"><b>${esc(a.name)}</b><span>${a.firm&&a.name.indexOf(a.firm)!==0?esc(a.firm)+' · ':''}${a.rules.daily_pct}% day · ${a.rules.max_pct}% max</span></td>
   <td class="hide-s"><span class="pb-tag ${PH[a.phase]||''}">${esc(a.phase)}</span></td>
   <td class="eq">${usd(a.equity)}</td>
   <td class="us"><div class="used"><span>${pct(a.max_loss_used,0)}</span><div class="pb-meter" title="${esc(L.why)}"><i style="width:${Math.max(3,100*a.max_loss_used)}%;background:${col}"></i><span class="tick" style="left:25%"></span><span class="tick" style="left:50%"></span><span class="tick" style="left:75%"></span></div></div></td>
   <td class="sz"><span class="pb-tag ${tone(L.mult)}" title="${esc(L.why)}">${esc(L.label)}</span></td>
   <td class="hide-s">${usd(a.headroom)}</td><td class="hide-s">${a.trades_left}</td><td class="rk">${usd(a.risk_per_trade_usd,2)}</td><td class="more">${OPEN===a.id?'▴':'▾'}</td></tr>`;
  const ed=OPEN===a.id?`<tr class="pb-edit"><td colspan="9"><form class="pb-form" data-id="${esc(a.id)}">
   <label>Phase<select name="phase">${D.phases.map(p=>`<option${p===a.phase?' selected':''}>${p}</option>`).join('')}</select></label>
   <label>Balance<input name="balance" type="number" step="0.01" value="${a.balance}"></label>
   <label>Equity<input name="equity" type="number" step="0.01" value="${a.equity}"></label>
   <label>Start-of-day balance<input name="day_start" type="number" step="0.01" value="${a.day_start}"></label>
   <span class="sp"></span><button class="pb-btn2 dn" type="button" data-remove="${esc(a.id)}" data-name="${esc(a.name)}">Remove</button><button class="pb-btn2 pri" type="submit">Save</button>
   <div class="note">${esc(a.rules.note)} Payouts: ${esc(a.rules.payout)}.${a.target?` Target ${a.target.pct}%: ${a.target.to_go>0?usd(a.target.to_go)+' to go':'reached'}.`:''}</div><span class="pb-err"></span></form></td></tr>`:'';
  return row+ed}).join('');
 const empty=!R.accounts.length&&!ADDING?'<tr><td colspan="9"><div class="pb-empty">No accounts yet. Add your prop accounts and every trade is sized from each firm\'s own loss rules.</div></td></tr>':'';
 $('accts').innerHTML=(R.accounts.length?head:'')+'<tbody>'+add+rows+empty+'</tbody>';
}
function edgeLab(){
 const E=D.edge,col={'Validated':'var(--g)','Edge looks real':'var(--g)','Promising, not proven':'var(--a)','Too early':'var(--a)','No edge yet':'var(--r)','No trades yet':'var(--dim2)'}[E.verdict]||'var(--dim)';
 $('edge-src').textContent=E.n?`${E.n} closed trades from ${D.edge_source}`:'';
 const P=D.plan_edge,de=D.desk_edge;
 let body=`<div class="pb-big"><span class="dot" style="background:${col}"></span><div><b>${esc(E.verdict)}</b><p>${esc(E.n?E.detail:'Reviewed journal trades appear here by themselves. Until then the odds use the plan'+(P?`: ${pct(P.win_rate,0)} wins, ${n2(P.payoff,1)}R winners, ${n2(P.expectancy_r,2)}R a trade`:'')+'.')}</p></div></div>`;
 if(E.n)body+='<div class="pb-kpis">'+kpi('Win rate',pct(E.win_rate))+kpi('Payoff',n2(E.payoff),`${n2(E.avg_win_r)}R / ${n2(E.avg_loss_r)}R`)+
  kpi('Expectancy',`${n2(E.expectancy_r,2)}R`,`95%: ${n2(E.ci95[0],2)} to ${n2(E.ci95[1],2)}`,E.expectancy_r>0?'up':'dn')+
  kpi('Edge is real',pct(E.p_edge_positive,0),`t ${n2(E.t_stat)}`)+kpi('Profit factor',n2(E.profit_factor),`SQN ${n2(E.sqn)}`)+
  kpi('Progress',`${E.n}/${E.gate}`,`Judge at ${E.min_trades}, buy at ${E.gate}`)+'</div>';
 if(de)body+=`<p class="pb-note">The desk's paper record: ${de.n} trades, ${pct(de.win_rate)} wins, ${n2(de.expectancy_r,2)}R a trade.</p>`;
 $('edge').innerHTML=body;
}
function odds(){
 const O=D.pass_odds;
 $('odds-src').textContent='Using '+D.edge_sample;
 const P=O.paths||[],W=560,H=170,pad=26,maxN=Math.max(10,...P.map(p=>p.length)),tgt=6,mx=6;
 const x=i=>pad+(W-pad-8)*i/(maxN-1),y=v=>8+(H-22)*(1-(v+mx)/(tgt+mx));
 const lines=P.map(p=>{const last=p[p.length-1],c=last>=tgt?'var(--g)':p.some(v=>v<=-mx)?'var(--r)':'var(--dim2)';
  return `<polyline fill="none" stroke="${c}" stroke-opacity=".3" stroke-width="1.1" points="${p.map((v,i)=>x(i).toFixed(1)+','+y(Math.max(-mx,Math.min(tgt,v))).toFixed(1)).join(' ')}"/>`}).join('');
 const risks=Object.keys(D.pass_table[0].odds);
 const chip=v=>{const c=v>=.6?'var(--gt)':v>=.4?'var(--at)':'var(--rt)',t=v>=.6?'var(--g)':v>=.4?'var(--a)':'var(--r)';return `<span class="pb-chip" style="background:${c};color:${t}">${pct(v,0)}</span>`};
 $('odds').innerHTML=`<div class="pb-inline"><div>FundingPips phase 1<b class="up">${pct(O.pass,0)}</b></div><div>Breach<b class="dn">${pct(O.fail,0)}</b></div><div>Typical time<b>${O.median_weeks?O.median_weeks+' wk':'-'}</b></div></div>
  <svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Simulated paths">
  <line x1="${pad}" x2="${W-8}" y1="${y(tgt)}" y2="${y(tgt)}" stroke="var(--g)" stroke-dasharray="4 3"/><text x="${pad}" y="${y(tgt)+12}">Target +6%</text>
  <line x1="${pad}" x2="${W-8}" y1="${y(0)}" y2="${y(0)}" stroke="var(--bd2)"/><text x="2" y="${y(0)+3}">0%</text>
  <line x1="${pad}" x2="${W-8}" y1="${y(-mx)}" y2="${y(-mx)}" stroke="var(--r)" stroke-dasharray="4 3"/><text x="${pad}" y="${y(-mx)-4}">Maximum loss −6%</text>${lines}</svg>
  <details class="pb-sub2"><summary>By firm and risk per trade</summary><table class="pb-t"><tr><th>Firm, phase 1</th><th>Target · max · day</th>${risks.map(r=>`<th>${r}%</th>`).join('')}</tr>`+
  D.pass_table.map(f=>`<tr><td>${esc(f.firm)}</td><td>${f.target_pct} · ${f.max_pct} · ${f.daily_pct}%</td>${risks.map(r=>`<td title="Breach ${pct(f.odds[r].fail,0)}">${chip(f.odds[r].pass)}</td>`).join('')}</tr>`).join('')+'</table></details>';
}
function regime(){
 const G=D.regime;
 if(!G.horizons||!G.horizons.length){$('regime').innerHTML=`<div class="pb-big"><span class="dot" style="background:var(--dim2)"></span><div><b>${esc(G.verdict)}</b><p>${esc(G.detail||'')}</p></div></div>`;return}
 const col=G.favoured==='LONG'?'var(--g)':G.favoured==='SHORT'?'var(--r)':'var(--a)',vp=G.vol_percentile;
 $('rg-note').textContent=`Price ${n2(G.price)} · 200-day ${n2(G.ma200)}`;
 $('regime').innerHTML=`<div class="pb-big"><span class="dot" style="background:${col}"></span><div><b>${esc(G.verdict)}</b><p>Favoured side: ${G.favoured==='SHORT'?'short':G.favoured==='LONG'?'long':'none'}. Against it needs an A+ grade and half size.</p></div></div>
  <div class="pb-hz">${G.horizons.map(h=>`<div><div class="l">${h.label}</div><div class="v ${h.sign>0?'up':'dn'}">${h.return_pct>0?'+':''}${h.return_pct}%</div></div>`).join('')}</div>
  <div class="pb-row"><span>Volatility ${n2(G.vol20_ann_pct,0)}% a year, calmer than ${pct(vp,0)} of the past year</span><span class="pb-tag ${G.vol_mult<1?'a':'g'}">${G.vol_mult<1?'Half size':'Full size'}</span></div>
  <div class="pb-meter"><i style="width:${100*vp}%;background:${vp>=.8?'var(--r)':vp<=.2?'var(--b)':'var(--g)'}"></i><span class="tick" style="left:20%"></span><span class="tick" style="left:80%"></span></div>`;
}
function rules(){
 $('rules').innerHTML=D.principles.map(p=>`<div class="pb-rule"><div><div class="who">${esc(p.who)}</div><div class="k">${esc(p.kind)} · ${esc(p.where)} · ${esc(p.status)}</div></div>
 <div class="idea">${esc(p.idea)}</div><div class="rl">${esc(p.rule)}</div><a href="${esc(p.source)}" target="_blank" rel="noopener">Source</a></div>`).join('');
}
function draw(){strip();accounts();edgeLab();odds();regime();rules();$('asof').textContent='Updated '+new Date(D.asof*1000).toLocaleString('en-GB')}
function load(fresh){return fetch('/api/playbook'+(fresh?'?fresh=1':'')).then(r=>r.json()).then(d=>{D=d;draw()}).catch(()=>{$('asof').textContent='The playbook could not be loaded.'})}
function post(body,errEl){return fetch('/api/playbook/account',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  .then(r=>r.json()).then(d=>{if(d.ok===false){if(errEl)errEl.textContent=d.error;return}D=d;draw()}).catch(()=>{if(errEl)errEl.textContent='Could not save.'})}
$('addBtn').onclick=()=>{ADDING=!ADDING;OPEN=null;accounts()};
document.addEventListener('click',e=>{
 const rm=e.target.closest('[data-remove]');if(rm){if(confirm('Remove '+rm.dataset.name+' from the risk room?'))post({action:'remove',id:rm.dataset.remove});return}
 const tr=e.target.closest('tr.row');if(tr){OPEN=OPEN===tr.dataset.id?null:tr.dataset.id;ADDING=false;accounts()}});
document.addEventListener('submit',e=>{const f=e.target;e.preventDefault();const v={};new FormData(f).forEach((x,k)=>v[k]=x);const err=f.querySelector('.pb-err');
 if(f.id==='addForm'){post({action:'add',firm:v.firm,size:+v.size,name:v.name},err).then(()=>{if(!err.textContent){ADDING=false;accounts()}});return}
 if(f.dataset.id)post({id:f.dataset.id,fields:v},err).then(()=>{if(!err.textContent){OPEN=null;accounts()}})});
load();setInterval(()=>load(false),120000);
</script></body></html>"""
