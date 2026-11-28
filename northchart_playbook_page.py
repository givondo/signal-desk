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
.pb-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,170px),1fr));gap:10px;margin-bottom:12px}
.pb-kpi{background:var(--p1);border:1px solid var(--bd);border-radius:12px;padding:12px 14px}
.pb-kpi .l{font-size:11.5px;color:var(--dim);font-weight:600}
.pb-kpi .v{font:700 22px var(--nc-mono);margin-top:4px;letter-spacing:-.02em}
.pb-kpi .s{font-size:11.5px;color:var(--dim);margin-top:2px}
.pb-accts{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,250px),1fr));gap:10px}
.pb-acct{background:var(--p1);border:1px solid var(--bd);border-radius:14px;padding:14px;display:flex;flex-direction:column;gap:8px}
.pb-acct .t{display:flex;justify-content:space-between;align-items:center;gap:8px}
.pb-acct .n{font-weight:700}
.pb-tag{font:600 11px var(--nc-font);padding:3px 8px;border-radius:99px;background:var(--p3);color:var(--dim);white-space:nowrap}
.pb-tag.g{background:var(--gt);color:var(--g)}.pb-tag.a{background:var(--at);color:var(--a)}.pb-tag.r{background:var(--rt);color:var(--r)}.pb-tag.b{background:var(--bt);color:var(--b)}
.pb-meter{height:8px;border-radius:99px;background:var(--p3);overflow:hidden;position:relative}
.pb-meter i{position:absolute;inset:0 auto 0 0;border-radius:99px}
.pb-meter .tick{position:absolute;top:-2px;bottom:-2px;width:1px;background:var(--bd2)}
.pb-row{display:flex;justify-content:space-between;font-size:12.5px;color:var(--dim)}.pb-row b{color:var(--tx);font:600 12.5px var(--nc-mono)}
.pb-add{border-style:dashed}.pb-add label{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--dim)}
.pb-add select,.pb-add input{background:var(--p2);border:1px solid var(--bd);color:var(--tx);border-radius:8px;padding:7px 9px;font:500 13px var(--nc-font)}
.pb-link{background:none;border:0;color:var(--r);font:600 12px var(--nc-font);cursor:pointer;padding:6px 0 0}
.pb-acct details{font-size:12.5px}.pb-acct summary{cursor:pointer;color:var(--dim);font-weight:600}
.pb-form{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:8px}
.pb-form label{font-size:11px;color:var(--dim);display:flex;flex-direction:column;gap:3px}
.pb-form input,.pb-form select{padding:6px 8px;border-radius:8px;border:1px solid var(--bd2);background:var(--p2);color:var(--tx);font:600 12.5px var(--nc-mono)}
.pb-btn{grid-column:1/-1;padding:7px 10px;border-radius:8px;border:1px solid var(--bd2);background:var(--tx);color:var(--p1);font:600 12.5px var(--nc-font);cursor:pointer}
.pb-grid2{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:12px}
@media(max-width:1000px){.pb-grid2{grid-template-columns:1fr}}
.pb-verdict{display:flex;gap:12px;align-items:flex-start;padding:12px 14px;border-radius:12px;background:var(--p2);border:1px solid var(--bd);margin-bottom:12px}
.pb-verdict b{font-size:15px}.pb-verdict p{margin:3px 0 0;font-size:12.5px;color:var(--dim)}
.pb-dot{width:10px;height:10px;border-radius:99px;margin-top:5px;flex:none}
table.pb-t{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
table.pb-t th{font-size:11px;color:var(--dim);font-weight:600;text-align:right;padding:7px 8px;border-bottom:1px solid var(--bd)}
table.pb-t td{text-align:right;padding:7px 8px;border-bottom:1px solid var(--bd);font-family:var(--nc-mono)}
table.pb-t th:first-child,table.pb-t td:first-child{text-align:left;font-family:var(--nc-font)}
table.pb-t tr:last-child td{border-bottom:0}
.pb-chip{display:inline-block;min-width:46px;padding:3px 6px;border-radius:6px;font-weight:700}
.pb-hz{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,110px),1fr));gap:8px;margin:12px 0}
.pb-hz div{background:var(--p2);border:1px solid var(--bd);border-radius:10px;padding:10px;text-align:center}
.pb-hz .l{font-size:11px;color:var(--dim);font-weight:600}.pb-hz .v{font:700 16px var(--nc-mono);margin-top:3px}
.pb-rules{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:10px}
.pb-rule{background:var(--p1);border:1px solid var(--bd);border-radius:14px;padding:14px;font-size:12.8px;display:flex;flex-direction:column;gap:6px}
.pb-rule .who{font-weight:700;font-size:13.5px}.pb-rule .k{font-size:11px;color:var(--dim)}
.pb-rule .idea{color:var(--dim)}.pb-rule .rl{border-left:3px solid var(--gold);padding-left:9px}
.pb-rule a{color:var(--b);font-size:11.5px;text-decoration:none}.pb-rule a:hover{text-decoration:underline}
.up{color:var(--g)}.dn{color:var(--r)}
svg text{font-family:var(--nc-font);fill:var(--dim);font-size:10.5px}
.pb-note{font-size:12px;color:var(--dim);margin-top:8px}
.pb-err{color:var(--r);font-size:12.5px;margin-top:6px}
</style></head><body><!--NC:NAV-->
<main class="pb">
<div class="pb-head"><div><h1>Playbook</h1>
<p class="pb-sub">What the best funds do about risk, run on your own accounts: a risk room with a drawdown ladder (the multi-manager model), an edge lab that judges your trades by statistics (Renaissance, Thorp), the odds of passing each firm's evaluation, and gold's trend and volatility regime (AQR, Man AHL).</p></div>
<div class="pb-sub" id="asof">Loading…</div></div>

<section class="pb-sec"><div class="pb-sechead"><h2>Risk room</h2><span class="pb-sub" id="rr-note"></span></div>
<div class="pb-kpis" id="rr-kpis"></div>
<div class="pb-accts" id="rr-accts"></div>
<p class="pb-note">Ladder: full size inside the first quarter of an account's maximum loss, half size up to half, quarter size up to three quarters, then stop. Edit an account's balance and equity after each session; the floors follow each firm's own daily rule.</p>
</section>

<section class="pb-sec pb-grid2">
<div class="pb-card"><div class="pb-sechead"><h2>Edge lab</h2><span class="pb-sub" id="edge-src"></span></div>
<div id="edge-verdict"></div><div class="pb-kpis" id="edge-kpis"></div><div id="desk-edge"></div></div>
<div class="pb-card"><div class="pb-sechead"><h2>Odds of passing</h2><span class="pb-sub" id="odds-src"></span></div>
<div id="odds-chart"></div><table class="pb-t" id="odds-table"></table>
<p class="pb-note">Each run draws trades from the sample, stops the day at your 0.5% daily stop, and ends at the firm's target or its daily or maximum loss.</p></div>
</section>

<section class="pb-sec pb-card"><div class="pb-sechead"><h2>Gold regime</h2><span class="pb-sub" id="rg-note"></span></div>
<div id="rg-verdict"></div><div class="pb-hz" id="rg-hz"></div><div id="rg-vol"></div></section>

<section class="pb-sec"><div class="pb-sechead"><h2>Rules from the best</h2><span class="pb-sub">Each idea, where it came from, and the rule Northcharts enforces</span></div>
<div class="pb-rules" id="rules"></div></section>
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

function riskRoom(){
 const R=D.risk_room;
 $('rr-kpis').innerHTML=
  kpi('Accounts trading',`${R.trading}/${R.accounts.length}`,R.trading?'':(R.accounts.length?'None bought yet':'No accounts yet'))+
  kpi('Combined risk per trade',usd(R.combined_risk_usd),R.accounts.length>1?`${n2(R.combined_risk_pct_of_capital,3)}% of ${usd(R.capital)}; all ${R.accounts.length} take the same trade`:R.accounts.length?`${n2(R.combined_risk_pct_of_capital,3)}% of ${usd(R.capital)}`:'Add an account to start')+
  kpi('Losses before first breach',R.losses_before_first_breach??'n/a',R.tightest?`Tightest: ${esc(R.tightest)}`:'')+
  kpi('Your limits',`${R.plan.risk_pct}% · ${R.plan.daily_stop_pct}% · ${R.plan.weekly_stop_pct}%`,'Per trade · day · week');
 const flags=[];if(R.prebuy.length)flags.push('Pre-buy a replacement for '+R.prebuy.join(', '));if(R.stopped.length)flags.push('Stopped: '+R.stopped.join(', '));
 $('rr-note').textContent=flags.join(' · ')||'No account near its limits.';
 const firms=Object.keys(D.firms||{}), sizes=[5000,10000,25000,50000,100000,200000];
 const addCard=`<form class="pb-acct pb-add" id="pb-add"><div class="t"><span class="n">${R.accounts.length?'Add an account':'Add your first prop account'}</span></div>
  <p class="pb-note" style="margin:0">${R.accounts.length?'Another evaluation or funded account.':'The risk room sizes every trade from each firm\'s own loss rules.'}</p>
  <label>Firm<select name="firm">${firms.map(f=>`<option>${esc(f)}</option>`).join('')}</select></label>
  <label>Size<select name="size">${sizes.map(z=>`<option value="${z}"${z===25000?' selected':''}>$${z/1000}K</option>`).join('')}</select></label>
  <label>Name (optional)<input name="name" maxlength="40" placeholder="For example FTMO Swing"></label>
  <button class="pb-btn" type="submit">Add account</button><div class="pb-err"></div></form>`;
 $('rr-accts').innerHTML=R.accounts.map(a=>{
  const used=a.max_loss_used, L=a.ladder, col=L.mult>=1?'var(--g)':L.mult>0?'var(--a)':'var(--r)';
  const ph={'Planned':'','Phase 1':'b','Phase 2':'b','Funded':'g','Breached':'r'}[a.phase]||'';
  const tgt=a.target?`<div class="pb-row"><span>Target ${a.target.pct}% (${usd(a.target.level)})</span><b>${a.target.to_go>0?usd(a.target.to_go)+' to go':'reached'}</b></div><div class="pb-meter"><i style="width:${100*a.target.progress}%;background:var(--b)"></i></div>`:'';
  return `<div class="pb-acct"><div class="t"><span class="n">${esc(a.name)}</span><span class="pb-tag ${ph}">${esc(a.phase)}</span></div>
  <div class="pb-row"><span>${esc(a.firm)} · ${a.rules.daily_pct}% day · ${a.rules.max_pct}% max</span><b>${usd(a.equity)}</b></div>
  <div class="pb-row"><span>Maximum loss used</span><b>${pct(used,0)}</b></div>
  <div class="pb-meter" title="${esc(L.why)}"><i style="width:${Math.max(2,100*used)}%;background:${col}"></i><span class="tick" style="left:25%"></span><span class="tick" style="left:50%"></span><span class="tick" style="left:75%"></span></div>
  <div class="pb-row"><span>Size now</span><span class="pb-tag ${tone(L.mult)}" title="${esc(L.why)}">${esc(L.label)}${L.mult>0&&L.mult<1?' ('+L.mult+'×)':''}</span></div>
  <div class="pb-row"><span>Headroom to the ${a.binding} floor</span><b>${usd(a.headroom)}</b></div>
  <div class="pb-row"><span>Full-size losses left</span><b>${a.trades_left}</b></div>
  <div class="pb-row"><span>Risk per trade now</span><b>${usd(a.risk_per_trade_usd,2)}</b></div>${tgt}
  <details><summary>Update after a session</summary><form class="pb-form" data-id="${esc(a.id)}">
   <label>Phase<select name="phase">${D.phases.map(p=>`<option${p===a.phase?' selected':''}>${p}</option>`).join('')}</select></label>
   <label>Balance<input name="balance" type="number" step="0.01" value="${a.balance}"></label>
   <label>Equity<input name="equity" type="number" step="0.01" value="${a.equity}"></label>
   <label>Start-of-day balance<input name="day_start" type="number" step="0.01" value="${a.day_start}"></label>
   <button class="pb-btn" type="submit">Save</button><div class="pb-err"></div></form>
   <p class="pb-note">${esc(a.role)}. ${esc(a.rules.note)} Payouts: ${esc(a.rules.payout)}.</p>
   <button class="pb-link" type="button" data-remove="${esc(a.id)}" data-name="${esc(a.name)}">Remove this account</button></details></div>`}).join('')+addCard;
}

function edgeLab(){
 const E=D.edge, col={'Validated':'var(--g)','Edge looks real':'var(--g)','Promising, not proven':'var(--a)','Too early':'var(--a)','No edge yet':'var(--r)','No trades yet':'var(--dim2)'}[E.verdict]||'var(--dim)';
 $('edge-src').textContent=`From ${D.edge_source}: ${E.n} closed trades`;
 $('edge-verdict').innerHTML=`<div class="pb-verdict"><span class="pb-dot" style="background:${col}"></span><div><b>${esc(E.verdict)}</b><p>${esc(E.detail)}</p></div></div>`;
 $('edge-kpis').innerHTML=E.n?(
  kpi('Win rate',pct(E.win_rate),`Renaissance: about 50.75%`)+
  kpi('Payoff',n2(E.payoff),`Avg win ${n2(E.avg_win_r)}R · avg loss ${n2(E.avg_loss_r)}R`)+
  kpi('Expectancy',`${n2(E.expectancy_r,3)}R`,`95% band ${n2(E.ci95[0],2)} to ${n2(E.ci95[1],2)}`,E.expectancy_r>0?'up':'dn')+
  kpi('Chance the edge is real',pct(E.p_edge_positive,0),`t ${n2(E.t_stat)} · bootstrap`)+
  kpi('Profit factor',n2(E.profit_factor),`SQN ${n2(E.sqn)}`)+
  kpi('Kelly',E.kelly==null?'n/a':pct(E.kelly),E.kelly_quarter_pct!=null?`Quarter Kelly ${n2(E.kelly_quarter_pct,2)}% · you risk 0.25%`:'')+
  kpi('Progress to validation',`${E.n}/${E.gate}`,`Plan: judge at ${E.min_trades}, buy at ${E.gate}`)
 ):kpi('Closed trades','0','Journal trades appear here automatically')+(D.plan_edge?kpi('Plan: win rate',pct(D.plan_edge.win_rate),'Assumed until real trades')+kpi('Plan: expectancy',`${n2(D.plan_edge.expectancy_r,2)}R`,`Payoff ${n2(D.plan_edge.payoff)} · Kelly ${pct(D.plan_edge.kelly)}`)+kpi('Plan: chance the edge is real',pct(D.plan_edge.p_edge_positive,0),'If 100 trades matched the plan'):'');
 const de=D.desk_edge;
 $('desk-edge').innerHTML=de?`<p class="pb-note">The desk's own paper record (${de.n} trades): win rate ${pct(de.win_rate)}, expectancy ${n2(de.expectancy_r,3)}R, chance the edge is real ${pct(de.p_edge_positive,0)}. The pass odds use it until your journal has ${E.min_trades} trades.</p>`:'';
}

function odds(){
 const O=D.pass_odds;
 $('odds-src').textContent='Sample: '+D.edge_sample;
 const P=O.paths||[], W=560,H=210,pad=28, maxN=Math.max(10,...P.map(p=>p.length)), tgt=6, mx=6;
 const x=i=>pad+(W-pad-8)*i/(maxN-1), y=v=>8+(H-26)*(1-(v+mx)/(tgt+mx));
 const lines=P.map(p=>{const last=p[p.length-1],c=last>=tgt?'var(--g)':last<=-mx+0.001||p.some(v=>v<=-mx)?'var(--r)':'var(--dim2)';
  return `<polyline fill="none" stroke="${c}" stroke-opacity=".35" stroke-width="1.2" points="${p.map((v,i)=>x(i).toFixed(1)+','+y(Math.max(-mx,Math.min(tgt,v))).toFixed(1)).join(' ')}"/>`}).join('');
 $('odds-chart').innerHTML=`<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Simulated FundingPips phase 1 paths">
  <line x1="${pad}" x2="${W-8}" y1="${y(tgt)}" y2="${y(tgt)}" stroke="var(--g)" stroke-dasharray="4 3"/><text x="${pad}" y="${y(tgt)+13}">Target +6%</text>
  <line x1="${pad}" x2="${W-8}" y1="${y(0)}" y2="${y(0)}" stroke="var(--bd2)"/><text x="2" y="${y(0)+3}">0%</text>
  <line x1="${pad}" x2="${W-8}" y1="${y(-mx)}" y2="${y(-mx)}" stroke="var(--r)" stroke-dasharray="4 3"/><text x="${pad}" y="${y(-mx)-4}">Maximum loss −6%</text>
  ${lines}<text x="${W-150}" y="${H-4}">trades →</text></svg>
  <div class="pb-kpis" style="margin-top:8px">${kpi('FundingPips phase 1: pass',pct(O.pass,0),O.median_trades?`Median ${O.median_trades} trades, about ${O.median_weeks} weeks`:'','up')}${kpi('Breach',pct(O.fail,0),'Daily or maximum loss','dn')}${kpi('Still open',pct(O.open,0),'after 400 trades')}</div>`;
 const risks=Object.keys(D.pass_table[0].odds);
 const chip=v=>{const c=v>=.6?'var(--gt)':v>=.4?'var(--at)':'var(--rt)',t=v>=.6?'var(--g)':v>=.4?'var(--a)':'var(--r)';return `<span class="pb-chip" style="background:${c};color:${t}">${pct(v,0)}</span>`};
 $('odds-table').innerHTML=`<tr><th>Firm, phase 1</th><th>Target · max · day</th>${risks.map(r=>`<th>${r}% risk</th>`).join('')}</tr>`+
  D.pass_table.map(f=>`<tr><td>${esc(f.firm)}</td><td>${f.target_pct}% · ${f.max_pct}% · ${f.daily_pct}%</td>${risks.map(r=>`<td title="Breach ${pct(f.odds[r].fail,0)} · median ${f.odds[r].median_trades??'n/a'} trades">${chip(f.odds[r].pass)}</td>`).join('')}</tr>`).join('');
}

function regime(){
 const G=D.regime;
 if(!G.horizons||!G.horizons.length){$('rg-verdict').innerHTML=`<div class="pb-verdict"><span class="pb-dot" style="background:var(--dim2)"></span><div><b>${esc(G.verdict)}</b><p>${esc(G.detail||'')}</p></div></div>`;return}
 const col=G.favoured==='LONG'?'var(--g)':G.favoured==='SHORT'?'var(--r)':'var(--a)';
 $('rg-note').textContent=`Daily closes, ${G.bars} days · price ${n2(G.price)}`;
 $('rg-verdict').innerHTML=`<div class="pb-verdict"><span class="pb-dot" style="background:${col}"></span><div><b>${esc(G.verdict)} · favoured side ${esc(G.favoured)}</b><p>${esc(G.detail)}</p></div></div>`;
 $('rg-hz').innerHTML=G.horizons.map(h=>`<div><div class="l">${h.label} return</div><div class="v ${h.sign>0?'up':'dn'}">${h.return_pct>0?'+':''}${h.return_pct}%</div></div>`).join('');
 const vp=G.vol_percentile;
 $('rg-vol').innerHTML=`<div class="pb-row" style="margin-bottom:6px"><span>20-day volatility ${n2(G.vol20_ann_pct,1)}% a year · ${pct(vp,0)} of the past year was calmer</span><span class="pb-tag ${G.vol_mult<1?'a':'g'}">${G.vol_mult<1?'Half size':'Full size'}</span></div>
  <div class="pb-meter"><i style="width:${100*vp}%;background:${vp>=.8?'var(--r)':vp<=.2?'var(--b)':'var(--g)'}"></i><span class="tick" style="left:20%"></span><span class="tick" style="left:80%"></span></div>
  <p class="pb-note">${esc(G.vol_note)}${G.ma200?` The 200-day average is ${n2(G.ma200)}; price is ${G.above_ma200?'above':'below'} it (Paul Tudor Jones' defensive line).`:''}</p>`;
}

function rules(){
 $('rules').innerHTML=D.principles.map(p=>`<div class="pb-rule"><div><div class="who">${esc(p.who)}</div><div class="k">${esc(p.kind)} · ${esc(p.where)} · ${esc(p.status)}</div></div>
 <div class="idea">${esc(p.idea)}</div><div class="rl">${esc(p.rule)}</div><a href="${esc(p.source)}" target="_blank" rel="noopener">Source</a></div>`).join('');
}

function draw(){riskRoom();edgeLab();odds();regime();rules();$('asof').textContent='Updated '+new Date(D.asof*1000).toLocaleString('en-GB')}
function load(fresh){return fetch('/api/playbook'+(fresh?'?fresh=1':'')).then(r=>r.json()).then(d=>{D=d;draw()}).catch(()=>{$('asof').textContent='The playbook could not be loaded.'})}
function post(body,errEl){return fetch('/api/playbook/account',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  .then(r=>r.json()).then(d=>{if(d.ok===false){if(errEl)errEl.textContent=d.error;return}D=d;draw()}).catch(()=>{if(errEl)errEl.textContent='Could not save.'})}
document.addEventListener('submit',e=>{const a=e.target.closest('form.pb-add');if(!a)return;e.preventDefault();
 const v={};new FormData(a).forEach((x,k)=>v[k]=x);post({action:'add',firm:v.firm,size:+v.size,name:v.name},a.querySelector('.pb-err'))});
document.addEventListener('click',e=>{const b=e.target.closest('[data-remove]');if(!b)return;
 if(confirm('Remove '+b.dataset.name+' from the risk room?'))post({action:'remove',id:b.dataset.remove})});
document.addEventListener('submit',e=>{const f=e.target.closest('form.pb-form');if(!f)return;e.preventDefault();
 const fields={};new FormData(f).forEach((v,k)=>fields[k]=v);
 fetch('/api/playbook/account',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:f.dataset.id,fields})})
  .then(r=>r.json()).then(d=>{if(d.ok===false){f.querySelector('.pb-err').textContent=d.error;return}D=d;draw()})
  .catch(()=>{f.querySelector('.pb-err').textContent='Could not save.'})});
load();setInterval(()=>load(false),120000);
</script></body></html>"""
