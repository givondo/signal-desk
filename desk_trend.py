"""Trend trades: the one rule that stayed positive on unseen data (research/).

Rule, on hourly candles, gold, silver and the four crypto markets only:
  - Daily trend up: last daily close above its 50-day EMA and the 20-day EMA above the
    50-day. Down is the mirror image. Anything else: stand aside.
  - Buy when an hourly candle closes above the high of the previous 48 candles in an
    up trend; sell below the 48-candle low in a down trend. Enter at the next open.
  - Stop 3x the hourly ATR away. Trail it 6x ATR behind the best price. No target.
  - Out after 20 days at the latest. One trade per market.

It is on paper trial, not proven: +0.05R a trade on 271 unseen trades. Every closed
candle is processed in order, so sleep or a restart cannot skip a stop. Stdlib only.
"""

import json
import os

DAY, DAY_OFF = 86400, 79200          # the FX and metals day rolls at 22:00 UTC
LOOK, STOP_ATR, TRAIL_ATR, MAX_BARS, WARMUP = 48, 3.0, 6.0, 480, 250
MARKETS = ("XAUUSD", "XAGUSD", "BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
FINANCE_DAY = {"metal": 0.00015, "crypto": 0.0005}   # overnight cost, share of price
SLIP = 1.5                                           # spread multiplier


def _ema(xs, n):
    a, out, e = 2 / (n + 1), [], None
    for x in xs:
        e = x if e is None else a * x + (1 - a) * e
        out.append(e)
    return out


def features(bars):
    """Per hourly bar: atr, breakout levels and daily trend known at that bar."""
    atr, prev_c, a = [], None, None
    for _, o, h, l, c in bars:
        tr = h - l if prev_c is None else max(h - l, abs(h - prev_c), abs(l - prev_c))
        a = tr if a is None else a + (tr - a) / 14
        atr.append(a)
        prev_c = c
    days, closes = [], []
    for b in bars:
        d = (b[0] - DAY_OFF) // DAY * DAY + DAY_OFF
        if not days or d != days[-1]:
            days.append(d)
            closes.append(b[4])
        else:
            closes[-1] = b[4]
    e20, e50 = _ema(closes, 20), _ema(closes, 50)
    trend, j = [], -1
    for b in bars:
        while j + 1 < len(days) and days[j + 1] + DAY <= b[0]:
            j += 1
        if j < 0:
            trend.append(0)
        else:
            trend.append(1 if closes[j] > e50[j] and e20[j] > e50[j] else
                         -1 if closes[j] < e50[j] and e20[j] < e50[j] else 0)
    hi, lo = [None] * len(bars), [None] * len(bars)
    for i in range(LOOK, len(bars)):
        w = bars[i - LOOK:i]
        hi[i], lo[i] = max(x[2] for x in w), min(x[3] for x in w)
    sig = [0] * len(bars)
    for i in range(LOOK + 1, len(bars)):
        up = bars[i][4] > hi[i] and not (bars[i - 1][4] > hi[i - 1])
        dn = bars[i][4] < lo[i] and not (bars[i - 1][4] < lo[i - 1])
        sig[i] = 1 if up and trend[i] > 0 else -1 if dn and trend[i] < 0 else 0
    return {"atr": atr, "trend": trend, "sig": sig}


def closed_only(bars, now):
    """Keep finished, on-the-hour candles; the live candle must not trigger anything."""
    return [b for b in bars if b[0] % 3600 == 0 and b[0] + 3600 <= now]


class TrendBook:
    """Paper record of the trend rule."""

    def __init__(self, path, spreads, classes, started=None):
        self.path, self.spreads, self.classes = path, spreads, classes
        self.pos, self.closed, self.last, self.view = {}, [], {}, {}
        self.exit = {}          # sym -> candle of the last exit (no re-entry on it)
        self.started = started
        try:
            with open(path) as f:
                d = json.load(f)
            self.pos, self.closed = d.get("pos", {}), d.get("closed", [])
            self.last, self.started = d.get("last", {}), d.get("started", started)
            self.exit = d.get("exit", {})
        except (OSError, ValueError):
            pass

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"started": self.started, "pos": self.pos, "last": self.last,
                       "exit": self.exit, "closed": self.closed[-1000:]}, f)
        os.replace(tmp, self.path)

    def step(self, sym, bars, now):
        """Process every candle finished since last time. Returns [("open"|"close", trade)]
        for the newest candle only, so a catch-up never sends old alerts."""
        live_px = bars[-1][4] if bars else None
        bars = closed_only(bars, now)
        if len(bars) < WARMUP + 2:
            return []
        if self.started is None:
            self.started = int(now)
        f = features(bars)
        first = self.last.get(sym)
        start = WARMUP
        if first is not None:
            start = next((i for i, b in enumerate(bars) if b[0] > first), len(bars))
            start = max(start, 1)
        p, events = self.pos.get(sym), []
        for i in range(start, len(bars)):
            t, o, h, l, c = bars[i]
            newest = i == len(bars) - 1
            # a signal on the previous close is filled at this open
            g = f["sig"][i - 1]
            if p is None and g and i - 1 >= WARMUP and t - bars[i - 1][0] <= 7200 \
                    and bars[i - 1][0] > self.exit.get(sym, 0):
                risk = STOP_ATR * f["atr"][i - 1]
                p = {"sym": sym, "dir": "LONG" if g > 0 else "SHORT", "entry": o,
                     "risk": risk, "stop": o - g * risk, "best": o, "opened": t,
                     "bars": 0, "trial": t >= self.started}
            if p is not None:
                g = 1 if p["dir"] == "LONG" else -1
                adverse, best = (l, h) if g > 0 else (h, l)
                p["bars"] += 1
                px = None
                if g * (adverse - p["stop"]) <= 0:
                    px = o if g * (o - p["stop"]) < 0 else p["stop"]
                else:
                    p["best"] = max(p["best"], h) if g > 0 else min(p["best"], l)
                    trail = p["best"] - g * TRAIL_ATR * f["atr"][i]
                    if g * (trail - p["stop"]) > 0:
                        p["stop"] = trail
                    if p["bars"] >= MAX_BARS:
                        px = c
                if px is not None:
                    held = (t - p["opened"]) / DAY
                    cost = (SLIP * self.spreads[sym]
                            + FINANCE_DAY[self.classes[sym]] * held * p["entry"]) / p["risk"]
                    self.exit[sym] = t
                    p.update(exit=px, closed=t, cost_r=round(cost, 3),
                             r=round(g * (px - p["entry"]) / p["risk"] - cost, 3))
                    if p["trial"]:
                        self.closed.append(p)
                        if newest:
                            events.append(("close", dict(p)))
                    p = None
        if p is None:
            self.pos.pop(sym, None)
        else:
            self.pos[sym] = p
        self.last[sym] = bars[-1][0]
        # a signal on the candle that just closed is live now; the book enters it at the
        # open of the current candle, once that candle has finished
        enter, g = None, f["sig"][-1]
        if p is None and g and bars[-1][0] > self.exit.get(sym, 0) \
                and now - bars[-1][0] < 7200:
            risk = STOP_ATR * f["atr"][-1]
            enter = {"sym": sym, "dir": "LONG" if g > 0 else "SHORT", "entry": live_px,
                     "risk": risk, "stop": live_px - g * risk,
                     "opened": bars[-1][0] + 3600, "trial": True}
            if start < len(bars):
                events.append(("open", dict(enter)))
        w = bars[-LOOK:]
        self.view[sym] = {"trend": f["trend"][-1], "hi": max(x[2] for x in w),
                          "lo": min(x[3] for x in w), "atr": f["atr"][-1],
                          "px": live_px, "at": bars[-1][0] + 3600, "enter": enter}
        self.save()
        return events

    def rows(self, spot):
        """One plain line per market, on the broker's price scale."""
        out = []
        for s in MARKETS:
            v = self.view.get(s)
            if not v:
                out.append({"sym": s, "state": "loading"})
                continue
            px = spot.get(s) if spot.get(s) is not None else v["px"]
            off = v.get("off", 0.0)
            row = {"sym": s, "price": px, "trend": v["trend"], "at": v["at"]}
            p = self.pos.get(s) or v.get("enter")
            if p:
                g = 1 if p["dir"] == "LONG" else -1
                row.update(state="open", dir=p["dir"], entry=p["entry"] + off,
                           stop=p["stop"] + off, risk=p["risk"], opened=p["opened"],
                           trial=p["trial"],
                           r=round(g * (px - off - p["entry"]) / p["risk"], 2))
            elif v["trend"]:
                g = v["trend"]
                lvl = v["hi"] if g > 0 else v["lo"]
                row.update(state="wait", dir="LONG" if g > 0 else "SHORT",
                           trigger=lvl + off, risk=STOP_ATR * v["atr"],
                           stop=lvl + off - g * STOP_ATR * v["atr"])
            else:
                row["state"] = "aside"
            out.append(row)
        return out

    def set_spot(self, sym, px):
        """Futures candles against the broker's spot price: shift levels by the gap."""
        v = self.view.get(sym)
        if v and px is not None and v.get("px"):
            v["off"] = px - v["px"]
