"""Northcharts Screener: rule-based ranking of US stocks, ETFs, gold and crypto, with risk-based sizing.

Research tool, not advice. Each score is the sum of five published factors, each row shows
the reasons behind its number, and position sizes come from the user's own risk settings.
Stdlib only.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

FIELDS = ["close", "change", "SMA20", "SMA50", "SMA200", "RSI", "ATR", "Perf.1M", "Perf.3M", "Perf.6M",
          "Perf.Y", "Volatility.M", "price_52_week_high", "price_52_week_low",
          "relative_volume_10d_calc", "average_volume_10d_calc", "price_earnings_ttm", "market_cap_basic"]

# (TradingView symbol, display name, group)
UNIVERSE = [
    ("NASDAQ:AAPL", "Apple", "US stocks"), ("NASDAQ:MSFT", "Microsoft", "US stocks"),
    ("NASDAQ:NVDA", "Nvidia", "US stocks"), ("NASDAQ:GOOGL", "Alphabet", "US stocks"),
    ("NASDAQ:AMZN", "Amazon", "US stocks"), ("NASDAQ:META", "Meta", "US stocks"),
    ("NASDAQ:TSLA", "Tesla", "US stocks"), ("NASDAQ:AVGO", "Broadcom", "US stocks"),
    ("NASDAQ:AMD", "AMD", "US stocks"), ("NASDAQ:NFLX", "Netflix", "US stocks"),
    ("NASDAQ:COST", "Costco", "US stocks"), ("NYSE:JPM", "JPMorgan", "US stocks"),
    ("NYSE:V", "Visa", "US stocks"), ("NYSE:LLY", "Eli Lilly", "US stocks"),
    ("NYSE:XOM", "Exxon Mobil", "US stocks"), ("NYSE:BRK.B", "Berkshire Hathaway", "US stocks"),
    ("NYSE:UNH", "UnitedHealth", "US stocks"), ("NASDAQ:WMT", "Walmart", "US stocks"),
    ("NASDAQ:PLTR", "Palantir", "US stocks"), ("NYSE:GE", "GE Aerospace", "US stocks"),
    ("AMEX:SPY", "S&P 500 ETF", "ETFs"), ("NASDAQ:QQQ", "Nasdaq 100 ETF", "ETFs"),
    ("AMEX:VTI", "Total US market ETF", "ETFs"), ("AMEX:IWM", "Russell 2000 ETF", "ETFs"),
    ("AMEX:XLK", "Technology ETF", "ETFs"), ("AMEX:XLE", "Energy ETF", "ETFs"),
    ("AMEX:XLF", "Financials ETF", "ETFs"), ("AMEX:XLV", "Health care ETF", "ETFs"),
    ("NASDAQ:SMH", "Semiconductor ETF", "ETFs"), ("NASDAQ:TLT", "20+ year Treasury ETF", "ETFs"),
    ("AMEX:GLD", "Gold ETF (GLD)", "Gold and metals"), ("AMEX:IAU", "Gold ETF (IAU)", "Gold and metals"),
    ("AMEX:SLV", "Silver ETF", "Gold and metals"), ("AMEX:GDX", "Gold miners ETF", "Gold and metals"),
    ("OANDA:XAUUSD", "Gold spot", "Gold and metals"), ("TVC:SILVER", "Silver spot", "Gold and metals"),
    ("BINANCE:BTCUSDT", "Bitcoin", "Crypto"), ("BINANCE:ETHUSDT", "Ethereum", "Crypto"),
    ("BINANCE:SOLUSDT", "Solana", "Crypto"), ("BINANCE:BNBUSDT", "BNB", "Crypto"),
    ("BINANCE:XRPUSDT", "XRP", "Crypto"), ("NASDAQ:IBIT", "Bitcoin ETF (IBIT)", "Crypto"),
]
BENCHMARK = "AMEX:SPY"

RULES = [
    {"key": "trend", "max": 30, "rule": "Price above the 200-day average (15), 50-day above the 200-day (10), price above the 50-day (5)."},
    {"key": "momentum", "max": 25, "rule": "12-1 momentum (1-year return minus the last month) scaled to 15 at +40%; 3-month return scaled to 10 at +15%."},
    {"key": "quality", "max": 20, "rule": "Risk-adjusted trend: 6-month return divided by monthly volatility, full marks at 8 or more."},
    {"key": "position", "max": 15, "rule": "Distance below the 52-week high: within 5% scores 15, within 12% scores 9, within 25% scores 4."},
    {"key": "timing", "max": 10, "rule": "RSI 45 to 68 scores 10 (healthy); 68 to 78 scores 5 (extended); outside that scores 0."},
]
CACHE_SECONDS = 300
_cache = {"at": 0.0, "data": None}
_lock = threading.Lock()


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def score(f: dict) -> dict:
    """Score one instrument from its fields. Pure: no network, no clock."""
    close, s50, s200 = _num(f.get("close")), _num(f.get("SMA50")), _num(f.get("SMA200"))
    rsi, p1, p3, p6, py = (_num(f.get(k)) for k in ("RSI", "Perf.1M", "Perf.3M", "Perf.6M", "Perf.Y"))
    vol, hi = _num(f.get("Volatility.M")), _num(f.get("price_52_week_high"))
    parts, reasons, missing = {}, [], []

    t = 0
    if None in (close, s50, s200):
        missing.append("moving averages")
    else:
        if close > s200:
            t += 15; reasons.append("Above its 200-day average")
        else:
            reasons.append("Below its 200-day average")
        if s50 > s200:
            t += 10; reasons.append("50-day above 200-day")
        if close > s50:
            t += 5
    parts["trend"] = t

    m = 0.0
    if py is None and p3 is None:
        missing.append("returns")
    else:
        if py is not None:
            mom121 = py - (p1 or 0)
            m += _clamp(mom121 / 40.0) * 15
            reasons.append(f"12-1 momentum {mom121:+.0f}%")
        if p3 is not None:
            m += _clamp(p3 / 15.0) * 10
    parts["momentum"] = round(m, 1)

    q = 0.0
    if p6 is None or not vol:
        missing.append("volatility")
    else:
        ratio = p6 / vol
        q = _clamp(ratio / 8.0) * 20
        reasons.append(f"Return per unit of volatility {ratio:.1f}")
    parts["quality"] = round(q, 1)

    pos = 0
    if close is None or not hi:
        missing.append("52-week high")
    else:
        dd = (hi - close) / hi * 100
        pos = 15 if dd <= 5 else 9 if dd <= 12 else 4 if dd <= 25 else 0
        reasons.append(f"{dd:.0f}% below the 52-week high")
    parts["position"] = pos

    tm = 0
    if rsi is None:
        missing.append("RSI")
    else:
        tm = 10 if 45 <= rsi <= 68 else 5 if 68 < rsi <= 78 else 0
        reasons.append(f"RSI {rsi:.0f}" + (" (stretched)" if rsi > 78 else " (weak)" if rsi < 45 else ""))
    parts["timing"] = tm

    total = round(sum(parts.values()), 1)
    band = "Passes most rules" if total >= 70 else "Mixed" if total >= 45 else "Fails most rules"
    return {"score": total, "band": band, "parts": parts, "reasons": reasons, "missing": missing}


def fetch_fields(symbol: str, timeout: float = 8.0) -> dict:
    qs = urllib.parse.urlencode({"symbol": symbol, "fields": ",".join(FIELDS), "no_404": "true"})
    req = urllib.request.Request(f"https://scanner.tradingview.com/symbol?{qs}",
                                 headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore")) or {}


def screen(fetch=fetch_fields, universe=None, now=None, workers=8) -> dict:
    """Fetch (in parallel) and score the universe. A symbol that fails is listed in `errors`, never guessed."""
    uni = universe or UNIVERSE

    def one(item):
        symbol = item[0]
        try:
            return item, fetch(symbol), None
        except Exception as exc:  # network or parse failure for this symbol only
            return item, None, type(exc).__name__

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results = list(pool.map(one, uni))
    bench = next((f for (s, _, _), f, _ in results if s == BENCHMARK and f), None)
    bench3 = _num((bench or {}).get("Perf.3M"))
    rows, errors = [], []
    for (symbol, name, group), f, err in results:
        if err or not f or _num(f.get("close")) is None:
            errors.append({"symbol": symbol, "error": err or "no data"})
            continue
        s = score(f)
        p3 = _num(f.get("Perf.3M"))
        rows.append({"symbol": symbol, "ticker": symbol.split(":")[-1], "name": name, "group": group,
                     "close": f.get("close"), "change": _num(f.get("change")), "perf1m": _num(f.get("Perf.1M")),
                     "perf3m": p3, "perf1y": _num(f.get("Perf.Y")), "rsi": _num(f.get("RSI")),
                     "atr": _num(f.get("ATR")), "vol": _num(f.get("Volatility.M")),
                     "rs3m": round(p3 - bench3, 1) if p3 is not None and bench3 is not None else None,
                     "pe": _num(f.get("price_earnings_ttm")), "relvol": _num(f.get("relative_volume_10d_calc")), **s})
    rows.sort(key=lambda r: (-r["score"], r["ticker"]))
    return {"asOf": int(now if now is not None else time.time()), "rows": rows, "errors": errors, "rules": RULES,
            "benchmark": BENCHMARK,
            "note": "Rule-based research screen, not investment advice. Scores describe trend, momentum and risk, not future returns."}


def size_position(account: float, risk_pct: float, price: float, atr: float, atr_mult: float = 2.0) -> dict:
    """Units to buy so that a stop at atr_mult x ATR below entry loses risk_pct of the account."""
    if not all(isinstance(v, (int, float)) and v > 0 for v in (account, risk_pct, price, atr, atr_mult)):
        return {"units": 0, "stop": None, "risk": 0.0, "value": 0.0}
    risk = account * risk_pct / 100.0
    stop_dist = atr * atr_mult
    units = risk / stop_dist
    return {"units": units, "stop": price - stop_dist, "risk": risk, "value": units * price}


def cached_screen() -> dict:
    with _lock:
        if _cache["data"] is not None and time.time() - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
    data = screen()
    with _lock:
        if data["rows"] or _cache["data"] is None:
            _cache.update(at=time.time(), data=data)
        return _cache["data"]


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Screener · Northcharts</title><!--NC:HEAD-->
<style>
.sc-wrap{max-width:1500px;margin:0 auto;padding:20px 20px 60px}
.sc-head{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;flex-wrap:wrap;margin-bottom:14px}
.sc-head h1{font-size:24px;font-weight:700;letter-spacing:-.02em;margin:0}
.sc-note{font-size:12.5px;color:var(--dim);margin:4px 0 0}
.sc-bar0{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:12px}
.sc-tabs{display:flex;gap:2px;padding:3px;border-radius:10px;background:var(--p2);border:1px solid var(--bd)}
.sc-tabs button{border:0;background:none;color:var(--dim);border-radius:7px;padding:6px 14px;font:600 13px var(--nc-font);cursor:pointer}
.sc-tabs button:hover{color:var(--tx)}
.sc-tabs button[aria-pressed=true]{background:var(--p1);color:var(--tx);box-shadow:0 1px 2px rgba(0,0,0,.25)}
.sc-risk{margin-left:auto;display:flex;gap:10px;align-items:center;font-size:12.5px;color:var(--dim)}
.sc-risk label{display:flex;align-items:center;gap:8px}
.sc-risk input{width:100px;padding:7px 10px;border-radius:9px;border:1px solid var(--bd2);background:var(--p2);color:var(--tx);font:600 13px var(--nc-font)}
.sc-card{background:var(--p1);border:1px solid var(--bd);border-radius:14px;overflow:auto}
table.sc{border-collapse:collapse;width:100%;min-width:1100px;font-size:13px;font-variant-numeric:tabular-nums}
table.sc th{text-align:right;font-size:11.5px;font-weight:600;color:var(--dim);padding:11px 12px;cursor:pointer;white-space:nowrap;border-bottom:1px solid var(--bd);position:sticky;top:0;background:var(--p1)}
table.sc th:hover{color:var(--tx)}
table.sc th:first-child,table.sc td:first-child,table.sc th.l,table.sc td.l{text-align:left}
table.sc td{padding:10px 12px;text-align:right;border-bottom:1px solid var(--bd);white-space:nowrap;vertical-align:middle}
table.sc tr:last-child td{border-bottom:0}
table.sc tbody tr:hover td{background:var(--p2)}
.sc-name{font-weight:650}.sc-sub{font-size:11.5px;color:var(--dim)}
.sc-score{display:inline-flex;align-items:center;gap:10px}
.sc-bar{display:inline-block;width:64px;height:5px;border-radius:3px;background:var(--p3);overflow:hidden}
.sc-bar i{display:block;height:100%;border-radius:3px}
.sc-score b{min-width:34px;text-align:right;font-size:14px}
.up{color:var(--g)}.dn{color:var(--r)}
.sc-why{color:var(--dim);font-size:12.5px;max-width:340px;overflow:hidden;text-overflow:ellipsis;text-align:left!important}
details.sc-rules{margin-top:16px;font-size:13px;color:var(--dim)}details.sc-rules summary{cursor:pointer;font-weight:600}details.sc-rules li{margin:5px 0}
</style></head><body><!--NC:NAV-->
<main class="sc-wrap">
<div class="sc-head"><div><h1>Screener</h1><p class="sc-note" id="note">Loading the screen…</p></div></div>
<div class="sc-bar0"><div class="sc-tabs" id="tabs"></div>
<div class="sc-risk"><label>Account (USD) <input id="acct" type="number" min="0" step="100"></label><label>Risk per trade % <input id="riskp" type="number" min="0" step="0.05"></label></div></div>
<div class="sc-card"><table class="sc"><thead><tr id="hd"></tr></thead><tbody id="tb"></tbody></table></div>
<details class="sc-rules"><summary>How the score and the size are worked out</summary><ul id="rules"></ul>
<p>Size: units = (account × risk %) ÷ (2 × ATR). The stop sits 2 ATR below the price, so hitting it loses your risk % of the account. Default risk is your desk rule of 0.25%.</p></details>
</main>
<script>
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=v=>v==null?'':`<span class="${v>=0?'up':'dn'}">${v>=0?'+':''}${v.toFixed(1)}%</span>`;
const num=(v,d=2)=>v==null?'':Number(v).toLocaleString('en-GB',{maximumFractionDigits:d});
const store={get:(k,d)=>{try{const v=localStorage.getItem(k);return v==null?d:JSON.parse(v)}catch(e){return d}},set:(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}}};
const COLS=[['name','Instrument'],['score','Score'],['close','Price'],['change','Day'],['perf1m','1M'],['perf3m','3M'],['rs3m','vs S&P 3M'],['perf1y','1Y'],['rsi','RSI'],['size','Size at your risk'],['why','Why']];
let D=null,group=store.get('sc-group','All'),sort='score',dir=-1;
const acct=document.getElementById('acct'),riskp=document.getElementById('riskp');
acct.value=store.get('sc-acct',10000);riskp.value=store.get('sc-risk',0.25);
function size(r){const a=+acct.value,p=+riskp.value;if(!(a>0&&p>0&&r.atr>0&&r.close>0))return null;const risk=a*p/100,dist=2*r.atr,u=risk/dist;return{u,stop:r.close-dist,val:u*r.close,risk}}
function draw(){
 const groups=['All',...new Set(D.rows.map(r=>r.group))];
 document.getElementById('tabs').innerHTML=groups.map(g=>`<button type="button" aria-pressed="${g===group}" data-g="${esc(g)}">${esc(g)}</button>`).join('');
 document.getElementById('hd').innerHTML=COLS.map(([k,l])=>`<th data-k="${k}"${k==='why'?' class="l"':''}>${l}${sort===k?(dir<0?' ↓':' ↑'):''}</th>`).join('');
 const rows=D.rows.filter(r=>group==='All'||r.group===group).sort((a,b)=>{const x=a[sort],y=b[sort];if(typeof x==='string')return dir*x.localeCompare(y);return dir*((x??-1e9)-(y??-1e9));});
 document.getElementById('tb').innerHTML=rows.map(r=>{const c=r.score>=70?'var(--g)':r.score>=45?'var(--a)':'var(--r)',z=size(r);
  return `<tr><td><div class="sc-name">${esc(r.ticker)}</div><div class="sc-sub">${esc(r.name)}</div></td>
  <td title="${esc(r.band)}"><span class="sc-score"><span class="sc-bar"><i style="width:${r.score}%;background:${c}"></i></span><b>${Math.round(r.score)}</b></span></td>
  <td>${num(r.close)}</td><td>${pct(r.change)}</td><td>${pct(r.perf1m)}</td><td>${pct(r.perf3m)}</td><td>${pct(r.rs3m)}</td><td>${pct(r.perf1y)}</td><td>${num(r.rsi,0)}</td>
  <td>${z?`<b>${num(z.u,z.u<10?3:0)}</b> <span class="sc-sub">units · $${num(z.val,0)} · stop ${num(z.stop)}</span>`:'<span class="sc-sub">no ATR</span>'}</td>
  <td class="sc-why" title="${esc(r.reasons.join('. '))}${r.missing.length?'. Missing: '+esc(r.missing.join(', ')):''}">${esc(r.reasons.filter(x=>!/^Above its 200|^50-day above/.test(x)).slice(0,2).join(' · '))}</td></tr>`}).join('')||'<tr><td colspan="11">No data loaded. Try again in a minute.</td></tr>';
 document.getElementById('note').textContent=`Updated ${new Date(D.asOf*1000).toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'})}`+(D.errors.length?` · ${D.errors.length} not loaded`:'');document.getElementById('note').title=D.note||'';
 document.getElementById('rules').innerHTML=D.rules.map(r=>`<li><b>${esc(r.key)}</b> (up to ${r.max}): ${esc(r.rule)}</li>`).join('');
}
document.addEventListener('click',e=>{const g=e.target.closest('[data-g]');if(g){group=g.dataset.g;store.set('sc-group',group);draw();return}
 const k=e.target.closest('th[data-k]');if(k&&!['why','size'].includes(k.dataset.k)){if(sort===k.dataset.k)dir=-dir;else{sort=k.dataset.k;dir=sort==='name'?1:-1}draw()}});
[acct,riskp].forEach(el=>el.addEventListener('input',()=>{store.set('sc-acct',+acct.value);store.set('sc-risk',+riskp.value);if(D)draw()}));
function load(){fetch('/api/screener').then(r=>r.json()).then(d=>{D=d;D.rows.forEach(r=>r.why='');draw()}).catch(()=>{document.getElementById('note').textContent='The screen could not be loaded.'})}
load();setInterval(load,300000);
</script></body></html>"""
