"""Does it actually work? The desk's evidence layer. Stdlib only.

1. Candles: 5m and 1h history from Yahoo, cleaned of bad ticks.
2. Replay: walks a paper ticket through real candles. Used when the desk was
   asleep (PC off, restart) and to re-check tickets booked before v5, which were
   closed at whatever price the desk saw when it woke up.
3. Verdict: a setup is only "proven" after enough checked trades with an average
   that is clearly above zero. Until then the desk says "Paper only".
"""

import bisect
import json
import math
import time
import urllib.parse
import urllib.request

BAR_S = 300
MIN_TRADES = 30        # below this, no opinion at all
PROVEN_TRADES = 60     # and the 95% one-sided lower bound must be above zero
USEFUL_R = 0.10        # an average below this is not worth the risk

# Result of the 29 Dec 2026 test (research/). Reconstructed desk rules and the trend
# rule on hourly candles, costs charged, holdout = March to December 2026.
TWO_YEAR_TEST = {
    "desk": {"train": {"n": 6910, "avg_r": -0.052}, "holdout": {"n": 4010, "avg_r": -0.017}},
    "trend": {"train": {"n": 445, "avg_r": 0.235}, "holdout": {"n": 271, "avg_r": 0.053}},
}


# ---------------------------------------------------------------- candles

def clean(rows):
    """Drop incomplete rows and single bad ticks (range over 25x the local median)."""
    rows = [r for r in rows if None not in r[:5]]
    out, win, order = [], [], []
    for r in rows:
        rng = r[2] - r[3]
        if len(win) >= 20:
            med = win[len(win) // 2]
            if med > 0 and rng > 25 * med:
                continue
        out.append(r)
        bisect.insort(win, rng)
        order.append(rng)
        if len(order) > 200:
            win.pop(bisect.bisect_left(win, order.pop(0)))
    return out


def fetch_bars(ysym, interval="5m", rng="60d", timeout=25):
    """[[t, open, high, low, close], ...] oldest first."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(ysym)}?interval={interval}&range={rng}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        res = json.load(r)["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    rows = zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"])
    return clean([list(x) for x in rows])


# ---------------------------------------------------------------- replay

def replay(p, bars, basis=0.0, start=None, until=None, expiry=6 * 3600,
           pending_ttl=2 * 3600, bank=0.5):
    """Walk ticket `p` through candles from `start`. `basis` is candle price minus
    desk price (futures against spot). If one candle touches both the stop and a
    target, the stop is assumed to come first.

    Returns {"state": "closed", outcome, gross, px, at, filled} or
    {"state": "pending"|"open"|"runner"|"cancelled", ...} if nothing closed it."""
    sgn = 1 if p["dir"] == "LONG" else -1
    entry, risk = p["entry"] + basis, p["sl_dist"]
    t1 = abs(p["tp1"] - p["entry"]) / risk
    t2 = abs(p["tp2"] - p["entry"]) / risk
    state = p.get("state") or "open"
    filled = p.get("filled")
    mfe, mae = p.get("mfe_r", 0.0), p.get("mae_r", 0.0)
    start = p["opened"] if start is None else start

    def done(outcome, gross, px, at):
        return {"state": "closed", "outcome": outcome, "gross": gross,
                "px": px - basis, "at": int(at), "filled": filled,
                "mfe_r": round(mfe, 2), "mae_r": round(mae, 2)}

    i = bisect.bisect_left(bars, [start])
    for t, o, h, l, c in bars[i:]:
        if until is not None and t >= until:
            break
        if state == "pending":
            if t - p["opened"] > pending_ttl:
                return {"state": "cancelled", "at": int(t)}
            limit = p.get("order") == "LIMIT"
            hit = (l <= entry <= h) or (sgn * (o - entry) <= 0 if limit
                                        else sgn * (o - entry) >= 0)
            if not hit:
                continue
            state, filled = "open", int(t)
        elif filled is None:
            filled = int(p["opened"])
        adverse, best = (l, h) if sgn > 0 else (h, l)
        lo_r, hi_r = sgn * (adverse - entry) / risk, sgn * (best - entry) / risk
        open_r = sgn * (o - entry) / risk
        mae, mfe = min(mae, lo_r), max(mfe, hi_r)
        if state == "open":
            if lo_r <= -1:
                g = min(-1.0, open_r)
                return done("SL", g, entry + sgn * g * risk, t)
            if hi_r >= t1:
                state = "runner"
                p = dict(p, tp1_ts=int(t))
                continue        # the runner is judged from the next candle
        else:
            if hi_r >= t2 and lo_r > 0:
                return done("TP2", bank * t1 + (1 - bank) * t2, entry + sgn * t2 * risk, t)
            if lo_r <= 0:
                g = min(0.0, open_r)
                return done("TP1-BE", bank * t1 + (1 - bank) * g, entry + sgn * g * risk, t)
        if t + BAR_S - filled >= expiry:
            m = sgn * (c - entry) / risk
            return done("EXPIRY", bank * t1 + (1 - bank) * m if state == "runner" else m,
                        c, t + BAR_S)
    return {"state": state, "filled": filled, "tp1_ts": p.get("tp1_ts"),
            "mfe_r": round(mfe, 2), "mae_r": round(mae, 2)}


def _watched(p, bars, basis, expiry):
    """True when the desk was clearly awake for the whole ticket: it closed on time, at a
    price that traded, and the best and worst it saw match the candles. Its own 15-second
    record is then finer than any 5m candle, so the booking stands."""
    start, end = p.get("filled") or p["opened"], p.get("closed") or 0
    if end - start > expiry + 600 or p.get("gross_r", 0) < -1.5:
        return False
    sgn = 1 if p["dir"] == "LONG" else -1
    entry, risk = p["entry"] + basis, p["sl_dist"]
    i, j = bisect.bisect_left(bars, [start]), bisect.bisect_left(bars, [end])
    seg = bars[i:j]
    if not seg or bars[j - 1][0] < end - 900:
        return False
    hi, lo = max(b[2] for b in seg), min(b[3] for b in seg)
    best, worst = (hi, lo) if sgn > 0 else (lo, hi)
    mfe = max(0.0, sgn * (best - entry) / risk)
    mae = min(0.0, sgn * (worst - entry) / risk)
    seen_mfe, seen_mae = p.get("mfe_r"), p.get("mae_r")
    if seen_mfe is None or seen_mae is None:
        return False
    return mfe - seen_mfe <= 0.35 and seen_mae - mae <= 0.35


def recheck(p, bars, expiry=6 * 3600):
    """Re-score an old closed ticket on real candles. Returns the result to book, or None
    when the candles cannot judge it (older than the price history)."""
    i = bisect.bisect_left(bars, [p["opened"]])
    if i == 0 or i >= len(bars):
        return None
    if bars[i][0] - p["opened"] > 1800:      # nothing traded: the market was shut
        return {"outcome": "VOID", "gross": 0.0, "px": p["entry"], "at": p["opened"]}
    market = p.get("order", "MARKET") == "MARKET"
    if p.get("px0") is not None or market:
        ref = p["px0"] if p.get("px0") is not None else p["entry"]
        basis = bars[i - 1][4] - ref
    else:                                    # limit order: the exit mark was a live price
        j = bisect.bisect_right(bars, [p.get("closed") or 0, float("inf")]) - 1
        if j < 0 or p.get("exit") is None or (p["closed"] - bars[j][0]) > 1800:
            return None
        basis = bars[j][4] - p["exit"]
    if _watched(p, bars, basis, expiry):
        return {"outcome": p["outcome"], "gross": p.get("gross_r", p["r"]), "px": p["exit"],
                "at": p["closed"], "filled": p.get("filled"), "mfe_r": p["mfe_r"],
                "mae_r": p["mae_r"]}
    # a limit fill the desk saw in time is a fact; only a late one needs the candles
    fill = p["opened"] if market else p.get("filled")
    if fill is not None and fill - p["opened"] > 2 * 3600:
        fill = None
    q = dict(p, state="pending" if fill is None else "open", filled=fill,
             mfe_r=0.0, mae_r=0.0)
    q.pop("tp1_ts", None)
    until = p.get("closed") if p.get("outcome") == "FLIP" else None
    r = replay(q, bars, basis, start=fill, until=until, expiry=expiry)
    if r["state"] == "closed":
        return r
    if r["state"] in ("cancelled", "pending"):
        return {"outcome": "VOID", "gross": 0.0, "px": p["entry"], "at": r.get("at", p["opened"])}
    if until is not None:
        j = bisect.bisect_left(bars, [until]) - 1
        sgn = 1 if p["dir"] == "LONG" else -1
        m = sgn * (bars[j][4] - basis - p["entry"]) / p["sl_dist"]
        t1 = abs(p["tp1"] - p["entry"]) / p["sl_dist"]
        return dict(r, outcome="FLIP", px=bars[j][4] - basis, at=int(until),
                    gross=0.5 * t1 + 0.5 * m if r["state"] == "runner" else m)
    return None


# ---------------------------------------------------------------- verdict

def counted(p):
    """Only tickets with a trustworthy result count as evidence."""
    return p.get("outcome") != "VOID" and p.get("chk") in ("live", "candles")


def verdict(rs):
    n = len(rs)
    if not n:
        return {"n": 0, "win": None, "avg_r": None, "total_r": 0.0, "k": "early",
                "t": "No checked trades yet"}
    avg = sum(rs) / n
    sd = math.sqrt(sum((r - avg) ** 2 for r in rs) / (n - 1)) if n > 1 else 0.0
    low = avg - 1.64 * sd / math.sqrt(n)
    out = {"n": n, "win": round(100 * sum(1 for r in rs if r > 0.05) / n),
           "avg_r": round(avg, 2), "total_r": round(sum(rs), 1)}
    if n < MIN_TRADES:
        k, t = "early", f"Too early: {n} of {MIN_TRADES} trades"
    elif avg < -0.03:
        k, t = "losing", "Losing money"
    elif avg < USEFUL_R:
        k, t = "none", "No edge so far"
    elif n >= PROVEN_TRADES and low > 0:
        k, t = "proven", "Proven"
    else:
        k, t = "promising", "Promising, not proven"
    return dict(out, k=k, t=t)


def desk_groups(trackers):
    """Verdict for each desk grade over every instrument."""
    out = {}
    for g in ("A+", "A", "B"):
        out[g] = verdict([p["r"] for t in trackers.values() for p in t.resolved
                          if p.get("grade") == g and counted(p)])
    return out


def apply_proof(sig, groups):
    """An unproven setup is never presented as a trade to take with real money. The
    paper ticket is still opened, because that is how a setup earns its proof."""
    act = sig.get("desk_action") or {}
    if act.get("mode") not in ("EXECUTE", "PREPARE") or not sig.get("tradeable"):
        return
    v = groups.get(sig.get("grade")) or verdict([])
    sig["proof"] = v
    if v["k"] == "proven":
        return
    if v["n"]:
        why = (f"Grade {sig['grade']} has averaged {v['avg_r']:+.2f}R over {v['n']} checked "
               f"trades: {v['t'].lower()}. The desk logs it on paper.")
    else:
        why = f"Grade {sig['grade']} has no checked trades yet. The desk logs it on paper."
    sig["desk_action"] = {"mode": "PAPER", "title": "Paper trade only", "detail": why,
                          "was": act["mode"]}


def now():
    return time.time()
