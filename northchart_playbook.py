"""Playbook: what the best funds do about risk, wired into Northcharts.

Four parts, each a plain function the page and the tests call:

* Risk room (``account_state``, ``risk_room``): every prop account's real headroom under its firm's own
  loss rules, and a drawdown ladder that cuts size the way multi-manager funds cut a portfolio
  manager's capital (Millennium halves capital at a 5% loss and stops the book at about 7.5%).
* Edge lab (``edge_stats``): win rate, payoff, expectancy with a confidence band, t-statistic,
  bootstrap probability that the edge is real, profit factor, SQN and the Kelly fraction (Thorp).
* Pass odds (``pass_odds``): a Monte Carlo of an evaluation phase (target against daily and maximum
  loss) from the trader's own R results, or the plan's assumptions until there are enough trades.
* Gold regime (``regime``): time-series momentum over 1, 3, 6 and 12 months (Moskowitz, Ooi and
  Pedersen, 2012) and a volatility check (Man AHL: risk-reward is worse after high-volatility months).

Standard library only, like the rest of the server. Sources are listed in ``PRINCIPLES`` and in
docs/PLAYBOOK.md.
"""

from __future__ import annotations

import json
import math
import os
import random
import threading
import time
import urllib.parse
import urllib.request

# ------------------------------------------------------------------ firms and accounts

# Loss rules as read on each firm's site (Northcharts Funded Trading Plan, Firm shortlist, 23 Nov 2026).
# daily_basis: "balance" = start-of-day balance; "max_balance_equity" = higher of start-of-day balance
# and equity (FundingPips); "prev_close_balance" = previous day's closing balance (Hola Prime).
FIRMS = {
    "FundingPips": {"programme": "2 Step Pro", "daily_pct": 3.0, "max_pct": 6.0, "targets": [6.0, 6.0],
                    "daily_basis": "max_balance_equity", "payout": "Weekly, 80%", "min_days": 0,
                    "note": "Tightest daily limit on this list. Swing add-on needed to hold overnight."},
    "FTMO": {"programme": "2-Step, Swing", "daily_pct": 5.0, "max_pct": 10.0, "targets": [10.0, 5.0],
             "daily_basis": "balance", "payout": "From day 14, then every 14 days, 80%", "min_days": 4,
             "note": "Daily limit resets from the midnight (CET) balance. Fee refunded with the first payout."},
    "FundedNext": {"programme": "Stellar 2-Step", "daily_pct": 5.0, "max_pct": 10.0, "targets": [8.0, 5.0],
                   "daily_basis": "balance", "payout": "After 21 days, then every 14, 80%", "min_days": 5,
                   "note": "3% maximum open risk once funded. No copying of any kind on funded accounts."},
    "Hola Prime": {"programme": "2-Step Prime", "daily_pct": 5.0, "max_pct": 10.0, "targets": [8.0, 5.0],
                   "daily_basis": "prev_close_balance", "payout": "Every 14 days, 80%", "min_days": 3,
                   "note": "Stop loss on every funded trade; 2% risk per trade idea; 2.5% payout fee."},
}

DEFAULT_ACCOUNTS = [
    {"id": "FP1", "name": "FundingPips 1", "firm": "FundingPips", "size": 25000, "role": "Lead, traded by hand"},
    {"id": "FP2", "name": "FundingPips 2", "firm": "FundingPips", "size": 25000, "role": "Copies FundingPips 1"},
    {"id": "FTMO", "name": "FTMO", "firm": "FTMO", "size": 25000, "role": "Same ideas, by hand"},
    {"id": "FN", "name": "FundedNext", "firm": "FundedNext", "size": 25000, "role": "Same ideas, by hand"},
    {"id": "HP", "name": "Hola Prime", "firm": "Hola Prime", "size": 25000, "role": "Same ideas, by hand"},
]
for _a in DEFAULT_ACCOUNTS:
    _a.update(phase="Planned", balance=_a["size"], equity=_a["size"], day_start=_a["size"])

PHASES = ["Planned", "Phase 1", "Phase 2", "Funded", "Breached"]
PLAN_RISK_PCT = 0.25          # Trading OS: 0.25% per trade
PLAN_DAILY_STOP_PCT = 0.5     # Trading OS: 0.5% a day
PLAN_WEEKLY_STOP_PCT = 1.5    # Trading OS: 1.5% a week

# Drawdown ladder, in the multi-manager style: share of the firm's maximum loss already used -> size.
LADDER = [
    (0.25, 1.0, "Full size", "Inside the first quarter of the maximum loss."),
    (0.50, 0.5, "Half size", "A quarter of the maximum loss is gone: halve size, as Millennium halves a "
                             "manager's capital after a 5% loss. Pre-buy this account's replacement now."),
    (0.75, 0.25, "Quarter size", "Half the maximum loss is gone: quarter size, A+ setups only."),
    (1.01, 0.0, "Stop", "Three quarters of the maximum loss is gone: stop trading this account, write the "
                        "review, and trade the others. This is the pod being shut, before the firm does it."),
]


def _num(v, default=None):
    try:
        f = float(v)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


def ladder_step(used_share: float) -> dict:
    """Size multiplier for the share (0..1) of the maximum loss already used."""
    u = max(0.0, used_share)
    for limit, mult, label, why in LADDER:
        if u < limit:
            return {"mult": mult, "label": label, "why": why}
    return {"mult": 0.0, "label": "Stop", "why": LADDER[-1][3]}


def account_state(acct: dict, risk_pct: float = PLAN_RISK_PCT) -> dict:
    """Headroom for one prop account under its firm's own rules.

    The binding floor is the higher of the daily floor and the static maximum-loss floor. Trades
    left is how many full-size losses at ``risk_pct`` fit above that floor.
    """
    firm = FIRMS.get(acct.get("firm"), FIRMS["FTMO"])
    size = _num(acct.get("size"), 25000.0)
    bal = _num(acct.get("balance"), size)
    eq = _num(acct.get("equity"), bal)
    day0 = _num(acct.get("day_start"), bal)
    basis = firm["daily_basis"]
    day_base = max(day0, eq) if basis == "max_balance_equity" else day0
    daily_floor = day_base - size * firm["daily_pct"] / 100
    max_floor = size * (1 - firm["max_pct"] / 100)
    floor = max(daily_floor, max_floor)
    binding = "daily" if daily_floor >= max_floor else "maximum"
    headroom = eq - floor
    max_loss = size * firm["max_pct"] / 100
    used = max(0.0, size - eq) / max_loss if max_loss else 0.0
    step = ladder_step(used)
    if acct.get("phase") == "Breached" or headroom <= 0:
        step = {"mult": 0.0, "label": "Breached",
                "why": "The firm's limit is hit. Replace this account within 7 days (plan rule)."}
    risk_usd = size * risk_pct / 100 * step["mult"]
    full_risk = size * risk_pct / 100
    phase = acct.get("phase") or "Planned"
    tgt = None
    if phase in ("Phase 1", "Phase 2"):
        tgt_pct = firm["targets"][0 if phase == "Phase 1" else 1]
        start = size  # targets are measured from the initial balance
        tgt = {"pct": tgt_pct, "level": round(start * (1 + tgt_pct / 100), 2),
               "to_go": round(start * (1 + tgt_pct / 100) - eq, 2),
               "progress": round(max(0.0, min(1.0, (eq - start) / (start * tgt_pct / 100))), 3)}
    return {
        "id": acct.get("id"), "name": acct.get("name"), "firm": acct.get("firm"), "phase": phase,
        "role": acct.get("role", ""), "size": size, "balance": round(bal, 2), "equity": round(eq, 2),
        "day_start": round(day0, 2),
        "rules": {"daily_pct": firm["daily_pct"], "max_pct": firm["max_pct"], "daily_basis": basis,
                  "targets": firm["targets"], "payout": firm["payout"], "note": firm["note"]},
        "daily_floor": round(daily_floor, 2), "max_floor": round(max_floor, 2), "floor": round(floor, 2),
        "binding": binding, "headroom": round(headroom, 2),
        "trades_left": int(max(0, headroom) // full_risk) if full_risk > 0 else 0,
        "max_loss_used": round(min(1.0, used), 3), "ladder": step,
        "risk_per_trade_usd": round(risk_usd, 2), "target": tgt,
        "prebuy": used >= 0.5 and phase != "Breached",
    }


def risk_room(accounts: list, risk_pct: float = PLAN_RISK_PCT) -> dict:
    """All accounts together. They take the same trades, so they are one combined position."""
    states = [account_state(a, risk_pct) for a in accounts]
    live = [s for s in states if s["phase"] not in ("Breached",)]
    combined = round(sum(s["risk_per_trade_usd"] for s in live), 2)
    tightest = min((s for s in live), key=lambda s: s["trades_left"], default=None)
    day_losses = None
    if tightest:
        day_losses = tightest["trades_left"]
    capital = sum(s["size"] for s in live)
    return {
        "accounts": states, "risk_pct": risk_pct, "combined_risk_usd": combined,
        "combined_risk_pct_of_capital": round(100 * combined / capital, 3) if capital else 0.0,
        "capital": capital,
        "tightest": tightest["name"] if tightest else None,
        "losses_before_first_breach": day_losses,
        "trading": sum(1 for s in states if s["phase"] in ("Phase 1", "Phase 2", "Funded")),
        "prebuy": [s["name"] for s in states if s["prebuy"]],
        "stopped": [s["name"] for s in states if s["ladder"]["mult"] == 0.0],
        "plan": {"risk_pct": PLAN_RISK_PCT, "daily_stop_pct": PLAN_DAILY_STOP_PCT,
                 "weekly_stop_pct": PLAN_WEEKLY_STOP_PCT},
    }


SIZES = [5000, 10000, 25000, 50000, 100000, 200000]
MAX_ACCOUNTS = 20


class Store:
    """Accounts on disk, per user. Before the first save the owner sees the five-account plan and
    everyone else starts with no accounts."""

    def __init__(self, path: str, defaults=None):
        self.path = path
        self.defaults = DEFAULT_ACCOUNTS if defaults is None else defaults
        self.lock = threading.Lock()

    def load(self) -> list:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except (OSError, ValueError):
            pass
        return [dict(a) for a in self.defaults]

    def add(self, firm: str, size, name: str = "") -> list:
        if firm not in FIRMS:
            raise ValueError("choose one of " + ", ".join(FIRMS))
        try:
            size = int(float(size))
        except (TypeError, ValueError):
            raise ValueError("size must be a number")
        if size not in SIZES:
            raise ValueError("size must be one of " + ", ".join(f"{s // 1000}K" for s in SIZES))
        with self.lock:
            accts = self.load()
            if len(accts) >= MAX_ACCOUNTS:
                raise ValueError(f"at most {MAX_ACCOUNTS} accounts")
            n = sum(1 for a in accts if a.get("firm") == firm) + 1
            ids = {a.get("id") for a in accts}
            i, aid = 1, ""
            while not aid or aid in ids:
                aid = "".join(w[0] for w in firm.split()).upper() + str(i)
                i += 1
            name = (str(name or "").strip()[:40]) or (firm if n == 1 else f"{firm} {n}")
            accts.append({"id": aid, "name": name, "firm": firm, "size": size, "role": "Added by you",
                          "phase": "Planned", "balance": size, "equity": size, "day_start": size})
            self._save(accts)
            return accts

    def remove(self, acct_id: str) -> list:
        with self.lock:
            accts = self.load()
            left = [a for a in accts if a.get("id") != acct_id]
            if len(left) == len(accts):
                raise ValueError("unknown account")
            self._save(left)
            return left

    def update(self, acct_id: str, fields: dict) -> list:
        allowed = {"balance", "equity", "day_start", "phase", "size"}
        with self.lock:
            accts = self.load()
            hit = next((a for a in accts if a.get("id") == acct_id), None)
            if hit is None:
                raise ValueError("unknown account")
            for k, v in fields.items():
                if k not in allowed:
                    raise ValueError(f"you can set {', '.join(sorted(allowed))}")
                if k == "phase":
                    if v not in PHASES:
                        raise ValueError("phase must be one of " + ", ".join(PHASES))
                    hit[k] = v
                else:
                    n = _num(v)
                    if n is None or n < 0 or n > 10_000_000:
                        raise ValueError(f"{k} must be a number")
                    hit[k] = round(n, 2)
            self._save(accts)
            return accts

    def _save(self, accts):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(accts, f, indent=1)
        os.replace(tmp, self.path)


# ------------------------------------------------------------------ edge lab

PLAN_EDGE = {"win_rate": 0.45, "avg_win_r": 2.0, "avg_loss_r": 1.0, "trades_per_week": 6}
GATE_TRADES = 100      # Goal map: finish the 100-trade validation before buying evaluations
MIN_TRADES = 20        # Plan Phase 0: positive expectancy over 20+ trades


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _std(xs):
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def edge_stats(rs: list, boot: int = 2000, seed: int = 7) -> dict:
    """Statistics of a list of R multiples (a loss of the full stop is -1R)."""
    rs = [float(r) for r in rs if _num(r) is not None]
    n = len(rs)
    out = {"n": n, "gate": GATE_TRADES, "min_trades": MIN_TRADES}
    if n == 0:
        out["verdict"] = "No trades yet"
        out["detail"] = "Log trades in the journal; until then the lab uses the plan's assumptions."
        return out
    wins = [r for r in rs if r > 0]
    losses = [r for r in rs if r <= 0]
    w = len(wins) / n
    avg_w = _mean(wins) if wins else 0.0
    avg_l = -_mean(losses) if losses else 0.0
    exp = _mean(rs)
    sd = _std(rs)
    se = sd / math.sqrt(n) if n > 1 else 0.0
    t = exp / se if se > 0 else (float("inf") if exp > 0 else 0.0)
    payoff = avg_w / avg_l if avg_l > 0 else None
    kelly = (w - (1 - w) / payoff) if payoff else (1.0 if not losses else None)
    gross_w, gross_l = sum(wins), -sum(losses)
    rng = random.Random(seed)
    pos = 0
    for _ in range(boot):
        s = sum(rs[rng.randrange(n)] for _ in range(n))
        if s > 0:
            pos += 1
    sqn = math.sqrt(min(n, 100)) * exp / sd if sd > 0 else None
    out.update({
        "win_rate": round(w, 4), "avg_win_r": round(avg_w, 3), "avg_loss_r": round(avg_l, 3),
        "payoff": round(payoff, 3) if payoff else None, "expectancy_r": round(exp, 4),
        "std_r": round(sd, 4), "ci95": [round(exp - 1.96 * se, 4), round(exp + 1.96 * se, 4)],
        "t_stat": round(t, 2) if math.isfinite(t) else None,
        "p_edge_positive": round(pos / boot, 3),
        "profit_factor": round(gross_w / gross_l, 3) if gross_l > 0 else None,
        "sqn": round(sqn, 2) if sqn is not None else None,
        "kelly": round(kelly, 4) if kelly is not None else None,
        "kelly_quarter_pct": round(max(0.0, kelly) * 25, 3) if kelly is not None else None,
        "total_r": round(sum(rs), 2),
    })
    if n < MIN_TRADES:
        v, d = "Too early", f"{n} trades. The plan needs {MIN_TRADES} before judging and {GATE_TRADES} before buying evaluations."
    elif exp <= 0:
        v, d = "No edge yet", "Expectancy is zero or negative. Do not buy evaluations; fix the setup first."
    elif out["ci95"][0] <= 0:
        v, d = "Promising, not proven", ("Average R is positive but the 95% band still includes zero. "
                                         f"Keep trading small until {GATE_TRADES} trades.")
    elif n < GATE_TRADES:
        v, d = "Edge looks real", f"The 95% band is above zero. Finish the {GATE_TRADES}-trade validation before scaling."
    else:
        v, d = "Validated", "Positive expectancy with the 95% band above zero over the full validation."
    out["verdict"], out["detail"] = v, d
    return out


def plan_rs(win_rate=None, avg_win_r=None, avg_loss_r=None) -> list:
    """A 100-trade sample that matches the plan's assumptions exactly (for the lab before real trades)."""
    w = PLAN_EDGE["win_rate"] if win_rate is None else win_rate
    aw = PLAN_EDGE["avg_win_r"] if avg_win_r is None else avg_win_r
    al = PLAN_EDGE["avg_loss_r"] if avg_loss_r is None else avg_loss_r
    k = int(round(w * 100))
    return [aw] * k + [-al] * (100 - k)


def pass_odds(rs: list, risk_pct: float, target_pct: float, max_pct: float, daily_pct: float,
              trades_per_day: float = 1.2, max_trades: int = 400, sims: int = 4000, seed: int = 11,
              daily_stop_pct: float | None = PLAN_DAILY_STOP_PCT) -> dict:
    """Monte Carlo of one evaluation phase.

    Each simulated trade draws an R from ``rs`` and moves equity by R x risk_pct. A phase passes at
    the target and fails at the daily or maximum loss. The trader's own daily stop (0.5%) ends the day
    early, as the plan says. Returns pass, fail and unfinished shares and the median trades to pass.
    """
    rs = [float(r) for r in rs if _num(r) is not None]
    if not rs or risk_pct <= 0:
        return {"pass": 0.0, "fail": 0.0, "open": 1.0, "median_trades": None, "sims": 0}
    rng = random.Random(seed)
    passed = failed = 0
    lengths = []
    paths = []
    keep = min(sims, 60)
    for i in range(sims):
        eq = 0.0
        day_pnl = 0.0
        day_left = 0
        n = 0
        path = [0.0]
        result = None
        while n < max_trades:
            if day_left <= 0:
                day_pnl = 0.0
                day_left = max(1, int(trades_per_day + (1 if rng.random() < trades_per_day % 1 else 0)))
            r = rs[rng.randrange(len(rs))]
            move = r * risk_pct
            eq += move
            day_pnl += move
            n += 1
            day_left -= 1
            if i < keep:
                path.append(round(eq, 3))
            if eq >= target_pct:
                result = "pass"
                break
            if eq <= -max_pct or day_pnl <= -daily_pct:
                result = "fail"
                break
            if daily_stop_pct is not None and day_pnl <= -daily_stop_pct:
                day_left = 0
        if result == "pass":
            passed += 1
            lengths.append(n)
        elif result == "fail":
            failed += 1
        if i < keep:
            paths.append(path)
    lengths.sort()
    med = lengths[len(lengths) // 2] if lengths else None
    return {"pass": round(passed / sims, 3), "fail": round(failed / sims, 3),
            "open": round(1 - (passed + failed) / sims, 3), "median_trades": med,
            "median_weeks": round(med / (trades_per_day * 5), 1) if med else None,
            "sims": sims, "paths": paths}


def pass_table(rs: list, risk_pct: float = PLAN_RISK_PCT, trades_per_day: float = 1.2) -> list:
    """Odds of passing phase 1 at each firm, at the plan's risk and at two alternatives."""
    rows = []
    for firm, f in FIRMS.items():
        cells = {}
        for rp in (risk_pct, 0.5, 1.0):
            o = pass_odds(rs, rp, f["targets"][0], f["max_pct"], f["daily_pct"], trades_per_day,
                          sims=1500, seed=sum(map(ord, firm)))
            o.pop("paths", None)
            cells[str(rp)] = o
        rows.append({"firm": firm, "target_pct": f["targets"][0], "max_pct": f["max_pct"],
                     "daily_pct": f["daily_pct"], "odds": cells})
    return rows


# ------------------------------------------------------------------ regime

HORIZONS = [("1M", 21), ("3M", 63), ("6M", 126), ("12M", 252)]


def regime(closes: list) -> dict:
    """Trend and volatility state from daily closes (oldest first)."""
    cs = [c for c in (_num(x) for x in closes) if c and c > 0]
    out = {"bars": len(cs), "horizons": []}
    if len(cs) < 30:
        out.update(verdict="Not enough history", trend=0, detail="Needs at least 30 daily closes.")
        return out
    votes = 0
    used = 0
    for label, n in HORIZONS:
        if len(cs) > n:
            ret = cs[-1] / cs[-1 - n] - 1
            out["horizons"].append({"label": label, "days": n, "return_pct": round(100 * ret, 2),
                                    "sign": 1 if ret > 0 else -1})
            votes += 1 if ret > 0 else -1
            used += 1
    lr = [math.log(cs[i] / cs[i - 1]) for i in range(1, len(cs))]
    vol20 = _std(lr[-20:]) * math.sqrt(252)
    hist = []
    for i in range(20, len(lr) + 1):
        hist.append(_std(lr[i - 20:i]) * math.sqrt(252))
    hist = hist[-252:]
    pct = sum(1 for v in hist if v <= vol20) / len(hist) if hist else 0.5
    ma200 = _mean(cs[-200:]) if len(cs) >= 200 else None
    out.update({
        "trend": votes, "horizons_used": used, "price": cs[-1],
        "vol20_ann_pct": round(100 * vol20, 2), "vol_percentile": round(pct, 3),
        "ma200": round(ma200, 2) if ma200 else None,
        "above_ma200": (cs[-1] > ma200) if ma200 else None,
    })
    if used and votes == used:
        v, side = "Trend up on every horizon", "LONG"
    elif used and votes == -used:
        v, side = "Trend down on every horizon", "SHORT"
    elif votes > 0:
        v, side = "Mostly up, mixed", "LONG"
    elif votes < 0:
        v, side = "Mostly down, mixed", "SHORT"
    else:
        v, side = "No trend", "NEUTRAL"
    if pct >= 0.8:
        vmult, vnote = 0.5, "Volatility is in the top fifth of the past year: halve size (risk-reward is worse after high-volatility months)."
    elif pct <= 0.2:
        vmult, vnote = 1.0, "Volatility is low for the year: full size, and expect breakouts to need confirmation."
    else:
        vmult, vnote = 1.0, "Volatility is normal for the year."
    out.update(verdict=v, favoured=side, vol_mult=vmult, vol_note=vnote,
               detail=("Trade with the favoured side; a trade against every horizon needs an A+ grade and half size."
                       if side != "NEUTRAL" else "No time-series trend: range setups only, half size."))
    return out


_daily_cache = {}
_daily_lock = threading.Lock()


def fetch_daily(yahoo_symbol: str = "GC=F", timeout: float = 10.0) -> list:
    """Two years of daily closes from Yahoo Finance, cached for an hour."""
    with _daily_lock:
        hit = _daily_cache.get(yahoo_symbol)
        if hit and time.time() - hit[0] < 3600:
            return hit[1]
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(yahoo_symbol)}?interval=1d&range=2y")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8", "ignore"))
    q = data["chart"]["result"][0]["indicators"]["quote"][0]
    closes = [c for c in q.get("close") or [] if c is not None]
    with _daily_lock:
        _daily_cache[yahoo_symbol] = (time.time(), closes)
    return closes


# ------------------------------------------------------------------ principles

PRINCIPLES = [
    {"id": "PB-01", "who": "Millennium Management (Izzy Englander)", "kind": "Multi-manager fund",
     "idea": "Capital is cut in half after a 5% loss and the book is usually closed at about 7.5%.",
     "rule": "Drawdown ladder on every prop account: half size at a quarter of the maximum loss used, "
             "quarter size at half, stop at three quarters.",
     "where": "Risk room", "status": "Live",
     "source": "https://www.efinancialcareers.com/news/pratik-madhvani-glen-scheinberg"},
    {"id": "PB-02", "who": "Renaissance Technologies (Jim Simons, Robert Mercer)", "kind": "Quant fund",
     "idea": "Medallion was reportedly right on only about 50.75% of trades; the edge is small and repeated.",
     "rule": "Judge the edge by statistics, not by streaks: expectancy with a 95% band, t-statistic and the "
             "bootstrap chance it is real, over 100 trades before buying evaluations.",
     "where": "Edge lab", "status": "Live",
     "source": "https://www.institutionalinvestor.com/article/b1k2fymby99nj0/Famed-Medallion-Fund-Stretches-Explanation-to-the-Limit-Professor-Claims"},
    {"id": "PB-03", "who": "AQR (Moskowitz, Ooi, Pedersen)", "kind": "Quant fund, research",
     "idea": "An instrument's past 12-month return predicts its future return; the effect lasts about a year.",
     "rule": "Gold regime: 1, 3, 6 and 12-month returns vote on the favoured side. Against every horizon "
             "needs A+ and half size.",
     "where": "Gold regime", "status": "Live",
     "source": "https://www.aqr.com/insights/datasets/time-series-momentum-original-paper-data"},
    {"id": "PB-04", "who": "Man AHL", "kind": "Systematic fund, research",
     "idea": "Volatility targeting scales exposure down when volatility is high and up when it is low; "
             "risk-reward is predictably worse after a high-volatility month.",
     "rule": "Stops are set in ATR so each trade risks the same money; when 20-day volatility is in the top "
             "fifth of the year, size is halved.",
     "where": "Gold regime", "status": "Live",
     "source": "https://www.man.com/maninstitute/active-risk-management-in-practice"},
    {"id": "PB-05", "who": "George Soros and Stanley Druckenmiller", "kind": "Global macro",
     "idea": "It is not whether you are right or wrong, but how much you make when right and lose when wrong.",
     "rule": "Size and payoff come first: the lab shows payoff ratio and expectancy beside win rate, and the "
             "desk's second target sits at twice the stop or more, so one winner covers two losers.",
     "where": "Edge lab", "status": "Live",
     "source": "https://moneyweek.com/investments/investment-strategy/605020/stan-druckenmiller-position-size-really-matters"},
    {"id": "PB-06", "who": "Edward Thorp", "kind": "Quant pioneer",
     "idea": "Kelly sizing maximises long-run growth but its bets are large; fractional Kelly trades some "
             "growth for much smaller drawdowns.",
     "rule": "The lab shows the Kelly fraction and a quarter of it; risk per trade never goes above the "
             "plan's 0.25% whatever Kelly says.",
     "where": "Edge lab", "status": "Live",
     "source": "https://www.stat.berkeley.edu/~aldous/157/Papers/Good_Bad_Kelly.pdf"},
    {"id": "PB-07", "who": "Bridgewater (Ray Dalio)", "kind": "Global macro",
     "idea": "Pain plus reflection equals progress; write principles down and refine them.",
     "rule": "Every breach or failed account gets a written review before its replacement is bought; "
             "weekly review in the journal.",
     "where": "Journal review", "status": "Live",
     "source": "https://www.principles.com/principles/bfcc3206-e3e4-4cbf-a419-815964b739cf/"},
    {"id": "PB-08", "who": "Citadel, Millennium, Point72 (pod model)", "kind": "Multi-manager funds",
     "idea": "Many uncorrelated books under one central risk desk that does not care about the thesis.",
     "rule": "Five accounts take the same trades, so they are one combined position: the risk room adds "
             "their risk together and shows how many losses reach the first breach.",
     "where": "Risk room", "status": "Live",
     "source": "https://youngandcalculated.substack.com/p/what-senior-pms-at-multi-managers"},
]


def payload(accounts: list, rs: list, rs_source: str, closes: list | None, risk_pct: float = PLAN_RISK_PCT) -> dict:
    room = risk_room(accounts, risk_pct)
    lab = edge_stats(rs)
    sample = rs if lab["n"] >= MIN_TRADES else plan_rs()
    src = rs_source if lab["n"] >= MIN_TRADES else "the plan's assumptions (45% wins, 2R winners)"
    fp = FIRMS["FundingPips"]
    odds = pass_odds(sample, risk_pct, fp["targets"][0], fp["max_pct"], fp["daily_pct"])
    reg = regime(closes or [])
    return {"risk_room": room, "edge": lab, "edge_sample": src, "pass_odds": odds,
            "pass_table": pass_table(sample, risk_pct), "regime": reg, "principles": PRINCIPLES,
            "plan_edge": edge_stats(plan_rs()),
            "firms": FIRMS, "phases": PHASES, "asof": int(time.time())}
