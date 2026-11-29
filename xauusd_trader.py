"""
Northcharts engine v4.4 (formerly Signal Desk) - terminal backend
-----------------------------------------------------
Serves http://localhost:8899 (dashboard.html) and a JSON API:

  /api/signal?sym=XAUUSD|BTCUSD   full state: price, MTF matrix, confluence
                                  scores, entry models, reasons, macro, news,
                                  alerts, performance analytics
  /api/ask?sym=..&q=..            rule-based copilot answers from live state
  /api/desk/brief?sym=XAUUSD      Precifarm analyst brief (plain text)
  /api/roster                     every instrument + desk risk governor
  /api/tv_login (POST)            TradingView account session
  /tracker                        Trading OS tracker (journal, prop, capital)
  /api/tracker/*                  tracker API, see trading_tracker.py

Data: TradingView scanner (multi-timeframe technicals), Yahoo (macro complex,
15m candles, RSS news), optional Bloomberg Terminal via blpapi.
Educational tool - NOT financial advice.  Stdlib only.
"""

import base64
import gzip
import hmac
import json
import os
import re
import statistics
import sys
import threading
import time
import urllib.request
import urllib.parse
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Optional HTTP Basic auth: set SIGNALDESK_PASS (and optionally
# SIGNALDESK_USER, default "trader") to require login on every route.
# Unset = open, for localhost/Tailscale-only deployments.
AUTH_USER = os.environ.get("SIGNALDESK_USER", "trader")
AUTH_PASS = os.environ.get("SIGNALDESK_PASS")

ENGINE_V = "4.4"
PORT = int(os.environ.get("PORT", 8899))   # PaaS hosts inject PORT
POLL_SECONDS = 15
MACRO_EVERY = 4          # macro/candles every 60s
NEWS_EVERY = 20          # news every 5 min
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Persist state to a mounted volume when provided (Railway/Fly), else local dir.
DATA_DIR = os.environ.get("DATA_DIR", BASE_DIR)
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    DATA_DIR = BASE_DIR

# ---- asset-class macro profiles (scoring weights + display impact + why) ----
# w      : signed weights for the 3 scored drivers (dxy / us10y / vix)
# impact : effect of each driver RISING (+1 bull / -1 bear / 0 context)
# why    : one-line reason each driver matters for this asset class
CLASS_MACRO = {
    "metal": {
        "w": {"dxy": -0.40, "us10y": -0.35, "vix": 0.25},
        "impact": {"dxy": -1, "us10y": -1, "us2y": -1, "vix": 1, "oil": 1,
                   "silver": 1, "copper": 0, "spx": 0, "ndq": 0, "gcf": 1},
        "why": {"dxy": "priced in dollars, so a stronger dollar makes it costlier worldwide",
                "us10y": "pays no yield, so rising rates pull money into bonds instead",
                "us2y": "tighter Fed policy raises the cost of holding a zero-yield asset",
                "vix": "a classic safe haven - fear tends to lift it",
                "oil": "pricey oil stokes inflation, and metals hedge inflation",
                "silver": "the metals complex moves together - agreement confirms the move",
                "copper": "growth signal - weak direct link",
                "spx": "equity appetite competes for the same flows",
                "ndq": "risk-appetite context", "gcf": "gold-futures flow reference"},
    },
    "crypto": {
        "w": {"dxy": -0.35, "us10y": -0.25, "vix": -0.40},
        "impact": {"dxy": -1, "us10y": -1, "us2y": -1, "vix": -1, "oil": 0,
                   "silver": 0, "copper": 0, "spx": 1, "ndq": 1, "gcf": 0},
        "why": {"dxy": "trades like a dollar-priced risk asset - dollar strength drains it",
                "us10y": "higher yields make safe income attractive and starve risk assets",
                "us2y": "Fed tightening expectations hit crypto liquidity first",
                "vix": "sold as a risk asset in fear episodes, not bought as a haven",
                "oil": "inflation context - weak direct link", "silver": "metals context only",
                "copper": "global-growth pulse - context", "spx": "follows broad equity risk appetite",
                "ndq": "correlates strongest with high-beta tech",
                "gcf": "gold bid while crypto falls = money choosing the old haven"},
    },
    "anti_usd": {   # EUR GBP AUD NZD - the pair RISES when the dollar FALLS
        "w": {"dxy": -0.55, "us10y": -0.15, "vix": -0.15},
        "impact": {"dxy": -1, "us10y": -1, "us2y": -1, "vix": -1, "oil": 0,
                   "silver": 0, "copper": 0, "spx": 1, "ndq": 0, "gcf": 0},
        "why": {"dxy": "the pair mirrors the dollar - a stronger USD pushes it down",
                "us10y": "higher US yields pull capital into the dollar, away from this currency",
                "us2y": "US rate-hike expectations strengthen the dollar leg",
                "vix": "risk-off flows into the dollar hurt higher-beta currencies",
                "oil": "commodity context", "silver": "context only",
                "copper": "growth-currency context", "spx": "risk-on lifts non-dollar currencies",
                "ndq": "risk context", "gcf": "haven-flow context"},
    },
    "pro_usd": {    # USDJPY USDCAD - the pair RISES when the dollar RISES
        "w": {"dxy": 0.50, "us10y": 0.35, "vix": -0.10},
        "impact": {"dxy": 1, "us10y": 1, "us2y": 1, "vix": -1, "oil": 0,
                   "silver": 0, "copper": 0, "spx": 1, "ndq": 0, "gcf": 0},
        "why": {"dxy": "USD is the base currency, so dollar strength pushes the pair up",
                "us10y": "a wider US yield advantage pulls money into the dollar leg",
                "us2y": "US rate-hike expectations lift the dollar",
                "vix": "risk-off often bids the haven leg, capping the pair",
                "oil": "petro-currency context (matters most for USD/CAD)", "silver": "context only",
                "copper": "growth context", "spx": "risk-on supports carry into the pair",
                "ndq": "risk context", "gcf": "haven-flow context"},
    },
    "index": {
        "w": {"dxy": -0.10, "us10y": -0.45, "vix": -0.45},
        "impact": {"dxy": 0, "us10y": -1, "us2y": -1, "vix": -1, "oil": 0,
                   "silver": 0, "copper": 1, "spx": 1, "ndq": 1, "gcf": -1},
        "why": {"dxy": "modest link - a strong dollar can trim overseas earnings",
                "us10y": "higher discount rates compress equity valuations",
                "us2y": "Fed-tightening expectations weigh on stocks",
                "vix": "this is the fear gauge's mirror - spikes mean selling",
                "oil": "energy-cost context", "silver": "context only",
                "copper": "growth confirmation for cyclical earnings",
                "spx": "the broad tape - moves together", "ndq": "tech-leadership context",
                "gcf": "safe-haven rotation away from stocks"},
    },
    "energy": {
        "w": {"dxy": -0.30, "us10y": -0.05, "vix": -0.30},
        "impact": {"dxy": -1, "us10y": 0, "us2y": 0, "vix": -1, "oil": 0,
                   "silver": 0, "copper": 1, "spx": 1, "ndq": 0, "gcf": 0},
        "why": {"dxy": "dollar-priced - a stronger dollar makes it costlier for foreign buyers",
                "us10y": "weak direct link - matters mainly via growth expectations",
                "us2y": "policy context - weak direct link",
                "vix": "risk-off usually means demand fears - UNLESS it's a supply shock, then oil rises with VIX",
                "oil": "this is the instrument itself", "silver": "context only",
                "copper": "copper rising = factories busy = more oil demand",
                "spx": "equity strength signals demand-side confidence", "ndq": "risk context",
                "gcf": "gold and oil rising together can flag a geopolitical shock"},
    },
}

# Per asset-class composite blend (remainder implicit in structure/news/pivot)
CLASS_BLEND = {
    "metal":    {"tech": 0.64, "macro": 0.31},
    "crypto":   {"tech": 0.73, "macro": 0.22},
    "anti_usd": {"tech": 0.58, "macro": 0.34},
    "pro_usd":  {"tech": 0.58, "macro": 0.34},
    "index":    {"tech": 0.71, "macro": 0.24},
    "energy":   {"tech": 0.67, "macro": 0.28},
}


def _pf(name):
    return os.path.join(DATA_DIR, name)


# roster: cls -> macro profile; dp = price decimals; rt = real-time scanner
# data (oil is delayed); word/grp used for UI text and grouping. tv_chart == tv.
SYMBOLS = {
    "XAUUSD": {"tv": "OANDA:XAUUSD", "name": "GOLD SPOT", "word": "gold",
               "cls": "metal", "grp": "Metals", "dp": 2, "per_point": 100,
               "size_note": "1 lot = 100oz = $100/pt", "spread_est": 0.30,
               "candles": "GC=F", "news_sym": "GC=F", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions.json")},
    "XAGUSD": {"tv": "TVC:SILVER", "name": "SILVER SPOT", "word": "silver",
               "cls": "metal", "grp": "Metals", "dp": 3, "per_point": 5000,
               "size_note": "1 lot = 5000oz = $5000/pt", "spread_est": 0.03,
               "candles": "SI=F", "news_sym": "SI=F", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_xag.json")},
    "BTCUSD": {"tv": "COINBASE:BTCUSD", "name": "BITCOIN", "word": "bitcoin",
               "cls": "crypto", "grp": "Crypto", "dp": 2, "per_point": 1,
               "size_note": "1 lot = 1 BTC = $1/pt", "spread_est": 15.0,
               "candles": "BTC-USD", "news_sym": "BTC-USD", "session_filter": False,
               "rt": True, "pred_file": _pf("predictions_btc.json")},
    "ETHUSD": {"tv": "COINBASE:ETHUSD", "name": "ETHEREUM", "word": "ether",
               "cls": "crypto", "grp": "Crypto", "dp": 2, "per_point": 1,
               "size_note": "1 lot = 1 ETH = $1/pt", "spread_est": 1.2,
               "candles": "ETH-USD", "news_sym": "ETH-USD", "session_filter": False,
               "rt": True, "pred_file": _pf("predictions_eth.json")},
    "SOLUSD": {"tv": "COINBASE:SOLUSD", "name": "SOLANA", "word": "solana",
               "cls": "crypto", "grp": "Crypto", "dp": 2, "per_point": 1,
               "size_note": "1 lot = 1 SOL = $1/pt", "spread_est": 0.05,
               "candles": "SOL-USD", "news_sym": "SOL-USD", "session_filter": False,
               "rt": True, "pred_file": _pf("predictions_sol.json")},
    "XRPUSD": {"tv": "COINBASE:XRPUSD", "name": "XRP", "word": "XRP",
               "cls": "crypto", "grp": "Crypto", "dp": 4, "per_point": 1,
               "size_note": "1 lot = 1 XRP = $1/pt", "spread_est": 0.001,
               "candles": "XRP-USD", "news_sym": "XRP-USD", "session_filter": False,
               "rt": True, "pred_file": _pf("predictions_xrp.json")},
    "EURUSD": {"tv": "OANDA:EURUSD", "name": "EUR / USD", "word": "the euro",
               "cls": "anti_usd", "grp": "FX Majors", "dp": 5, "per_point": 100000,
               "size_note": "1 lot = 100k = $10/pip", "spread_est": 0.00012,
               "candles": "EURUSD=X", "news_sym": "EURUSD=X", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_eur.json")},
    "GBPUSD": {"tv": "OANDA:GBPUSD", "name": "GBP / USD", "word": "the pound",
               "cls": "anti_usd", "grp": "FX Majors", "dp": 5, "per_point": 100000,
               "size_note": "1 lot = 100k = $10/pip", "spread_est": 0.00015,
               "candles": "GBPUSD=X", "news_sym": "GBPUSD=X", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_gbp.json")},
    "AUDUSD": {"tv": "OANDA:AUDUSD", "name": "AUD / USD", "word": "the aussie",
               "cls": "anti_usd", "grp": "FX Majors", "dp": 5, "per_point": 100000,
               "size_note": "1 lot = 100k = $10/pip", "spread_est": 0.00015,
               "candles": "AUDUSD=X", "news_sym": "AUDUSD=X", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_aud.json")},
    "NZDUSD": {"tv": "OANDA:NZDUSD", "name": "NZD / USD", "word": "the kiwi",
               "cls": "anti_usd", "grp": "FX Majors", "dp": 5, "per_point": 100000,
               "size_note": "1 lot = 100k = $10/pip", "spread_est": 0.0002,
               "candles": "NZDUSD=X", "news_sym": "NZDUSD=X", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_nzd.json")},
    "USDJPY": {"tv": "OANDA:USDJPY", "name": "USD / JPY", "word": "dollar-yen",
               "cls": "pro_usd", "grp": "FX Majors", "dp": 3, "per_point": None,
               "per_point_dynamic": True, "size_note": "1 lot = 100k, pip ~ 1000/px",
               "spread_est": 0.015, "candles": "USDJPY=X", "news_sym": "USDJPY=X",
               "session_filter": True, "rt": True, "pred_file": _pf("predictions_jpy.json")},
    "USDCAD": {"tv": "OANDA:USDCAD", "name": "USD / CAD", "word": "dollar-loonie",
               "cls": "pro_usd", "grp": "FX Majors", "dp": 5, "per_point": 100000,
               "size_note": "1 lot = 100k = $10/pip", "spread_est": 0.0002,
               "candles": "USDCAD=X", "news_sym": "USDCAD=X", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_cad.json")},
    "US30": {"tv": "OANDA:US30USD", "name": "DOW 30", "word": "the Dow",
             "cls": "index", "grp": "Indices", "dp": 1, "per_point": 1,
             "size_note": "$1 / point (CFD)", "spread_est": 2.0,
             "candles": "^DJI", "news_sym": "^DJI", "session_filter": True,
             "rt": True, "pred_file": _pf("predictions_us30.json")},
    "NAS100": {"tv": "NASDAQ:NDX", "name": "NASDAQ 100", "word": "the Nasdaq",
               "cls": "index", "grp": "Indices", "dp": 1, "per_point": 1,
               "size_note": "$1 / point (CFD)", "spread_est": 1.5,
               "candles": "^NDX", "news_sym": "^NDX", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_nas.json")},
    "USOIL": {"tv": "NYMEX:CL1!", "name": "WTI CRUDE", "word": "oil",
              "cls": "energy", "grp": "Energy", "dp": 2, "per_point": 1000,
              "size_note": "1 lot = 1000 bbl = $1000/pt", "spread_est": 0.03,
              "candles": "CL=F", "news_sym": "CL=F", "session_filter": True,
              "rt": False, "pred_file": _pf("predictions_oil.json")},
}
for _s, _c in SYMBOLS.items():
    _c["tv_chart"] = _c["tv"]
    _c["macro_w"] = CLASS_MACRO[_c["cls"]]["w"]

# multi-timeframe matrix: TradingView scanner suffixes (1m is the floor)
TFS = [("1m", "|1"), ("5m", "|5"), ("15m", "|15"), ("30m", "|30"),
       ("1h", "|60"), ("4h", "|240"), ("1D", "")]
TF_FIELDS = ["Recommend.All", "RSI", "ADX", "MACD.macd", "MACD.signal",
             "EMA20", "EMA50", "Mom"]
BASE_FIELDS = ["close", "change", "high", "low", "volume",
               "average_volume_10d_calc", "ATR", "ATR|60", "ATR|15",
               "Stoch.K|15", "EMA200|60", "EMA200",
               "Pivot.M.Classic.S1", "Pivot.M.Classic.S2",
               "Pivot.M.Classic.R1", "Pivot.M.Classic.R2",
               "Pivot.M.Classic.Middle"]
TV_FIELDS = BASE_FIELDS + [f + suf for _, suf in TFS for f in TF_FIELDS]

MACRO_SYMS = [
    ("dxy",   "DX-Y.NYB", "DXY DOLLAR IDX", "%"),
    ("us10y", "^TNX",     "US 10Y YIELD",   "bps"),
    ("us2y",  "2YY=F",    "US 2Y YIELD",    "bps"),
    ("vix",   "^VIX",     "VIX",            "%"),
    ("oil",   "CL=F",     "WTI CRUDE",      "%"),
    ("silver","SI=F",     "SILVER",         "%"),
    ("copper","HG=F",     "COPPER",         "%"),
    ("spx",   "ES=F",     "S&P500 FUT",     "%"),
    ("ndq",   "NQ=F",     "NASDAQ FUT",     "%"),
    ("gcf",   "GC=F",     "GOLD FUT GC",    "%"),
]
# per-symbol qualitative impact, derived from each symbol's asset-class profile
MACRO_IMPACT = {s: CLASS_MACRO[c["cls"]]["impact"] for s, c in SYMBOLS.items()}
MACRO_EXPLAIN = {
    "dxy":   "Strength of the US dollar against major currencies",
    "us10y": "Interest the US government pays to borrow for 10 years",
    "us2y":  "2-year rate - tracks Fed policy expectations most closely",
    "vix":   "Wall Street's fear gauge, from S&P option prices",
    "oil":   "WTI crude - the economy's energy cost input",
    "silver":"Gold's high-beta sibling metal",
    "copper":"Industrial metal - global growth proxy",
    "spx":   "US equity futures - broad risk appetite",
    "ndq":   "Tech-heavy equity futures - high-beta risk appetite",
    "gcf":   "Gold futures - safe-haven flow reference",
}

# per-symbol WHY text, derived from each symbol's asset-class profile
MACRO_ASSET_WHY = {s: CLASS_MACRO[c["cls"]]["why"] for s, c in SYMBOLS.items()}

EXPIRY_S = 6 * 3600
COOLDOWN_S = 300
PENDING_TTL_S = 2 * 3600   # unfilled limit/stop orders are cancelled after this
SCALE_OUT = 0.5            # fraction banked at TP1; runner stop moves to entry
TP_R = (1.5, 3.0, 4.5)     # TP1/TP2/TP3 in R; protocol minimum is 1.5R to TP1

# Desk risk governor (all instruments combined, desk-timezone trading day).
# Defaults follow the analyst protocol: 0.5% per trade, 2% daily stop = 4R,
# max 2% concurrent risk = 4 open tickets, A-grade only after 2 straight losses.
DAILY_STOP_R = float(os.environ.get("DESK_DAILY_STOP_R", "4"))
MAX_OPEN = int(os.environ.get("DESK_MAX_OPEN", "4"))
LOSS_STREAK_TIGHTEN = int(os.environ.get("DESK_LOSS_STREAK_TIGHTEN", "2"))
# Correlated exposure: three crypto shorts are one bet, not three. Open tickets
# are capped per risk cluster (crypto, metals, indices, energy, and FX majors by
# the direction they put on the US dollar).
MAX_PER_CLUSTER = int(os.environ.get("DESK_MAX_PER_CLUSTER", "1"))

try:
    # ZoneInfo when tz data exists; exact rule-based zones otherwise (Windows
    # Python ships without tz data unless the tzdata package is installed).
    from deskzones import get_zone
    _LON = get_zone("Europe/London")
    _NY = get_zone("America/New_York")
    DESK_TZ = get_zone(os.environ.get("DESK_TZ", "Africa/Nairobi"))
except Exception:          # unknown DESK_TZ without tzdata: fixed UTC session hours
    _LON = _NY = DESK_TZ = None
AUTH_FILE = os.path.join(DATA_DIR, "tv_auth.json")
DASH_FILE = os.path.join(BASE_DIR, "dashboard.html")   # read-only shipped asset
JOURNAL_FILE = os.path.join(BASE_DIR, "journal.html")  # automatic trade journal sheet
TRACKER_MAX_BODY = 1024 * 1024  # broker history imports can be large


def _router_module():
    """Portfolio router (route and gate, D-011). Optional, like the tracker."""
    try:
        import portfolio_router
        return portfolio_router
    except Exception as e:
        print(f"router unavailable: {e}", file=sys.stderr)
        return None


def _tracker_module():
    """Import the Trading OS tracker lazily so the engine runs even without it."""
    try:
        import trading_tracker
        return trading_tracker
    except Exception as e:  # missing trading_os/ on an older deploy
        print(f"tracker unavailable: {e}", file=sys.stderr)
        return None


def _paper_tickets():
    return {s: list(t.resolved) for s, t in trackers.items()}


# ---------------------------------------------------------- Northcharts Connect
# One backend, two channels: the agent panel in the UI and remote MCP clients
# (ChatGPT, Claude) run the same read-only tools over the same engine state.
_connect = None
_connect_lock = threading.RLock()


def _owner_password():
    return (os.environ.get("NORTHCHART_OWNER_PASS") or os.environ.get("SIGNALDESK_PASS")
            or AUTH_PASS or None)


def roster_payload():
    with state_lock:
        rows = []
        for s, c in SYMBOLS.items():
            st = latest.get(s) or {}
            rows.append({
                "sym": s, "grp": c.get("grp"), "name": c.get("name"),
                "status": st.get("status", "starting"),
                "direction": st.get("direction"),
                "price": st.get("price"),
                "grade": st.get("grade"),
                "confidence": st.get("confidence"),
                "tradeable": st.get("tradeable"),
                "mode": (st.get("desk_action") or {}).get("mode"),
            })
        gov = dict(governor_state)
    return {"ts": time.strftime("%H:%M:%S"), "symbols": rows, "governor": gov}


def _latest_copy(sym):
    with state_lock:
        return json.loads(json.dumps(latest.get(sym) or {}, default=str))


def _route_preview(sym):
    mod = _router_module()
    if mod is None:
        return {"ok": False, "error": "router not installed"}
    _, _, out, _ = mod.handle("GET", "/api/router/route", {"sym": [sym], "preview": ["1"]}, None,
                              latest_signal=_latest_copy)
    return json.loads(out)


def _portfolio_summary():
    mod = _tracker_module()
    if mod is None:
        return {"ok": False, "error": "tracker not installed"}
    _, _, out, _ = mod.handle("GET", "/api/tracker/summary", {}, None, paper_source=_paper_tickets)
    return json.loads(out)


def _candles(sym, limit=96):
    """15m OHLC bars for charts. Futures proxies (GC=F, SI=F, CL=F) are shifted
    by the spot-futures basis so they line up with the desk's spot levels, and
    the response says so."""
    with state_lock:
        cc = dict(candle_cache.get(sym) or {})
        st = latest.get(sym) or {}
    bars = [list(b) for b in (cc.get("ohlc") or [])][-max(10, min(160, int(limit))):]
    src = cc.get("source") or SYMBOLS[sym].get("candles")
    out = {"symbol": sym, "interval": "15m", "source": f"Yahoo Finance {src}", "basis": 0.0,
           "bars": [], "price": st.get("price"), "updated": cc.get("ts")}
    if not bars:
        return out
    dp = SYMBOLS[sym].get("dp", 2)
    px = st.get("price")
    if src and src.endswith("=F") and isinstance(px, (int, float)) and bars[-1][4]:
        basis = px - bars[-1][4]
        if abs(basis) / px < 0.03:
            out["basis"] = round(basis, dp)
            out["source"] += (f" futures, shifted {basis:+.{dp}f} to spot" if round(basis, dp)
                              else " futures")
            bars = [[b[0]] + [v + basis for v in b[1:]] for b in bars]
    out["bars"] = [{"t": int(b[0]), "o": round(b[1], dp), "h": round(b[2], dp), "l": round(b[3], dp),
                    "c": round(b[4], dp)} for b in bars]
    return out


_journal = None
_accounts = None
_user_journals = {}
OWNER_ONLY_PREFIXES = ("/api/router/", "/api/tv_login", "/api/agent/revoke", "/advisor/install.cmd")
# The cloud Advisor reads the desk through the normal API as each user. This token, made fresh at start-up
# and never sent to a browser, is accepted only from this machine.
import secrets as _secrets
INTERNAL_TOKEN = _secrets.token_urlsafe(32)
ADVISOR_HUB = None
INGEST_PATHS = ("/api/tracker/import/fills", "/api/ingest/")


def accounts_service():
    global _accounts
    with _connect_lock:
        if _accounts is None:
            import northchart_accounts as na
            _accounts = na.Accounts(DATA_DIR, lambda: os.environ.get("SIGNALDESK_USER") or AUTH_USER,
                                    lambda: os.environ.get("SIGNALDESK_PASS") or AUTH_PASS)
        return _accounts


_vault = None
_bars = None
STATIC_DIR = os.path.join(BASE_DIR, "static")
STATIC_TYPES = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".png": "image/png", ".svg": "image/svg+xml", ".txt": "text/plain; charset=utf-8",
                ".LICENSE": "text/plain; charset=utf-8"}


def bars_service():
    global _bars
    with _connect_lock:
        if _bars is None:
            import northchart_chart as nch
            _bars = nch.Bars(lambda: SYMBOLS, lambda s: latest.get(s))
        return _bars


def broker_connections(u=None):
    """This request's user's broker connections."""
    global _vault
    import northchart_accounts as na
    import northchart_brokers as nb
    u = u or na.current_user.get()
    with _connect_lock:
        if _vault is None:
            _vault = nb.Vault(DATA_DIR)
    return nb.Connections(accounts_service().user_dir(u), _vault, _tracker_module)


_billing = None
_fx = {"rate": None, "ts": 0}


def _usdkes():
    """USD to KES for pricing: cached for 12 hours, from Yahoo; None when unreachable."""
    if time.time() - _fx["ts"] < 12 * 3600:
        return _fx["rate"]
    _fx["ts"] = time.time()
    try:
        req = urllib.request.Request("https://query1.finance.yahoo.com/v8/finance/chart/USDKES=X?range=5d&interval=1d",
                                     headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            meta = json.loads(r.read())["chart"]["result"][0]["meta"]
        _fx["rate"] = float(meta.get("regularMarketPrice") or 0) or None
    except Exception:
        pass
    return _fx["rate"]


def billing_service():
    global _billing, _vault
    with _connect_lock:
        if _billing is None:
            import northchart_billing as nbl
            import northchart_brokers as nb
            if _vault is None:
                _vault = nb.Vault(DATA_DIR)
            _billing = nbl.Billing(DATA_DIR, accounts_service(), _vault, _usdkes)
        return _billing


def _plan_allows(u, feature):
    import northchart_billing as nbl
    try:
        billing_service().require(u, feature)
        return True
    except nbl.Upgrade:
        return False


AUTO_KINDS = ("bridge", "metaapi", "tradingview")


def _require_broker_room(u, conns, match=None):
    """Plan check before a new automatic broker connection is added."""
    if match and any(all(c.get(k) == v for k, v in match.items()) for c in conns.list()):
        return    # already connected: no new slot needed
    used = sum(1 for c in conns.list() if c.get("kind") in AUTO_KINDS)
    billing_service().require_room(u, "brokers", used)


def metaapi_client():
    tok = os.environ.get("NORTHCHART_METAAPI_TOKEN")
    if not tok:
        return None
    import northchart_brokers as nb
    return nb.MetaApi(tok)


def sync_all_brokers(min_age=600):
    """Pull MetaApi trades for every user (called by the poller)."""
    api = metaapi_client()
    if api is None:
        return
    users = [None] + [u for u in accounts_service().data["users"].values() if not _is_owner(u)]
    for u in users:
        if u is not None and not _plan_allows(u, "metaapi"):
            continue    # plan lapsed or below Pro: MetaApi sync pauses, data stays
        enter_user(u)
        conns = broker_connections(u)
        for c in conns.list():
            if c.get("kind") == "metaapi" and time.time() - (c.get("last_sync") or 0) >= min_age:
                try:
                    conns.sync_metaapi(c["id"], api)
                except Exception as e:
                    print(f"brokers: {c['id']}: {e}", file=sys.stderr)
    enter_user(None)


_google = None


def _google_enabled():
    import northchart_google as ng
    return ng.enabled()


def _google_service():
    global _google
    import northchart_google as ng
    with _connect_lock:
        if _google is None:
            _google = ng.GoogleAuth()
        return _google


def _account_login(email, password):
    import northchart_accounts as na
    try:
        u, tok = accounts_service().login(email, password, "oauth")
        accounts_service().logout(tok)          # OAuth only needs to know who approved
        return u["uid"]
    except na.AuthError:
        return None


def _is_owner(u):
    return not u or u.get("role") == "owner"


def enter_user(u):
    """Point this request thread at one user's data (journal, tracker)."""
    import northchart_accounts as na
    na.current_user.set(u)
    mod = _tracker_module()
    if mod is not None and hasattr(mod, "set_root"):
        mod.set_root(None if _is_owner(u) else os.path.join(accounts_service().user_dir(u), "trading_os_data"))


def journal_service(user=None):
    """The journal for this request's user. Desk history is shared; review notes are per user."""
    global _journal
    import northchart_accounts as na
    u = user or na.current_user.get()
    with _connect_lock:
        if _journal is None:
            import northchart_journal as nj
            _journal = nj.Journal(DATA_DIR, lambda: SYMBOLS, _tracker_module)
        if _is_owner(u):
            return _journal
        j = _user_journals.get(u["uid"])
        if j is None:
            import northchart_journal as nj
            _journal._load()
            j = nj.Journal(accounts_service().user_dir(u), lambda: SYMBOLS, _tracker_module)
            j.history, j.last_snap, j.lock, j.hist_path, j._loaded = (
                _journal.history, _journal.last_snap, _journal.lock, _journal.hist_path, True)
            _user_journals[u["uid"]] = j
        return j


_playbook_cache = {}


def playbook_store(user=None):
    """Prop accounts for the Playbook risk room, kept per user beside their journal."""
    import northchart_accounts as na
    import northchart_playbook as npb
    u = user or na.current_user.get()
    if _is_owner(u):
        return npb.Store(os.path.join(DATA_DIR, "playbook_accounts.json"))
    return npb.Store(os.path.join(accounts_service().user_dir(u), "playbook_accounts.json"), defaults=[])


def playbook_data(user=None, fresh=False):
    """Everything the Playbook page shows. Heavy parts (Monte Carlo) are cached for two minutes."""
    import northchart_accounts as na
    import northchart_playbook as npb
    u = user or na.current_user.get()
    key = (u or {}).get("uid", "owner")
    hit = _playbook_cache.get(key)
    if hit and not fresh and time.time() - hit[0] < 120:
        return hit[1]
    rs, src = [], "your journal"
    try:
        rows = journal_service(u).sheet().get("rows") or []
        rs = [r["r"] for r in rows if r.get("status") == "Complete" and r.get("origin") != "Desk paper"
              and isinstance(r.get("r"), (int, float))]
    except Exception as e:
        print(f"playbook: journal: {e}", file=sys.stderr)
    if len(rs) < npb.MIN_TRADES:
        with state_lock:
            paper = [p["r"] for t in trackers.values() for p in t.resolved if isinstance(p.get("r"), (int, float))]
        if len(paper) >= npb.MIN_TRADES:
            rs_for_odds, src = paper, "the desk's own paper record"
        else:
            rs_for_odds = rs
    else:
        rs_for_odds = rs
    closes = None
    try:
        closes = npb.fetch_daily(SYMBOLS["XAUUSD"].get("candles") or "GC=F")
    except Exception as e:
        print(f"playbook: daily closes: {e}", file=sys.stderr)
    out = npb.payload(playbook_store(u).load(), rs_for_odds, src, closes)
    out["edge"] = npb.edge_stats(rs)             # the lab always judges the trader's own trades
    out["edge_source"] = "your journal"
    if rs_for_odds is not rs and len(rs_for_odds) >= npb.MIN_TRADES:
        out["desk_edge"] = npb.edge_stats(rs_for_odds)
    _playbook_cache[key] = (time.time(), out)
    return out


def connect_service():
    global _connect
    with _connect_lock:
        if _connect is None:
            import northchart_connect as nc
            _connect = nc.Connect({
                "symbols": lambda: SYMBOLS,
                "latest": _latest_copy,
                "roster": roster_payload,
                "brief": lambda s: precifarm_brief_for(s, None),
                "ask": copilot_answer,
                "route_preview": _route_preview,
                "portfolio": _portfolio_summary,
                "candles": _candles,
                "journal": lambda limit: journal_service().sheet(limit=limit),
                "owner_password": _owner_password,
                "accounts_enabled": lambda: accounts_service().has_users(),
                "account_login": _account_login,
                "user_exists": lambda uid: bool(accounts_service().get(uid)),
                "enter_user": lambda uid: enter_user(accounts_service().get(uid) if uid else None),
                "is_owner": lambda: _is_owner(__import__("northchart_accounts").current_user.get()),
                "plan_allows_connect": lambda uid: _plan_allows(accounts_service().get(uid) if uid else None, "connect"),
            }, DATA_DIR)
        return _connect

state_lock = threading.Lock()
latest = {s: {"status": "starting"} for s in SYMBOLS}
price_history = {s: deque(maxlen=480) for s in SYMBOLS}
macro_cache = {"source": None, "items": {}, "ts": None}
candle_cache = {s: {} for s in SYMBOLS}
news_cache = {s: [] for s in SYMBOLS}
alerts = {s: deque(maxlen=40) for s in SYMBOLS}
prev_state = {s: {} for s in SYMBOLS}
tv_auth = {"sessionid": None, "sessionid_sign": None, "username": None}


def clamp(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


def desk_day(epoch=None):
    """Trading-day key (mm-dd) in the desk timezone (EAT by default)."""
    epoch = time.time() if epoch is None else epoch
    if DESK_TZ is None:
        return time.strftime("%m-%d", time.gmtime(epoch))
    return datetime.fromtimestamp(epoch, DESK_TZ).strftime("%m-%d")


def market_session(cfg, now=None):
    """Session name + liquidity tier from London/New York local clocks, so
    the windows follow UK and US daylight saving. Non-crypto markets are
    closed from Friday 17:00 to Sunday 17:00 New York time."""
    if not cfg.get("session_filter"):
        return {"name": "CRYPTO 24/7", "liq": "normal", "open": True}
    now = now or datetime.now(timezone.utc)
    if _NY is None:
        h, wd = now.hour, now.weekday()
        if wd == 5 or (wd == 4 and h >= 21) or (wd == 6 and h < 21):
            return {"name": "MARKET CLOSED", "liq": "closed", "open": False}
        lon_on, ny_on = 7 <= h < 16, 12 <= h < 21
    else:
        ny = now.astimezone(_NY)
        wd = ny.weekday()
        if wd == 5 or (wd == 4 and ny.hour >= 17) or (wd == 6 and ny.hour < 17):
            return {"name": "MARKET CLOSED", "liq": "closed", "open": False}
        lon_on = 8 <= now.astimezone(_LON).hour < 17
        ny_on = 8 <= ny.hour < 17
    if lon_on and ny_on:
        return {"name": "LDN/NY OVERLAP", "liq": "high", "open": True}
    if lon_on:
        return {"name": "LONDON", "liq": "high", "open": True}
    if ny_on:
        return {"name": "NEW YORK", "liq": "normal", "open": True}
    return {"name": "ASIA/PACIFIC", "liq": "low", "open": True}


def load_auth():
    try:
        with open(AUTH_FILE, "r") as f:
            tv_auth.update(json.load(f))
    except Exception:
        pass


def save_auth():
    try:
        with open(AUTH_FILE, "w") as f:
            json.dump(tv_auth, f)
    except Exception:
        pass


def tv_cookie_header():
    if not tv_auth.get("sessionid"):
        return None
    c = f"sessionid={tv_auth['sessionid']}"
    if tv_auth.get("sessionid_sign"):
        c += f"; sessionid_sign={tv_auth['sessionid_sign']}"
    return c


# ---------------------------------------------------------------- feeds

def http_get(url, cookie=None, timeout=10):
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "*/*"}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def http_json(url, cookie=None):
    return json.loads(http_get(url, cookie))


def fetch_tv(tv_symbol):
    qs = urllib.parse.urlencode({"symbol": tv_symbol,
                                 "fields": ",".join(TV_FIELDS),
                                 "no_404": "true"})
    return http_json(f"https://scanner.tradingview.com/symbol?{qs}",
                     cookie=tv_cookie_header())


def fetch_yahoo_quote(sym):
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           f"{urllib.parse.quote(sym)}?interval=5m&range=1d")
    meta = http_json(url)["chart"]["result"][0]["meta"]
    last, prev = meta.get("regularMarketPrice"), meta.get("chartPreviousClose")
    if last is None or not prev:
        return None
    return {"last": last, "chg_pct": round((last / prev - 1) * 100, 2),
            "chg_net": round(last - prev, 4)}


def fetch_bloomberg_macro():
    try:
        import blpapi
    except ImportError:
        return None
    try:
        opts = blpapi.SessionOptions()
        opts.setServerHost("localhost")
        opts.setServerPort(8194)
        sess = blpapi.Session(opts)
        if not sess.start() or not sess.openService("//blp/refdata"):
            return None
        svc = sess.getService("//blp/refdata")
        req = svc.createRequest("ReferenceDataRequest")
        tickers = {"DXY Index": "dxy", "USGG10YR Index": "us10y",
                   "USGG2YR Index": "us2y", "VIX Index": "vix",
                   "CL1 Comdty": "oil", "SI1 Comdty": "silver",
                   "HG1 Comdty": "copper", "ES1 Index": "spx",
                   "NQ1 Index": "ndq", "GC1 Comdty": "gcf"}
        for t in tickers:
            req.getElement("securities").appendValue(t)
        for f in ("PX_LAST", "CHG_PCT_1D", "CHG_NET_1D"):
            req.getElement("fields").appendValue(f)
        sess.sendRequest(req)
        out = {}
        while True:
            ev = sess.nextEvent(3000)
            for msg in ev:
                if not msg.hasElement("securityData"):
                    continue
                sd = msg.getElement("securityData")
                for i in range(sd.numValues()):
                    row = sd.getValueAsElement(i)
                    key = tickers.get(row.getElementAsString("security"))
                    fd = row.getElement("fieldData")
                    if key and fd.hasElement("PX_LAST"):
                        out[key] = {
                            "last": fd.getElementAsFloat("PX_LAST"),
                            "chg_pct": (fd.getElementAsFloat("CHG_PCT_1D")
                                        if fd.hasElement("CHG_PCT_1D") else 0.0),
                            "chg_net": (fd.getElementAsFloat("CHG_NET_1D")
                                        if fd.hasElement("CHG_NET_1D") else 0.0)}
            if ev.eventType() == blpapi.Event.RESPONSE:
                break
        sess.stop()
        return out or None
    except Exception:
        return None


def refresh_macro():
    items, source = fetch_bloomberg_macro(), "BLOOMBERG"
    if not items:
        source = "WEB FEEDS"
        items = {}
        for key, ysym, _, _ in MACRO_SYMS:
            try:
                q = fetch_yahoo_quote(ysym)
                if q:
                    items[key] = q
            except Exception:
                pass
    for k in ("us10y", "us2y"):
        if k in items:
            items[k]["chg_bps"] = round(items[k]["chg_net"] * 100, 1)
    macro_cache.update({"source": source, "items": items,
                        "ts": time.strftime("%H:%M:%S"),
                        "epoch": int(time.time())})


def macro_score_for(weights):
    items = macro_cache.get("items", {})
    score, contribs = 0.0, {}
    if "dxy" in items and "dxy" in weights:
        c = clamp(items["dxy"]["chg_pct"] / 0.5) * weights["dxy"]
        contribs["dxy"] = round(c, 3)
        score += c
    if "us10y" in items and "us10y" in weights:
        c = clamp(items["us10y"].get("chg_bps", 0) / 8) * weights["us10y"]
        contribs["us10y"] = round(c, 3)
        score += c
    if "vix" in items and "vix" in weights:
        c = clamp(items["vix"]["chg_pct"] / 10) * weights["vix"]
        contribs["vix"] = round(c, 3)
        score += c
    return round(clamp(score), 3), contribs


def refresh_candles(sym):
    """15m candles -> latest fractal swing high/low as offsets from close."""
    data = http_json("https://query1.finance.yahoo.com/v8/finance/chart/"
                     f"{urllib.parse.quote(SYMBOLS[sym]['candles'])}"
                     "?interval=15m&range=2d")
    res0 = data["chart"]["result"][0]
    q = res0["indicators"]["quote"][0]
    stamps = res0.get("timestamp") or []
    hs, ls, cs = [], [], []
    ohlc = []
    for i, (h, l, c) in enumerate(zip(q["high"], q["low"], q["close"])):
        if h is not None and l is not None and c is not None:
            hs.append(h)
            ls.append(l)
            cs.append(c)
            o = (q.get("open") or [None] * len(q["close"]))[i]
            if i < len(stamps):
                ohlc.append([stamps[i], o if o is not None else c, h, l, c])
    # Keep the bars for charts (agent desk and the get_candles tool).
    candle_cache[sym]["ohlc"] = ohlc[-160:]
    candle_cache[sym]["source"] = SYMBOLS[sym]["candles"]
    if len(cs) < 10:
        return
    ref = cs[-1]
    swing_hi = swing_lo = None
    for i in range(len(hs) - 3, 1, -1):
        if swing_hi is None and hs[i] == max(hs[i - 2:i + 3]):
            swing_hi = hs[i]
        if swing_lo is None and ls[i] == min(ls[i - 2:i + 3]):
            swing_lo = ls[i]
        if swing_hi is not None and swing_lo is not None:
            break
    candle_cache[sym].update({
        "hi_off": round(swing_hi - ref, 6) if swing_hi is not None else None,
        "lo_off": round(ref - swing_lo, 6) if swing_lo is not None else None,
        "ts": time.strftime("%H:%M:%S")})


# ---------------------------------------------------------------- news

NEWS_CATS = [
    ("FED", ["fed", "fomc", "powell", "rate decision", "federal reserve"]),
    ("INFLATION", ["inflation", "cpi", "ppi", "pce", "price index"]),
    ("GEOPOLITICS", ["war", "geopolit", "sanction", "conflict", "military",
                     "tension", "attack"]),
    ("EMPLOYMENT", ["jobs", "payroll", "unemployment", "labor", "jobless"]),
    ("CENTRAL BANKS", ["ecb", "boj", "boe", "central bank", "pboc", "snb"]),
    ("COMMODITIES", ["gold", "silver", "oil", "commodit", "metal", "mining"]),
]
BULL_KW = {"XAUUSD": ["rate cut", "dovish", "safe haven", "haven demand",
                      "dollar weak", "yields fall", "yields slip", "tension",
                      "war", "inflation fear", "record high", "rally",
                      "surge", "gain"],
           "BTCUSD": ["etf inflow", "adoption", "rally", "surge", "rate cut",
                      "dovish", "dollar weak", "record high", "gain",
                      "institutional buy"]}
BEAR_KW = {"XAUUSD": ["rate hike", "hawkish", "dollar strength", "dollar rise",
                      "yields rise", "yields jump", "profit taking", "fall",
                      "drop", "slump", "sell-off", "selloff"],
           "BTCUSD": ["crackdown", "ban", "hack", "outflow", "rate hike",
                      "hawkish", "risk-off", "fall", "drop", "slump",
                      "sell-off", "selloff", "liquidation"]}


def fetch_news(sym):
    url = ("https://feeds.finance.yahoo.com/rss/2.0/headline?s="
           f"{urllib.parse.quote(SYMBOLS[sym]['news_sym'])}&region=US&lang=en-US")
    xml = http_get(url, timeout=12)
    out = []
    for m in re.finditer(r"<item>(.*?)</item>", xml, re.S):
        item = m.group(1)
        t = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", item, re.S)
        lk = re.search(r"<link>(.*?)</link>", item, re.S)
        dt = re.search(r"<pubDate>(.*?)</pubDate>", item, re.S)
        if not t:
            continue
        title = t.group(1).strip()
        low = title.lower()
        cat = next((c for c, kws in NEWS_CATS
                    if any(k in low for k in kws)), "MARKETS")
        gen_bull = ["rally", "surge", "gain", "record high", "beat", "rise",
                    "climb", "rate cut", "dovish"]
        gen_bear = ["fall", "drop", "slump", "sell-off", "selloff", "miss",
                    "decline", "rate hike", "hawkish"]
        bull = sum(1 for k in BULL_KW.get(sym, gen_bull) if k in low)
        bear = sum(1 for k in BEAR_KW.get(sym, gen_bear) if k in low)
        impact = "BULLISH" if bull > bear else ("BEARISH" if bear > bull
                                                else "NEUTRAL")
        conf = "MED" if abs(bull - bear) >= 2 else ("LOW" if bull or bear
                                                    else "-")
        out.append({"title": title[:160],
                    "link": (lk.group(1).strip() if lk else ""),
                    "date": (dt.group(1).strip()[:22] if dt else ""),
                    "cat": cat, "impact": impact, "conf": conf})
        if len(out) >= 12:
            break
    if out:
        news_cache[sym] = out


# ---------------------------------------------------------------- TV account

def tv_login_password(username, password):
    import http.cookiejar
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
    try:
        opener.open(urllib.request.Request(
            "https://www.tradingview.com/", headers={"User-Agent": ua}),
            timeout=15).read()
    except Exception:
        pass
    data = urllib.parse.urlencode({"username": username, "password": password,
                                   "remember": "on"}).encode()
    req = urllib.request.Request(
        "https://www.tradingview.com/accounts/signin/", data=data,
        headers={"User-Agent": ua, "Accept": "application/json",
                 "Referer": "https://www.tradingview.com/",
                 "Origin": "https://www.tradingview.com",
                 "X-Requested-With": "XMLHttpRequest"})
    try:
        with opener.open(req, timeout=15) as r:
            body = json.loads(r.read().decode())
    except Exception as e:
        return {"ok": False, "error": f"signin request failed: {e}"}
    if body.get("error"):
        return {"ok": False, "error": str(body["error"])}
    sid = next((c.value for c in jar if c.name == "sessionid"), None)
    sign = next((c.value for c in jar if c.name == "sessionid_sign"), None)
    user = (body.get("user") or {}).get("username") or username
    if not sid:
        return {"ok": False, "error": "no session cookie returned (captcha or "
                "2FA) - use the session cookie method"}
    return {"ok": True, "sessionid": sid, "sessionid_sign": sign,
            "username": user}


def tv_validate_cookie(sid, sign=None):
    cookie = f"sessionid={sid}"
    if sign:
        cookie += f"; sessionid_sign={sign}"
    try:
        html = http_get("https://www.tradingview.com/", cookie=cookie,
                        timeout=15)
    except Exception:
        return None
    if '"is_authenticated":true' in html or '"is_authenticated": true' in html:
        m = re.search(r'"username"\s*:\s*"([^"]+)"', html)
        return m.group(1) if m else "(authenticated)"
    return None


# ---------------------------------------------------------------- model

def cell(v, kind):
    """Heatmap cell state: 1 bull / -1 bear / 0 neutral, plus display value."""
    if v is None:
        return {"s": 0, "v": None}
    return {"s": kind(v), "v": round(v, 1) if isinstance(v, float) else v}


def build_matrix(d):
    rows = []
    for label, suf in TFS:
        g = lambda f: d.get(f + suf)
        rec, rsi, adx = g("Recommend.All"), g("RSI"), g("ADX")
        macd = (g("MACD.macd") - g("MACD.signal")) \
            if g("MACD.macd") is not None and g("MACD.signal") is not None else None
        e20, e50, mom, px = g("EMA20"), g("EMA50"), g("Mom"), d.get("close")
        trend = None
        if e20 and e50 and px:
            trend = 1 if (e20 > e50 and px > e20) else \
                (-1 if (e20 < e50 and px < e20) else 0)
        ema = None
        if e20 and e50:
            ema = 1 if e20 > e50 else -1
        rows.append({
            "tf": label,
            "trend": {"s": trend if trend is not None else 0, "v": None},
            "mom": cell(mom, lambda v: 1 if v > 0 else (-1 if v < 0 else 0)),
            "rsi": cell(rsi, lambda v: 1 if v > 55 else (-1 if v < 45 else 0)),
            "macd": cell(macd, lambda v: 1 if v > 0 else (-1 if v < 0 else 0)),
            "adx": cell(adx, lambda v: 1 if v >= 25 else (0 if v >= 18 else -1)),
            "ema": {"s": ema if ema is not None else 0, "v": None},
            "rating": cell(rec, lambda v: 1 if v > 0.1 else (-1 if v < -0.1 else 0)),
        })
    return rows


def build_scores(sym, d, matrix, macro, session, regime, structure_s, conf):
    W = {"1m": 0.5, "5m": 0.8, "15m": 1.2, "30m": 1.0, "1h": 1.5,
         "4h": 1.2, "1D": 0.8}
    tw = sum(W.values())
    trend_s = sum(r["trend"]["s"] * W[r["tf"]] for r in matrix) / tw * 100
    mom_s = sum((r["macd"]["s"] + r["mom"]["s"]) / 2 * W[r["tf"]]
                for r in matrix) / tw * 100
    vol, avg_vol = d.get("volume"), d.get("average_volume_10d_calc")
    volu_s = 0.0
    if vol and avg_vol:
        ratio = vol / avg_vol
        volu_s = clamp((ratio - 1) * 1.2) * 100 * (1 if trend_s >= 0 else -1)
    vola_s = {"LOW": 20, "NORMAL": 50, "HIGH": -20, "EXTREME": -60}.get(
        regime.get("vol", ""), 0)
    liq_s = {"high": 60, "normal": 20, "low": -50,
             "closed": -100}.get(session.get("liq"), 0)
    # flow proxy: 1h+4h weighted TV rating = where systematic flow points
    rec60 = d.get("Recommend.All|60") or 0
    rec240 = d.get("Recommend.All|240") or 0
    flow_s = clamp(0.6 * rec60 + 0.4 * rec240, -1, 1) * 100
    return [
        {"k": "TREND", "v": round(trend_s)},
        {"k": "MOMENTUM", "v": round(mom_s)},
        {"k": "VOLUME", "v": round(volu_s)},
        {"k": "VOLATILITY", "v": round(vola_s), "note": "favorability"},
        {"k": "STRUCTURE", "v": round(structure_s)},
        {"k": "LIQUIDITY", "v": round(liq_s), "note": "favorability"},
        {"k": "MACRO", "v": round(macro * 100)},
        {"k": "FLOW (proxy)", "v": round(flow_s)},
        {"k": "CONFIDENCE", "v": conf},
    ]


def grade_for(conf, aligned, regime, macro, score, direction, mtf_pct=0,
              daily_ok=True, extension_atr=0.0, quality=0):
    if direction == "NEUTRAL":
        return "-"
    agree = (score > 0) == (macro > 0) or abs(macro) < 0.05
    state = regime.get("state", "")
    if (conf >= 70 and quality >= 72 and aligned and state == "TRENDING"
            and agree and mtf_pct >= 68 and daily_ok and extension_atr < 2.0):
        return "A+"
    if (conf >= 62 and quality >= 62 and aligned
            and state in ("TRENDING", "MILD TREND") and agree
            and mtf_pct >= 58 and daily_ok and extension_atr < 2.3):
        return "A"
    if conf >= 52 and quality >= 52 and (aligned or state == "TRENDING") and mtf_pct >= 48:
        return "B"
    if conf >= 38:
        return "C" if state != "RANGING" else "D"
    return "D"


_MTF_W = {"1m": 0.25, "5m": 0.55, "15m": 0.95, "30m": 1.0,
          "1h": 1.55, "4h": 1.85, "1D": 1.35}


def price_extension_atr(px, ema_ref, atr):
    """How stretched price is from 1h EMA20 in ATR units (chase filter)."""
    if not px or not ema_ref or not atr or atr <= 0:
        return 0.0
    return round(abs(px - ema_ref) / atr, 2)


def daily_bias_ok(direction, rec1d):
    if direction == "NEUTRAL" or rec1d is None:
        return True
    if abs(rec1d) < 0.08:
        return True
    sgn = 1 if direction == "LONG" else -1
    return rec1d * sgn > 0


def tf_chop_penalty(rec15, rec60, rec240):
    """Penalize when intraday timeframes disagree (whipsaw risk)."""
    vals = [r for r in (rec15, rec60, rec240) if r is not None]
    if len(vals) < 2:
        return 0.0, False
    signs = [1 if v > 0.12 else (-1 if v < -0.12 else 0) for v in vals]
    nz = [s for s in signs if s != 0]
    if len(nz) >= 2 and len(set(nz)) > 1:
        spread = max(vals) - min(vals)
        return min(0.12, 0.04 + spread * 0.15), True
    return 0.0, False


def compute_signal_quality(direction, confidence, aligned, mtf_pct, regime, session,
                           macro, score, structure_s, extension_atr, daily_ok):
    """0–100 desk quality score (confluence, not just raw confidence)."""
    if direction == "NEUTRAL":
        return 0
    macro_ok = (score > 0) == (macro > 0) or abs(macro) < 0.05
    regime_pts = {"TRENDING": 88, "MILD TREND": 72, "RANGING": 38, "UNKNOWN": 50}.get(
        regime.get("state"), 50)
    liq_pts = {"high": 88, "normal": 68, "low": 28,
               "closed": 0}.get(session.get("liq"), 50)
    struct_ok = (
        (structure_s >= 20 and direction == "LONG")
        or (structure_s <= -20 and direction == "SHORT")
    )
    struct_pts = 82 if struct_ok else (55 if abs(structure_s) < 12 else 38)
    ext_pts = 85
    if extension_atr >= 2.2:
        ext_pts = 25
    elif extension_atr >= 1.6:
        ext_pts = 48
    elif extension_atr >= 1.2:
        ext_pts = 65
    daily_pts = 84 if daily_ok else 32
    vol = regime.get("vol", "NORMAL")
    vol_pts = {"LOW": 58, "NORMAL": 72, "HIGH": 55, "EXTREME": 22}.get(vol, 60)
    raw = (
        0.24 * mtf_pct
        + 0.18 * confidence
        + 0.14 * regime_pts
        + 0.12 * (88 if macro_ok else 30)
        + 0.10 * struct_pts
        + 0.08 * liq_pts
        + 0.08 * daily_pts
        + 0.06 * ext_pts
        + 0.06 * vol_pts
    )
    if aligned:
        raw += 4
    if vol == "EXTREME":
        raw -= 8
    return int(round(clamp(raw, 0, 100)))


def mtf_agreement_pct(matrix, direction):
    if direction == "NEUTRAL":
        return 0
    target = 1 if direction == "LONG" else -1
    num = den = 0.0
    for r in matrix:
        s = r["rating"]["s"]
        if s == 0:
            continue
        w = _MTF_W.get(r["tf"], 1.0)
        den += w
        if s == target:
            num += w
    return round(num / den * 100) if den else 0


def structure_strength(cc):
    """Gradated -100..100 structure vs recent 15m swings."""
    hi, lo = cc.get("hi_off"), cc.get("lo_off")
    if hi is not None and hi < 0:
        return round(min(100, 55 + min(45, abs(hi) * 12)))
    if lo is not None and lo < 0:
        return round(max(-100, -55 - min(45, abs(lo) * 12)))
    if hi is not None and lo is not None and hi > 0 and lo > 0:
        span = hi + lo
        if span > 0:
            return round((lo / span - 0.5) * 60)
    return 0


def news_sentiment(sym):
    items = news_cache.get(sym) or []
    if not items:
        return 0.0, {"bull": 0, "bear": 0, "n": 0}
    bull = sum(1 for n in items if n.get("impact") == "BULLISH")
    bear = sum(1 for n in items if n.get("impact") == "BEARISH")
    raw = (bull - bear) / max(len(items), 2)
    return round(clamp(raw * 1.2), 3), {"bull": bull, "bear": bear, "n": len(items)}


def pivot_nudge(d, px, dp):
    s1, r1 = d.get("Pivot.M.Classic.S1"), d.get("Pivot.M.Classic.R1")
    if px is None:
        return 0.0
    tol = max(px * 0.001, 10 ** (-min(dp, 5)))
    if s1 is not None and abs(px - s1) <= tol:
        return 0.035
    if r1 is not None and abs(px - r1) <= tol:
        return -0.035
    return 0.0


def apply_direction_hysteresis(sym, score, band, direction):
    """Require extra score margin to flip vs previous published direction."""
    prev = prev_state[sym].get("direction")
    pad = 0.045
    if not prev or prev == "NEUTRAL" or direction == prev:
        return direction
    if prev == "LONG" and direction == "SHORT" and score > -band - pad:
        if score >= band:
            return "LONG"
        return "NEUTRAL"
    if prev == "SHORT" and direction == "LONG" and score < band + pad:
        if score <= -band:
            return "SHORT"
        return "NEUTRAL"
    return direction


def desk_action(direction, tradeable, grade, confidence, regime, session, aligned,
                mtf_pct=0, quality=0):
    if not session.get("open", True):
        return {"mode": "CLOSED", "title": "Market closed",
                "detail": "Weekend break: quotes are stale and no tickets are "
                          "logged until the Sunday 17:00 New York open."}
    if direction == "NEUTRAL":
        return {"mode": "WAIT", "title": "Stand aside",
                "detail": "Composite score is inside the neutral band — no directional edge."}
    blockers = []
    if regime.get("state") == "RANGING":
        blockers.append("ranging chop (ADX filter)")
    if session.get("liq") == "low":
        blockers.append("low-liquidity session")
    if not aligned:
        blockers.append("15m/1h/4h not aligned")
    if grade in ("D", "C"):
        blockers.append(f"grade {grade}")
    if confidence < 52:
        blockers.append("confidence below 52%")
    if mtf_pct < 55 and direction != "NEUTRAL":
        blockers.append(f"MTF agreement {mtf_pct}%")
    if quality and quality < 58:
        blockers.append(f"signal quality {quality}/100")
    if not tradeable:
        detail = "Bias only — " + ", ".join(blockers) if blockers else "filters blocking auto-journal"
        return {"mode": "CAUTION", "title": f"{direction} observation", "detail": detail}
    if grade in ("A+", "A") and confidence >= 60 and quality >= 62:
        return {"mode": "EXECUTE", "title": "Actionable setup",
                "detail": f"Grade {grade} · quality {quality}/100 · auto-journal ON · size via risk engine."}
    return {"mode": "PREPARE", "title": "Plan staged entries",
            "detail": f"Grade {grade} · quality {quality}/100 · favor pullback/breakout · confirm 15m close."}


def entry_models(sym, direction, px, atr, cc, conf, ema20h, regime_state=None):
    if direction == "NEUTRAL":
        return []
    regime_state = regime_state or ""
    dp = SYMBOLS[sym]["dp"]
    sgn = 1 if direction == "LONG" else -1
    lo_off, hi_off = cc.get("lo_off"), cc.get("hi_off")
    struct_off = lo_off if direction == "LONG" else hi_off
    brk_off = hi_off if direction == "LONG" else lo_off

    def mk(name, entry, sl_dist, prob, note):
        sl_dist = round(max(sl_dist, 0.4 * atr), dp)
        tps = [round(entry + sgn * sl_dist * m, dp) for m in TP_R]
        reward = abs(tps[1] - entry)
        rr = round(reward / sl_dist, 1) if sl_dist else TP_R[1]
        return {"name": name, "entry": round(entry, dp),
                "sl": round(entry - sgn * sl_dist, dp), "sl_dist": sl_dist,
                "tp1": tps[0], "tp2": tps[1], "tp3": tps[2],
                "rr": rr, "prob": min(90, max(15, prob)), "note": note,
                "recommended": False}

    structure_sl = (struct_off + 0.3 * atr) if (struct_off and struct_off > 0
                    and 0.6 * atr <= struct_off + 0.3 * atr <= 2.5 * atr) else None
    base_sl = structure_sl or 1.5 * atr
    models = [mk("MARKET", px, base_sl, conf,
                 "immediate fill, full structure stop")]
    pull = ema20h if (ema20h and (ema20h - px) * sgn < 0) \
        else px - sgn * 0.5 * atr
    models.append(mk("PULLBACK", pull, base_sl - abs(px - pull) * 0.5,
                     conf + 5, "wait for retrace to value, better RR"))
    if brk_off and brk_off > 0:
        brk = px + sgn * (brk_off + 0.1 * atr)
        models.append(mk("BREAKOUT", brk, 1.2 * atr, conf - 6,
                        "stop-entry beyond the swing, momentum confirmation"))
    models.append(mk("AGGRESSIVE", px, 1.0 * atr, conf - 10,
                     "tight stop, higher RR, lower hit rate"))
    models.append(mk("CONSERVATIVE", pull, base_sl + 0.5 * atr, conf + 8,
                     "widest stop, survives noise, smallest size"))
    if models:
        if regime_state == "RANGING":
            pref = next((i for i, m in enumerate(models) if m["name"] == "CONSERVATIVE"), None)
        elif regime_state == "MILD TREND":
            pref = next((i for i, m in enumerate(models) if m["name"] == "PULLBACK"), None)
        else:
            pref = next((i for i, m in enumerate(models) if m["name"] == "MARKET"), None)
        best_i = pref if pref is not None else max(range(len(models)),
                                                   key=lambda i: models[i]["prob"])
        models[best_i]["recommended"] = True
    return models


def build_reasons(sym, direction, d, matrix, macro_contribs, regime, session,
                  structure_s, macd_hist, cc, px, atr, news_adj=0.0):
    """Deterministic evidence list + invalidation levels (rule-based)."""
    if direction == "NEUTRAL":
        return {"headline": "WHY NO TRADE", "items": [
            {"t": "Composite score inside the neutral band", "ok": True},
            {"t": "Wait for trend, macro and momentum to agree", "ok": True}],
            "invalidate": []}
    bear = direction == "SHORT"
    items = []
    mi = macro_cache.get("items", {})

    def add(cond, text):
        items.append({"t": text, "ok": bool(cond)})

    if "dxy" in mi:
        c = mi["dxy"]["chg_pct"]
        add((c > 0) == bear if MACRO_IMPACT[sym]["dxy"] < 0 else (c > 0) != bear,
            f"Dollar {'strengthening' if c > 0 else 'weakening'} ({c:+.2f}%)")
    if "us10y" in mi:
        b = mi["us10y"].get("chg_bps", 0)
        add((b > 0) == bear,
            f"Bond yields {'rising' if b > 0 else 'falling'} ({b:+.1f}bp)")
    a1h = next((r for r in matrix if r["tf"] == "1h"), None)
    a15 = next((r for r in matrix if r["tf"] == "15m"), None)
    a1d = next((r for r in matrix if r["tf"] == "1D"), None)
    if a1d:
        add(a1d["trend"]["s"] == (-1 if bear else 1),
            f"Daily trend {'bearish' if bear else 'bullish'}")
        add(a1d["rating"]["s"] == (-1 if bear else 1) or a1d["rating"]["s"] == 0,
            "Daily rating supports bias (or neutral)")
    if a15 and a1h:
        both = a15["rating"]["s"] == a1h["rating"]["s"] == (-1 if bear else 1)
        add(both, "15m and 1h aligned")
    if macd_hist is not None:
        add((macd_hist < 0) == bear,
            f"MACD(1h) {'negative' if macd_hist < 0 else 'positive'} ({macd_hist:+.1f})")
    add(regime.get("state") == "TRENDING",
        f"ADX {regime.get('adx')} - {'strong trend' if regime.get('state')=='TRENDING' else 'weak trend'}")
    add((structure_s < 0) == bear if structure_s != 0 else False,
        "Market structure " + ("broken down" if structure_s < 0
                               else "broken up" if structure_s > 0
                               else "intact"))
    add(session.get("liq") in ("high", "normal"),
        f"{session.get('name')} session - {session.get('liq')} liquidity")
    if abs(news_adj) >= 0.2:
        add(news_adj > 0, f"RSS headline skew {'bullish' if news_adj > 0 else 'bearish'}")

    dp = SYMBOLS[sym]["dp"]
    inv = []
    if cc.get("hi_off") and bear:
        inv.append(f"Break above swing high {round(px + cc['hi_off'], dp)}")
    if cc.get("lo_off") and not bear:
        inv.append(f"Break below swing low {round(px - cc['lo_off'], dp)}")
    inv.append(f"{'Reclaim' if bear else 'Loss'} of 1h EMA20")
    inv.append("Macro score flipping sign (dollar/yields reversal)")
    inv.append("Composite score re-entering the neutral band")
    return {"headline": f"WHY {'SHORT' if bear else 'LONG'}?",
            "items": items, "invalidate": inv}


def push_alert(sym, typ, msg):
    alerts[sym].appendleft({"ts": time.strftime("%H:%M:%S"),
                            "type": typ, "msg": msg})


def detect_alerts(sym, sig):
    p = prev_state[sym]
    if p.get("direction") and p["direction"] != sig["direction"]:
        push_alert(sym, "SIGNAL",
                   f"Direction flip {p['direction']} -> {sig['direction']} @ {sig['price']}")
    if sig.get("aligned") and not p.get("aligned"):
        push_alert(sym, "TREND", "Trend alignment complete (15m/1h/4h)")
    if p.get("regime") and p["regime"] != sig["regime"]["state"]:
        push_alert(sym, "REGIME",
                   f"Volatility regime {p['regime']} -> {sig['regime']['state']}")
    mnow = 1 if sig["macro_score"] > 0.1 else (-1 if sig["macro_score"] < -0.1 else 0)
    if p.get("macro_sign") is not None and mnow != p["macro_sign"] and mnow != 0:
        push_alert(sym, "MACRO",
                   f"Macro shifted {'bullish' if mnow > 0 else 'bearish'}")
    if sig.get("grade") in ("A+", "A") and p.get("grade") not in ("A+", "A") \
            and sig["direction"] != "NEUTRAL":
        push_alert(sym, "SETUP",
                   f"High probability setup: {sig['direction']} grade {sig['grade']}")
    vs = next((s for s in sig["scores"] if s["k"] == "VOLUME"), None)
    if vs and abs(vs["v"]) >= 60 and abs(p.get("volume_s", 0)) < 60:
        push_alert(sym, "VOLUME", "Volume spike vs 10-day average")
    prev_state[sym] = {"direction": sig["direction"], "aligned": sig["aligned"],
                       "regime": sig["regime"]["state"], "macro_sign": mnow,
                       "grade": sig.get("grade"),
                       "volume_s": vs["v"] if vs else 0}


def build_signal(sym, d):
    cfg = SYMBOLS[sym]
    if not isinstance(d, dict):
        return {"status": "error", "error": f"scanner returned no data for {cfg['tv']}"}
    px = d.get("close")
    if px is None:
        return {"status": "error", "error": "no price"}

    # delayed futures feeds (e.g. NYMEX:CL1!) only carry daily TA on the
    # scanner - detect and fall back to a pure daily-timeframe model
    intraday = d.get("Recommend.All|60") is not None
    rec15 = d.get("Recommend.All|15") or 0.0
    rec60 = d.get("Recommend.All|60") or 0.0
    rec240 = d.get("Recommend.All|240") or 0.0
    rec1d = d.get("Recommend.All") or 0.0
    rsi15 = d.get("RSI|15")
    e20h, e50h, e200h = d.get("EMA20|60"), d.get("EMA50|60"), d.get("EMA200|60")
    if not intraday:
        e20h = e20h or d.get("EMA20")
        e50h = e50h or d.get("EMA50")
        e200h = e200h or d.get("EMA200")

    tech = (0.35 * rec15 + 0.30 * rec60 + 0.20 * rec240 + 0.15 * rec1d) \
        if intraday else rec1d
    tp = 0
    if e20h and e50h:
        tp += 1 if e20h > e50h else -1
    if e50h and e200h:
        tp += 1 if e50h > e200h else -1
    if e20h:
        tp += 1 if px > e20h else -1
    tech += 0.05 * tp

    warn = []
    if not intraday:
        warn.append("Feed carries daily TA only - running daily-timeframe model")
    if rsi15 is not None:
        if rsi15 > 75 and tech > 0:
            tech *= 0.5
            warn.append("15m RSI overbought - longs are chasing")
        if rsi15 < 25 and tech < 0:
            tech *= 0.5
            warn.append("15m RSI oversold - shorts are chasing")

    macd_hist = None
    if d.get("MACD.macd|60") is not None and d.get("MACD.signal|60") is not None:
        macd_hist = round(d["MACD.macd|60"] - d["MACD.signal|60"], 2)
        tech += 0.06 if macd_hist > 0 else -0.06

    macro, macro_contribs = macro_score_for(cfg["macro_w"])
    macro_age = time.time() - macro_cache.get("epoch", 0)
    macro_scale = 1.0 if macro_age < 150 else 0.55
    if macro_age >= 150:
        warn.append("Macro feed stale — macro weight reduced")
    blend = CLASS_BLEND.get(cfg["cls"], {"tech": 0.68, "macro": 0.27})
    score = blend["tech"] * tech + blend["macro"] * macro * macro_scale
    stack = 0
    if e20h and e50h and e200h:
        if px > e20h > e50h > e200h:
            stack = 1
        elif px < e20h < e50h < e200h:
            stack = -1
    if stack != 0:
        score += 0.045 * stack
        if stack > 0 and tech < 0:
            warn.append("Price above EMA stack but TA negative — mixed")
        if stack < 0 and tech > 0:
            warn.append("Price below EMA stack but TA positive — mixed")
    if tech * macro < -0.03:
        warn.append("Macro and technicals disagree - reduced conviction")

    chop_mult, is_chop = tf_chop_penalty(rec15, rec60, rec240)
    if is_chop:
        score *= (1.0 - chop_mult)
        warn.append("15m/1h/4h mixed — chop filter applied")

    cc = candle_cache[sym]
    structure_s = structure_strength(cc)
    score += 0.12 * (structure_s / 100.0)

    news_adj, news_meta = news_sentiment(sym)
    if abs(news_adj) >= 0.15:
        score += 0.05 * news_adj
        if news_adj > 0.15:
            warn.append(f"News flow skews bullish ({news_meta['bull']} headlines)")
        elif news_adj < -0.15:
            warn.append(f"News flow skews bearish ({news_meta['bear']} headlines)")

    dp_pre = cfg["dp"]
    score += pivot_nudge(d, px, dp_pre)

    vol, avg_vol = d.get("volume"), d.get("average_volume_10d_calc")
    vol_confirm = False
    if vol and avg_vol and avg_vol > 0:
        vr = vol / avg_vol
        if vr >= 1.2 and abs(score) >= 0.08:
            push = 0.025 if score > 0 else -0.025
            score += push
            vol_confirm = True
        elif vr >= 1.8:
            warn.append("Volume spike — check for climax / news shock")

    adx = d.get("ADX|60") if intraday else d.get("ADX")
    atr_h = d.get("ATR|60") or d.get("ATR|15") or (d.get("ATR", 0) / 4) \
        or px * 0.0015
    atr_d = d.get("ATR") or atr_h * 4.9
    vol_ratio = (atr_h * 4.9) / atr_d if atr_d else 1.0
    vol_regime = ("LOW" if vol_ratio < 0.7 else "NORMAL" if vol_ratio < 1.3
                  else "HIGH" if vol_ratio < 2.0 else "EXTREME")
    if adx is None:
        regime = {"adx": None, "state": "UNKNOWN", "mult": 1.0, "vol": vol_regime}
    elif adx >= 25:
        regime = {"adx": round(adx, 1), "state": "TRENDING", "mult": 1.0,
                  "vol": vol_regime}
    elif adx >= 18:
        regime = {"adx": round(adx, 1), "state": "MILD TREND", "mult": 0.85,
                  "vol": vol_regime}
    else:
        regime = {"adx": round(adx, 1), "state": "RANGING", "mult": 0.6,
                  "vol": vol_regime}
        warn.append(f"1h ADX {adx:.0f} - ranging, chop filter active")
    score *= regime["mult"]

    session = market_session(cfg)
    if not session["open"]:
        warn.append("Market closed - weekend quotes are stale")
    elif session["liq"] == "low":
        score *= 0.85
        warn.append("Low-liquidity session - signals less reliable")

    signs = [1 if r > 0.1 else (-1 if r < -0.1 else 0)
             for r in (rec15, rec60, rec240)]
    aligned = abs(sum(signs)) == 3 and 0 not in signs
    state = regime.get("state", "")
    if state == "TRENDING":
        band = 0.15
    elif state == "RANGING":
        band = 0.24
    else:
        band = 0.18
    if score >= band:
        direction = "LONG"
    elif score <= -band:
        direction = "SHORT"
    else:
        direction = "NEUTRAL"
    direction = apply_direction_hysteresis(sym, score, band, direction)
    confidence = min(95, round(abs(score) * 130 + (12 if aligned else 0)
                               + (6 if structure_s > 0 and direction == "LONG"
                                  or structure_s < 0 and direction == "SHORT"
                                  else 0)))
    if direction == "LONG" and rec240 > 0.12:
        confidence = min(95, confidence + 4)
    elif direction == "SHORT" and rec240 < -0.12:
        confidence = min(95, confidence + 4)
    elif direction != "NEUTRAL" and abs(rec240) > 0.12:
        sgn_d = 1 if direction == "LONG" else -1
        if rec240 * sgn_d < 0:
            confidence = max(20, confidence - 7)
            warn.append("4h flow disagrees with bias — reduced confidence")

    daily_ok = daily_bias_ok(direction, rec1d)
    if direction != "NEUTRAL" and not daily_ok:
        confidence = max(20, confidence - 9)
        score *= 0.92
        warn.append("Daily timeframe opposes intraday bias — stand down or reduce size")

    extension_atr = price_extension_atr(px, e20h, atr_h)
    if direction == "LONG" and extension_atr >= 1.6:
        confidence = max(20, confidence - int(min(14, (extension_atr - 1.2) * 8)))
        warn.append(f"Price extended {extension_atr}× ATR above 1h EMA20 — late long")
    elif direction == "SHORT" and extension_atr >= 1.6:
        confidence = max(20, confidence - int(min(14, (extension_atr - 1.2) * 8)))
        warn.append(f"Price extended {extension_atr}× ATR below 1h EMA20 — late short")

    matrix = build_matrix(d)
    stoch_k = d.get("Stoch.K|15")
    if stoch_k is not None and direction == "LONG" and stoch_k > 85:
        confidence = max(20, confidence - 8)
        warn.append("15m Stoch overbought — late long risk")
    elif stoch_k is not None and direction == "SHORT" and stoch_k < 15:
        confidence = max(20, confidence - 8)
        warn.append("15m Stoch oversold — late short risk")
    if tech * macro < -0.03 and direction != "NEUTRAL":
        confidence = max(20, round(confidence * 0.88))

    mtf_pct = mtf_agreement_pct(matrix, direction)
    if direction != "NEUTRAL":
        if mtf_pct >= 75:
            confidence = min(95, confidence + 5)
        elif mtf_pct < 45:
            confidence = max(20, confidence - 6)
            warn.append(f"MTF agreement weak ({mtf_pct}%)")

    scores = build_scores(sym, d, matrix, macro, session, regime,
                          structure_s, confidence)
    macro_ok = (score > 0) == (macro > 0) or abs(macro) < 0.05
    signal_quality = compute_signal_quality(
        direction, confidence, aligned, mtf_pct, regime, session,
        macro, score, structure_s, extension_atr, daily_ok)
    grade = grade_for(
        confidence, aligned, regime, macro, score, direction,
        mtf_pct, daily_ok, extension_atr, signal_quality)
    models = entry_models(sym, direction, px, atr_h, cc, confidence, e20h,
                          regime.get("state"))

    rec = next((m for m in models if m.get("recommended")), None)
    m0 = rec or (models[0] if models else None)
    sl_dist = m0["sl_dist"] if m0 else round(1.5 * atr_h, 2)
    sl_basis = f"{m0['name']} stop (structure/ATR)" if m0 else "structure/ATR hybrid"
    levels = None
    if m0:
        pb = next((m for m in models if m["name"] == "PULLBACK"), m0)
        levels = {"entry": m0["entry"], "pullback": pb["entry"],
                  "sl": m0["sl"], "tp1": m0["tp1"], "tp2": m0["tp2"],
                  "tp3": m0["tp3"], "model": m0["name"]}

    reasons = build_reasons(sym, direction, d, matrix, macro_contribs, regime,
                            session, structure_s, macd_hist, cc, px, atr_h,
                            news_adj)

    hold_est = "2-6h" if regime["state"] == "TRENDING" else "1-3h"
    dp = cfg["dp"]
    exp_dd = round(0.6 * sl_dist, dp)
    per_point = (round(100000 / px, 2) if cfg.get("per_point_dynamic")
                 else cfg["per_point"])

    mi = macro_cache.get("items", {})
    macro_rows = []
    for key, _, name, unit in MACRO_SYMS:
        it = mi.get(key)
        if not it:
            continue
        chg = it.get("chg_bps") if unit == "bps" else it["chg_pct"]
        imp = MACRO_IMPACT[sym].get(key, 0)
        eff = 0
        if imp != 0 and chg:
            eff = imp if chg > 0 else -imp
        verb = ("rising" if (chg or 0) > 0 else
                "falling" if (chg or 0) < 0 else "flat")
        eff_txt = ("supportive" if eff > 0 else
                   "a headwind" if eff < 0 else "neutral")
        why_asset = MACRO_ASSET_WHY.get(sym, {}).get(key, "")
        aword = cfg.get("word", sym)
        note = (f"Currently {verb} → {eff_txt} for {aword}. "
                f"{why_asset[0].upper() + why_asset[1:]}." if why_asset else
                f"Currently {verb} → {eff_txt}.")
        macro_rows.append({"k": key, "name": name, "unit": unit,
                           "last": it["last"], "chg": chg, "impact": eff,
                           "why": MACRO_EXPLAIN.get(key, ""),
                           "note": note,
                           "strength": min(3, int(abs(chg or 0) /
                                           (3 if unit == "bps" else 0.7)) + 1)})

    tradeable = (
        direction != "NEUTRAL"
        and regime["state"] in ("TRENDING", "MILD TREND")
        and confidence >= 54
        and signal_quality >= 58
        and grade in ("A+", "A", "B")
        and session.get("liq") in ("high", "normal")
        and (aligned or regime["state"] == "TRENDING")
        and mtf_pct >= 58
        and daily_ok
        and extension_atr < 2.35
        and regime.get("vol") != "EXTREME"
        and macro_ok
        and not is_chop
    )

    session_fav = session.get("liq") in ("high", "normal")
    c10, c10b, setup_pf = 0, {}, None
    if confluence_score_10:
        _pf_sig = {
            "direction": direction, "aligned": aligned, "regime": regime,
            "session": session, "tradeable": tradeable, "mtf_agreement": mtf_pct,
            "engine": {"daily_ok": daily_ok, "macro_ok": macro_ok,
                       "structure_s": structure_s},
            "levels": levels, "models": models, "macro_score": macro,
            "grade": grade, "reasons": reasons, "sym_name": cfg["name"],
            "pivots": {"r1": d.get("Pivot.M.Classic.R1"),
                       "s1": d.get("Pivot.M.Classic.S1"),
                       "p": d.get("Pivot.M.Classic.Middle")},
            "day_high": d.get("high"), "day_low": d.get("low"),
        }
        c10, c10b = confluence_score_10(
            _pf_sig, calendar_ok=False, session_favourable=session_fav)
        try:
            from precifarm_analyst import _infer_setup_type
            setup_pf = _infer_setup_type(_pf_sig)
        except ImportError:
            pass

    engine = {
        "v": ENGINE_V,
        "band": round(band, 3),
        "blend": blend,
        "macro_scale": macro_scale,
        "news_adj": news_adj,
        "vol_confirm": vol_confirm,
        "structure_s": structure_s,
        "ema_stack": stack,
        "hysteresis": prev_state[sym].get("direction"),
        "signal_quality": signal_quality,
        "extension_atr": extension_atr,
        "daily_ok": daily_ok,
        "macro_ok": macro_ok,
        "chop": is_chop,
        "confluence_10": c10,
        "confluence_breakdown": c10b,
        "setup_type": setup_pf,
        "publish_threshold": 7,
    }

    return {
        "status": "ok", "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "epoch": int(time.time()),
        "symbol": cfg["tv"], "tv_chart": cfg["tv_chart"], "sym": sym,
        "sym_name": cfg["name"], "word": cfg.get("word", sym),
        "rt": cfg.get("rt", True), "grp": cfg.get("grp", ""),
        "per_point": per_point, "dp": dp,
        "size_note": cfg["size_note"], "spread_est": cfg["spread_est"],
        "price": round(px, dp), "change_pct": round(d.get("change") or 0, 2),
        "day_high": d.get("high"), "day_low": d.get("low"),
        "direction": direction, "confidence": confidence,
        "score": round(score, 3), "tech_score": round(tech, 3),
        "macro_score": macro, "aligned": aligned, "warnings": warn,
        "regime": regime, "session": session, "grade": grade,
        "matrix": matrix, "scores": scores, "models": models,
        "reasons": reasons, "levels": levels, "sl_dist": sl_dist,
        "sl_basis": sl_basis, "atr_1h": round(atr_h, dp),
        "atr_d": round(atr_d, dp), "macd_hist": macd_hist, "stoch_k": stoch_k,
        "hold_est": hold_est, "exp_dd": exp_dd,
        "mtf_agreement": mtf_pct,
        "signal_quality": signal_quality,
        "tradeable": tradeable,
        "desk_action": desk_action(
            direction, tradeable, grade, confidence, regime, session, aligned,
            mtf_pct, signal_quality),
        "engine": engine,
        "news_sentiment": news_meta,
        "tv_user": tv_auth.get("username"),
        "ema": {"h1_20": e20h, "h1_50": e50h, "h1_200": e200h},
        "pivots": {"r2": d.get("Pivot.M.Classic.R2"),
                   "r1": d.get("Pivot.M.Classic.R1"),
                   "p": d.get("Pivot.M.Classic.Middle"),
                   "s1": d.get("Pivot.M.Classic.S1"),
                   "s2": d.get("Pivot.M.Classic.S2")},
        "macro": {"source": macro_cache.get("source"), "rows": macro_rows,
                  "contribs": macro_contribs, "score": macro,
                  "ts": macro_cache.get("ts")},
        "news": news_cache.get(sym, []),
        "alerts": list(alerts[sym]),
    }


# ---------------------------------------------------------------- tracker

class Tracker:
    """Paper-execution journal for one instrument.

    Execution is simulated conservatively so the stats can be trusted:
    limit/stop entries wait for price to trade through them, 50% is banked
    at TP1 with the runner stop moved to entry, losses gapping past a stop
    are booked at the actual mark, and the estimated spread is charged on
    every fill. All R figures are net of that cost.
    """

    def __init__(self, path, spread=0.0):
        self.path = path
        self.spread = spread or 0.0
        self.resolved = []
        self.active = None
        self.cancelled = 0
        self.last_activity = 0
        self.next_id = 1
        self.load()

    def load(self):
        try:
            with open(self.path, "r") as f:
                d = json.load(f)
            self.resolved = [self._restate(p) for p in d.get("resolved", [])]
            self.active = d.get("active")
            self.cancelled = d.get("cancelled", 0)
            self.next_id = d.get("next_id", len(self.resolved) + 1)
            self.last_activity = d.get("last_activity", 0)
        except Exception:
            pass

    def save(self):
        try:
            with open(self.path, "w") as f:
                json.dump({"resolved": self.resolved[-500:],
                           "active": self.active, "cancelled": self.cancelled,
                           "next_id": self.next_id,
                           "last_activity": self.last_activity}, f)
        except Exception:
            pass

    def _cost_r(self, sl_dist):
        return round(self.spread / sl_dist, 3) if sl_dist else 0.0

    @staticmethod
    def _target_r(p, key, default):
        """A ticket's own target in R (v4.3 tickets used 1R / 2R)."""
        try:
            return abs(p[key] - p["entry"]) / p["sl_dist"]
        except (KeyError, TypeError, ZeroDivisionError):
            return default

    def _restate(self, p):
        """Bring v4.3 records onto the v4.4 basis. v4.3 booked a TP1 touch
        that returned to entry as +1R at full size, ignored the TP1 bank on
        runner exits and charged no spread."""
        if p.get("acct") == 2:
            return p
        t1, t2 = self._target_r(p, "tp1", 1.0), self._target_r(p, "tp2", 2.0)
        gross = {"SL": -1.0, "TP1-BE": SCALE_OUT * t1,
                 "TP2": SCALE_OUT * t1 + (1 - SCALE_OUT) * t2}.get(p.get("outcome"))
        if gross is None:                    # FLIP / EXPIRY at the mark
            m = p.get("r", 0.0)
            gross = SCALE_OUT * t1 + (1 - SCALE_OUT) * m if p.get("tp1_ts") else m
        cost = self._cost_r(p.get("sl_dist"))
        p.update({"gross_r": round(gross, 2), "cost_r": cost,
                  "r": round(gross - cost, 2), "acct": 2})
        return p

    def _close(self, outcome, gross, px, now):
        p = self.active
        cost = self._cost_r(p["sl_dist"])
        start = p.get("filled", p["opened"])
        p.update({"outcome": outcome, "gross_r": round(gross, 2),
                  "cost_r": cost, "r": round(gross - cost, 2),
                  "exit": px, "closed": int(now), "acct": 2,
                  "dur_min": round((now - start) / 60)})
        self.resolved.append(p)
        self.active = None
        self.last_activity = now
        self.save()
        return p

    def _cancel(self, sym, why, now):
        p = self.active
        self.active = None
        self.cancelled += 1
        self.last_activity = now
        self.save()
        push_alert(sym, "TICKET", f"#{p['id']} {p['dir']} {p['order'].lower()} "
                                  f"@ {p['entry']} cancelled ({why})")

    def update(self, sym, sig, now=None):
        if sig.get("status") != "ok":
            return
        px, now = sig["price"], (time.time() if now is None else now)
        d = sig["direction"]
        p = self.active
        if p and p["state"] == "pending":
            sgn = 1 if p["dir"] == "LONG" else -1
            touched = (sgn * (px - p["entry"]) <= 0 if p["order"] == "LIMIT"
                       else sgn * (px - p["entry"]) >= 0)
            if touched:
                p.update({"state": "open", "filled": int(now)})
                push_alert(sym, "TICKET", f"#{p['id']} {p['dir']} filled @ {p['entry']}")
                self.save()
            elif d != p["dir"]:
                return self._cancel(sym, "signal gone", now)
            elif now - p["opened"] > PENDING_TTL_S:
                return self._cancel(sym, "not filled in time", now)
            else:
                return
        if self.active:
            p = self.active
            sgn = 1 if p["dir"] == "LONG" else -1
            mtm = sgn * (px - p["entry"]) / p["sl_dist"]
            bank = SCALE_OUT * self._target_r(p, "tp1", 1.0)
            p["mtm_r"] = round(mtm, 2)
            p["mfe_r"] = round(max(p.get("mfe_r", 0.0), mtm), 2)
            p["mae_r"] = round(min(p.get("mae_r", 0.0), mtm), 2)
            closed = None
            if p["state"] == "open":
                if sgn * (px - p["sl"]) <= 0:
                    closed = self._close("SL", min(-1.0, mtm), px, now)
                elif sgn * (px - p["tp1"]) >= 0:
                    p["state"] = "runner"
                    p["tp1_ts"] = int(now)
                    self.save()
            if self.active and p["state"] == "runner":
                if sgn * (px - p["tp2"]) >= 0:
                    closed = self._close(
                        "TP2", bank + (1 - SCALE_OUT) * self._target_r(p, "tp2", 2.0),
                        px, now)
                elif sgn * (px - p["entry"]) <= 0:
                    closed = self._close("TP1-BE",
                                         bank + (1 - SCALE_OUT) * min(0.0, mtm),
                                         px, now)
            if self.active:
                runner = p["state"] == "runner"
                gross = bank + (1 - SCALE_OUT) * mtm if runner else mtm
                if d != "NEUTRAL" and d != p["dir"]:
                    closed = self._close("FLIP", gross, px, now)
                elif now - p.get("filled", p["opened"]) > EXPIRY_S:
                    closed = self._close("EXPIRY", gross, px, now)
            if closed:
                push_alert(sym, "TICKET",
                           f"#{closed['id']} {closed['dir']} closed "
                           f"{closed['outcome']} {closed['r']:+.2f}R net")
            return
        if d in ("LONG", "SHORT") and sig.get("levels") \
                and sig.get("tradeable", True) \
                and sig.get("grade") in ("A+", "A", "B") \
                and now - self.last_activity >= COOLDOWN_S:
            lv = sig["levels"]
            sgn = 1 if d == "LONG" else -1
            gap = sgn * (lv["entry"] - px)
            order = ("MARKET" if lv.get("model") == "MARKET" or abs(gap) < 1e-9
                     else "LIMIT" if gap < 0 else "STOP")
            self.active = {"id": self.next_id, "opened": int(now),
                           "dir": d, "order": order, "model": lv.get("model"),
                           "entry": lv["entry"], "sl": lv["sl"],
                           "tp1": lv["tp1"], "tp2": lv["tp2"],
                           "sl_dist": sig["sl_dist"],
                           "conf": sig["confidence"],
                           "grade": sig.get("grade", "-"),
                           "state": "open" if order == "MARKET" else "pending",
                           "mtm_r": 0.0, "mfe_r": 0.0, "mae_r": 0.0}
            if order == "MARKET":
                self.active["filled"] = int(now)
            self.next_id += 1
            self.last_activity = now
            self.save()
            verb = "opened" if order == "MARKET" else f"{order.lower()} working"
            push_alert(sym, "TICKET",
                       f"#{self.active['id']} {d} {verb} @ {lv['entry']}")

    def perf(self):
        rs = [p["r"] for p in self.resolved]
        wins = [r for r in rs if r > 0.05]
        losses = [r for r in rs if r < -0.05]
        cum, curve, peak, max_dd = 0.0, [], 0.0, 0.0
        for p in self.resolved:
            cum += p["r"]
            peak = max(peak, cum)
            max_dd = max(max_dd, peak - cum)
            curve.append({"id": p["id"], "r": p["r"], "cum": round(cum, 2),
                          "dir": p["dir"], "outcome": p["outcome"]})
        pf = round(sum(wins) / abs(sum(losses)), 2) if losses and wins else None
        sharpe = sortino = None
        if len(rs) >= 3:
            mu = statistics.mean(rs)
            sd = statistics.pstdev(rs)
            sharpe = round(mu / sd, 2) if sd else None
            dn = [r for r in rs if r < 0]
            dsd = statistics.pstdev(dn) if len(dn) >= 2 else None
            sortino = round(mu / dsd, 2) if dsd else None
        streak_w = streak_l = cw = cl = 0
        for r in rs:
            if r > 0.05:
                cw += 1
                cl = 0
            elif r < -0.05:
                cl += 1
                cw = 0
            else:
                cw = cl = 0
            streak_w = max(streak_w, cw)
            streak_l = max(streak_l, cl)
        daily = {}
        for p in self.resolved:
            day = desk_day(p.get("closed", p["opened"]))
            daily[day] = round(daily.get(day, 0) + p["r"], 2)
        outcomes = {}
        for p in self.resolved:
            outcomes[p["outcome"]] = outcomes.get(p["outcome"], 0) + 1
        by_dir = {}
        for side in ("LONG", "SHORT"):
            sub = [p["r"] for p in self.resolved if p["dir"] == side]
            if sub:
                by_dir[side] = {"n": len(sub),
                                "wins": sum(1 for r in sub if r > 0.05),
                                "avg_r": round(sum(sub) / len(sub), 2)}
        wr = round(100 * len(wins) / len(rs)) if rs else None
        avg_w = round(statistics.mean(wins), 2) if wins else None
        avg_l = round(abs(statistics.mean(losses)), 2) if losses else None
        kelly = None
        if wr is not None and avg_w and avg_l:
            b = avg_w / avg_l
            kelly = round(max(0.0, (wr / 100) - (1 - wr / 100) / b) * 100, 1)
        filled = len(rs) + (1 if self.active and self.active["state"] != "pending" else 0)
        placed = filled + self.cancelled
        mfe = [p["mfe_r"] for p in self.resolved if "mfe_r" in p]
        mae = [p["mae_r"] for p in self.resolved if "mae_r" in p]
        return {"n": len(rs), "wins": len(wins), "losses": len(losses),
                "win_rate": wr, "total_r": round(sum(rs), 2),
                "avg_r": round(statistics.mean(rs), 2) if rs else None,
                "profit_factor": pf, "sharpe": sharpe, "sortino": sortino,
                "expectancy": round(statistics.mean(rs), 2) if rs else None,
                "max_dd": round(max_dd, 2) if rs else None,
                "avg_hold": round(statistics.mean(
                    [p["dur_min"] for p in self.resolved]), 0) if rs else None,
                "streak_w": streak_w, "streak_l": streak_l,
                "kelly": kelly, "avg_win": avg_w, "avg_loss": avg_l,
                "cost_r": round(sum(p.get("cost_r", 0) for p in self.resolved), 2),
                "cancelled": self.cancelled,
                "fill_rate": round(100 * filled / placed) if placed else None,
                "avg_mfe": round(statistics.mean(mfe), 2) if mfe else None,
                "avg_mae": round(statistics.mean(mae), 2) if mae else None,
                "basis": f"net of est. spread, {int(SCALE_OUT * 100)}% banked at TP1",
                "daily": daily, "today_r": daily.get(desk_day(), 0.0),
                "curve": curve, "outcomes": outcomes, "by_dir": by_dir,
                "active": self.active,
                "recent": list(reversed(self.resolved[-20:]))}


trackers = {s: Tracker(SYMBOLS[s]["pred_file"], SYMBOLS[s]["spread_est"])
            for s in SYMBOLS}
governor_state = {}


def risk_cluster(sym, direction):
    """The risk a ticket really adds. FX majors are grouped by what they do to the
    US dollar (short EURUSD and long USDJPY are both long USD); everything else
    by asset group."""
    cfg = SYMBOLS.get(sym, {})
    cls = cfg.get("cls")
    if cls in ("anti_usd", "pro_usd") and direction in ("LONG", "SHORT"):
        long_usd = (direction == "LONG") == (cls == "pro_usd")
        return "USD long" if long_usd else "USD short"
    return cfg.get("grp") or sym


def desk_governor(now=None):
    """Desk-wide risk state across every instrument for today (desk tz)."""
    today = desk_day(now)
    closed = sorted((p for t in trackers.values() for p in t.resolved
                     if desk_day(p.get("closed", p["opened"])) == today),
                    key=lambda p: p.get("closed", p["opened"]))
    day_r = round(sum(p["r"] for p in closed), 2)
    streak = 0
    for p in reversed(closed):
        if p["r"] >= -0.05:
            break
        streak += 1
    open_n = sum(1 for t in trackers.values() if t.active)
    clusters = {}
    for s, t in trackers.items():
        if t.active:
            c = risk_cluster(s, t.active.get("dir"))
            clusters.setdefault(c, []).append(f"{s} {t.active.get('dir')}")
    halted = day_r <= -DAILY_STOP_R
    tight = streak >= LOSS_STREAK_TIGHTEN
    return {"day": today, "day_r": day_r, "trades_today": len(closed),
            "daily_stop_r": DAILY_STOP_R,
            "risk_left_r": round(max(0.0, DAILY_STOP_R + min(0.0, day_r)), 2),
            "loss_streak": streak, "tighten_after": LOSS_STREAK_TIGHTEN,
            "open": open_n, "max_open": MAX_OPEN,
            "halted": halted, "tightened": tight, "full": open_n >= MAX_OPEN,
            "clusters": clusters, "max_per_cluster": MAX_PER_CLUSTER,
            "grades": ["A+", "A"] if tight else ["A+", "A", "B"]}


def apply_governor(sym, sig, gov):
    """Desk risk rules override a single instrument's tradeable flag."""
    sig["governor"] = gov
    if sig.get("status") != "ok" or not sig["session"].get("open", True):
        return
    if gov["halted"]:
        sig["tradeable"] = False
        sig["desk_action"] = {
            "mode": "HALT", "title": "Desk halted for the day",
            "detail": f"Daily stop hit: {gov['day_r']:+.2f}R against a "
                      f"-{gov['daily_stop_r']:g}R limit. No new tickets until the "
                      "desk day resets. Review the journal; do not chase losses."}
        return
    if sig["direction"] == "NEUTRAL" or not sig.get("tradeable"):
        return
    if sig.get("grade") not in gov["grades"]:
        sig["tradeable"] = False
        sig["desk_action"] = {
            "mode": "CAUTION", "title": f"{sig['direction']} observation",
            "detail": f"{gov['loss_streak']} straight losses today: desk is A-grade "
                      f"only until a winner. This is grade {sig.get('grade')}."}
    elif gov["full"] and not trackers[sym].active:
        sig["tradeable"] = False
        sig["desk_action"] = {
            "mode": "CAUTION", "title": f"{sig['direction']} observation",
            "detail": f"{gov['open']}/{gov['max_open']} tickets already open "
                      "across the desk: concurrent risk cap reached."}
    elif not trackers[sym].active:
        c = risk_cluster(sym, sig["direction"])
        held = (gov.get("clusters") or {}).get(c, [])
        if len(held) >= gov.get("max_per_cluster", MAX_PER_CLUSTER):
            sig["tradeable"] = False
            sig["desk_action"] = {
                "mode": "CAUTION", "title": f"{sig['direction']} observation",
                "detail": f"Correlated exposure: {', '.join(held)} already open in "
                          f"{c}. A second ticket here doubles the same bet."}


# ---------------------------------------------------------------- Precifarm desk brief

try:
    from precifarm_analyst import build_desk_brief, confluence_score_10, EAT as _EAT
except ImportError:
    build_desk_brief = confluence_score_10 = None
    _EAT = None


def precifarm_brief_for(sym, qs_extra=None):
    qs_extra = qs_extra or {}
    with state_lock:
        sig = dict(latest.get(sym) or {})
    if sig.get("status") != "ok":
        return "1. DESK STATUS: WATCHLIST ONLY — feed not ready.\n"
    if not build_desk_brief:
        return "Precifarm analyst module not loaded.\n"
    cal = qs_extra.get("calendar")
    if cal and isinstance(cal, str):
        try:
            cal = json.loads(cal)
        except Exception:
            cal = None
    return build_desk_brief(
        sig, SYMBOLS[sym],
        secondary=qs_extra.get("secondary"),
        calendar=cal,
        open_positions=qs_extra.get("open_positions"),
        account_balance=qs_extra.get("account_balance"),
        risk_settings=qs_extra.get("risk_settings"),
    )


# ---------------------------------------------------------------- copilot

def copilot_answer(sym, q):
    """Deterministic desk assistant: answers built ONLY from live state."""
    with state_lock:
        sig = dict(latest.get(sym) or {})
    if sig.get("status") != "ok":
        return "Feed not ready yet - ask again in a few seconds."
    ql = q.lower()
    d = sig["direction"]
    conf = sig["confidence"]

    def evidence():
        rs = sig["reasons"]
        ok = [i["t"] for i in rs["items"] if i["ok"]]
        return "; ".join(ok[:6]) or "no strong evidence"

    if "why" in ql:
        if d == "NEUTRAL":
            return ("No position bias. Composite score {} is inside the "
                    "neutral band. Waiting for trend, macro and momentum "
                    "to agree.").format(sig["score"])
        return (f"{d} with {conf}% confidence. Evidence: {evidence()}. "
                f"Invalidation: {sig['reasons']['invalidate'][0] if sig['reasons']['invalidate'] else 'n/a'}.")
    if "wait" in ql or "should i" in ql:
        act = sig.get("desk_action") or {}
        if act.get("mode") == "WAIT":
            return act.get("detail", "Wait — no edge in the neutral band.")
        if not sig["tradeable"]:
            return (f"Yes — wait. {act.get('detail', 'Filters blocking a live ticket.')} "
                    f"MTF agreement {sig.get('mtf_agreement', 0)}%.")
        g = sig["grade"]
        return (f"Desk says {act.get('mode', 'PREPARE')}: grade {g}, {conf}% confidence, "
                f"{sig['regime']['state']}. "
                + ("Actionable with risk-engine sizing."
                   if g in ("A+", "A", "B") else "Low grade — waiting costs nothing."))
    if ("trend" in ql and "strong" in ql) or "how strong" in ql:
        r = sig["regime"]
        al = "aligned" if sig["aligned"] else "mixed"
        return (f"ADX(1h) {r['adx']} = {r['state']}. Timeframes {al}. "
                f"Trend score {next((s['v'] for s in sig['scores'] if s['k']=='TREND'), '?')}/100.")
    if "fake" in ql or "breakout" in ql:
        vs = next((s["v"] for s in sig["scores"] if s["k"] == "VOLUME"), 0)
        st = next((s["v"] for s in sig["scores"] if s["k"] == "STRUCTURE"), 0)
        verdict = ("Volume supports the move" if abs(vs) >= 30
                   else "Volume is NOT confirming - breakout suspect")
        return (f"Structure score {st}, volume score {vs}. {verdict}. "
                "Prefer the retest entry over chasing.")
    if "institution" in ql or "positioned" in ql:
        fl = next((s["v"] for s in sig["scores"] if s["k"] == "FLOW (proxy)"), 0)
        return (f"Flow proxy (1h/4h systematic rating) is {fl}/100 - "
                f"{'short' if fl < 0 else 'long'}-side pressure. Stops likely "
                "cluster beyond the recent 15m swing points - expect sweeps "
                "there before reversals.")
    if "safe" in ql or "entry" in ql:
        ms = sig.get("models") or []
        rec = next((m for m in ms if m.get("recommended")), None)
        c = rec or next((m for m in ms if m["name"] == "CONSERVATIVE"), None)
        if not c:
            return "No trade - signal is neutral."
        return (f"Desk pick: {c['name']} {d} — entry {c['entry']}, stop {c['sl']}, "
                f"TP2 {c['tp2']} (RR 1:{c.get('rr', TP_R[1])}, {c['prob']}% est). {c.get('note', '')}")
    if "risk" in ql or "size" in ql:
        return (f"Use the risk engine: {conf}% confidence, stop distance {sig.get('sl_dist')}, "
                f"grade {sig['grade']}. Journal {'ON' if sig.get('tradeable') else 'PAUSED'} — "
                f"{(sig.get('desk_action') or {}).get('detail', '')}")
    # default: summary
    act = (sig.get("desk_action") or {}).get("mode", "")
    return (f"{sig['sym_name']}: {sig['price']} ({sig['change_pct']:+.2f}%). "
            f"Bias {d} {conf}%, grade {sig['grade']}, desk {act}. "
            f"MTF {sig.get('mtf_agreement', 0)}% aligned. "
            f"Regime {sig['regime']['state']}, {sig['session']['name']}. "
            f"Macro {sig['macro_score']:+.2f}. Evidence: {evidence()}.")


# ---------------------------------------------------------------- loop

def poller():
    n = 0
    while True:
        if n % MACRO_EVERY == 0:
            try:
                refresh_macro()
            except Exception:
                pass
        for sym in SYMBOLS:
            try:
                if n % MACRO_EVERY == 0:
                    try:
                        refresh_candles(sym)
                    except Exception:
                        pass
                if n % NEWS_EVERY == 0:
                    try:
                        fetch_news(sym)
                    except Exception:
                        pass
                sig = build_signal(sym, fetch_tv(SYMBOLS[sym]["tv"]))
                gov = desk_governor()
                apply_governor(sym, sig, gov)
                if sig.get("price"):
                    price_history[sym].append([int(time.time()), sig["price"]])
                    trackers[sym].update(sym, sig)
                    detect_alerts(sym, sig)
                    sig["alerts"] = list(alerts[sym])
                sig["history"] = list(price_history[sym])
                sig["perf"] = trackers[sym].perf()
                sig["governor"] = desk_governor()
                with state_lock:
                    latest[sym] = sig
                    governor_state.update(sig["governor"])
                rmod = _router_module()
                if rmod is not None:
                    rmod.on_signal(sym, sig)
            except Exception as e:
                with state_lock:
                    latest[sym] = {"status": "error", "error": str(e),
                                   "ts": time.strftime("%H:%M:%S"),
                                   "history": list(price_history[sym])}
        try:   # automatic journal: desk context every 5 min, pending fills every 60 s
            with state_lock:
                snap = {k: v for k, v in latest.items()}
            jn = journal_service()
            jn.record_desk(snap)
            if n % 4 == 0:
                jn.auto_pass()
                if n % 40 == 0:
                    sync_all_brokers()
                for u in list(accounts_service().data["users"].values()):   # every member's journal too
                    if not _is_owner(u):
                        enter_user(u)
                        journal_service(u).auto_pass()
                enter_user(None)
        except Exception as e:
            print(f"journal: {e}", file=sys.stderr)
        if n % 20 == 5:
            try:
                import northchart_billing as nbl
                if nbl.mode() != "off":
                    for ev in billing_service().tick(os.environ.get("NORTHCHART_PUBLIC_URL", "").rstrip("/")):
                        print(f"billing: {ev}", file=sys.stderr)
            except Exception as e:
                print(f"billing: {e}", file=sys.stderr)
        n += 1
        time.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- http

SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin",
                    "X-Frame-Options": "SAMEORIGIN", "Permissions-Policy": "camera=(), geolocation=(), payment=()",
                    "Content-Security-Policy": "frame-ancestors 'self'; object-src 'none'; base-uri 'self'"}
GZIP_TYPES = ("text/", "application/json", "application/javascript", "image/svg+xml", "application/manifest+json")
NOT_FOUND_PAGE = (b'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
                  b'content="width=device-width,initial-scale=1"><title>Page not found - Northcharts</title><style>'
                  b'body{font:15px system-ui,sans-serif;background:#f9fafb;color:#111827;display:grid;place-items:center;'
                  b'min-height:100vh;margin:0}main{text-align:center;padding:24px}h1{font-size:22px;margin:0 0 8px}'
                  b'p{color:#6b7280;margin:0 0 18px}a{display:inline-block;padding:10px 16px;border-radius:8px;'
                  b'background:#111827;color:#fff;text-decoration:none;margin:0 4px}a.s{background:#fff;color:#111827;'
                  b'border:1px solid #d1d5db}</style></head><body><main><h1>That page does not exist</h1><p>The link may be '
                  b'old or mistyped.</p><a href="/">Go to the desk</a><a class="s" href="/journal">Open your journal</a>'
                  b'</main></body></html>')


class Handler(BaseHTTPRequestHandler):
    user = via = deny_reason = None

    def log_message(self, *a):
        pass

    # ------------------------------------------------------------ response plumbing
    def send_response(self, code, message=None):
        self._started, self._sent_headers = True, set()
        super().send_response(code, message)

    def send_header(self, keyword, value):
        getattr(self, "_sent_headers", set()).add(keyword.lower())
        super().send_header(keyword, value)

    def end_headers(self):
        sent = getattr(self, "_sent_headers", set())
        for k, v in SECURITY_HEADERS.items():
            if k.lower() not in sent:
                super().send_header(k, v)
        try:
            if self._is_https() and "strict-transport-security" not in sent:
                super().send_header("Strict-Transport-Security", "max-age=15552000")
        except Exception:
            pass
        super().end_headers()

    def _safe(self, fn):
        """Run one request. A bug answers with a clear 500 instead of dropping the connection."""
        self._started = False
        try:
            return fn()
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception:
            import traceback
            path = urllib.parse.urlparse(self.path).path
            print(f"request failed: {self.command} {path}\n{traceback.format_exc()}", file=sys.stderr, flush=True)
            if getattr(self, "_started", False):
                return None
            try:
                if path.startswith("/api/"):
                    self._send_full(500, "application/json",
                                    b'{"ok": false, "error": "Something went wrong on our side. Try again in a moment."}')
                else:
                    self._send_full(500, "text/html; charset=utf-8", b'<!doctype html><meta charset="utf-8"><title>'
                                    b'Northcharts</title><p style="font:15px system-ui;padding:24px">Something went wrong '
                                    b'on our side. <a href="">Try again</a>.</p>')
            except Exception:
                pass
            return None

    def do_GET(self):
        return self._safe(self._do_GET)

    def do_POST(self):
        return self._safe(self._do_POST)

    def _auth_creds(self):
        user = os.environ.get("SIGNALDESK_USER") or AUTH_USER
        passwd = os.environ.get("SIGNALDESK_PASS")
        if passwd is None:
            passwd = AUTH_PASS
        return user, passwd

    # ------------------------------------------------------------ identity
    def _cookie(self, name):
        from http.cookies import SimpleCookie
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "")
            return c[name].value if name in c else None
        except Exception:
            return None

    def _client_ip(self):
        """The visitor's address. Forwarding headers are believed only from a proxy on this machine
        (Cloudflare tunnel, nginx) or when NORTHCHART_TRUST_PROXY=1; anyone else could fake them
        to dodge the sign-in lockout."""
        peer = self.client_address[0] if self.client_address else ""
        if peer in ("127.0.0.1", "::1") or os.environ.get("NORTHCHART_TRUST_PROXY") == "1":
            fwd = self.headers.get("CF-Connecting-IP") or (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            return fwd or peer
        return peer

    def _is_https(self):
        return (self.headers.get("X-Forwarded-Proto") == "https"
                or (os.environ.get("NORTHCHART_PUBLIC_URL") or "").startswith("https://"))

    def _identify(self):
        acc = accounts_service()
        it = self.headers.get("X-NC-Internal")
        if it and (self.client_address or ("",))[0] in ("127.0.0.1", "::1") and hmac.compare_digest(it, INTERNAL_TOKEN):
            uid = self.headers.get("X-NC-User") or "owner"
            u = acc.owner() if uid == "owner" else acc.get(uid)
            if u or uid == "owner":
                return u or {"uid": "owner", "email": "", "name": "", "role": "owner", "verified": True}, "internal"
        if os.environ.get("NORTHCHART_LOCAL") == "1":          # local desktop mode: no sign-in
            own = acc.owner()
            if own:
                return own, "basic"
            return {"uid": "owner", "email": "", "name": "", "role": "owner", "verified": True}, "open"
        tok = self._cookie("nc_s")
        if tok:
            u = acc.session_user(tok)
            if u:
                return u, "session"
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            u = acc.basic_user(h)
            return (u, "basic") if u else (None, "bad")
        if h[:7].lower() == "bearer " and h[7:].strip().startswith("nci_"):
            u = acc.ingest_user(h[7:].strip())
            return (u, "ingest") if u else (None, "bad")
        if not acc.has_users() and not self._auth_creds()[1]:
            return {"uid": "owner", "email": "", "name": "", "role": "owner", "verified": True}, "open"
        return None, None

    def _same_origin(self):
        src = self.headers.get("Origin") or self.headers.get("Referer") or ""
        host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or ""
        return bool(src) and urllib.parse.urlsplit(src).netloc == host

    def _authorized(self):
        u, via = self._identify()
        self.user, self.via, self.deny_reason = u, via, None
        if not u:
            return False
        path = urllib.parse.urlparse(self.path).path
        if via == "ingest" and not path.startswith(INGEST_PATHS):
            self.deny_reason = "a sync token can only send trades"
            return False
        if via == "session" and self.command in ("POST", "PUT", "DELETE") and not self._same_origin():
            self.deny_reason = "cross-site request refused"
            return False
        if not _is_owner(u) and path.startswith(OWNER_ONLY_PREFIXES):
            self.deny_reason = "only the desk owner can do this"
            return False
        enter_user(u)
        return True

    def _advisor_http(self, method, parsed):
        """The Advisor for whoever is signed in. On your own computer the PC service does the work;
        on the server the cloud hub runs each user's Advisor."""
        import northcharts_advisor as nadv
        name = parsed.path.rsplit("/", 1)[-1]
        u = self.user
        local = os.environ.get("NORTHCHART_LOCAL") == "1"
        owner = _is_owner(u)
        body = {}
        if method == "POST":
            ln = int(self.headers.get("Content-Length", 0) or 0)
            try:
                body = json.loads(self.rfile.read(ln) or b"{}") if ln <= TRACKER_MAX_BODY else {}
            except ValueError:
                body = {}
        if name in ("install", "firewall", "phone") and not (local and owner):
            return self._send_full(403, "application/json", b'{"ok": false, "error": "only on the desk on your own computer"}')
        hub = ADVISOR_HUB
        base = DATA_DIR if owner else accounts_service().user_dir(u)
        try:
            with nadv.user_root(base):
                nadv.ensure_started((u or {}).get("name") or "", owner)
                if method == "GET" and name == "thread":
                    since = float((urllib.parse.parse_qs(parsed.query).get("since") or ["0"])[0] or 0)
                    items = [i for i in reversed(nadv.inbox(200)) if i["ts"] > since]
                    code, out = 200, {"items": items, "context": self._advisor_context(u, hub)}
                elif method == "POST" and name == "chat":
                    text = str(body.get("text") or "").strip()[:2000]
                    if not text:
                        code, out = 400, {"ok": False, "error": "empty"}
                    elif hub and not local:
                        hub.submit(u, text, "app")
                        code, out = 200, {"ok": True}
                    else:
                        nadv.queue_command("chat", text=text)
                        code, out = 200, {"ok": nadv.status()["running"]}
                elif method == "POST" and name == "run" and hub and not local:
                    if body.get("routine") not in nadv.ROUTINES:
                        code, out = 400, {"ok": False, "error": "unknown routine"}
                    else:
                        hub.submit(u, "__run__:" + body["routine"])
                        code, out = 200, {"ok": True}
                elif method == "POST" and name in ("test", "brain") and hub and not local:
                    nadv.queue_command(name)
                    code, out = 200, {"ok": True}
                elif method == "POST" and name == "send_link":
                    if not hub:
                        code, out = 200, {"ok": False, "error": "Only on the live site."}
                    else:
                        root = (os.environ.get("NORTHCHART_PUBLIC_URL") or self._base_url()).rstrip("/")
                        hub._tg_send(hub.advisor(u), "Your Northcharts Advisor: " + root + "/advisor/app\n"
                                     "Open it, sign in, then Add to Home Screen.")
                        code, out = 200, {"ok": True}
                elif method == "POST" and name == "telegram_link":
                    code, out = (200, hub.link_code(u)) if hub else (200, {"ok": False, "error": "Telegram linking runs on the live site."})
                else:
                    code, out = nadv.api(method, name, body)
                if method == "GET" and name == "state" and code == 200:
                    out["mode"] = "local" if local else "cloud"
                    out["telegram_bot"] = bool(os.environ.get("NORTHCHART_TELEGRAM_TOKEN"))
                    out["user"] = {"name": (u or {}).get("name") or "", "owner": owner}
                    if hub and not local:
                        adv = hub.advisor(u)
                        out["status"].update(running=True, brain=adv.brain.mode, brain_note=adv.brain.note)
        except Exception as e:
            code, out = 400, {"ok": False, "error": str(e)}
        return self._send_full(code, "application/json", json.dumps(out, default=str).encode())

    def _advisor_context(self, u, hub):
        """The strip at the top of the Advisor app."""
        import northcharts_advisor as nadv
        try:
            pb = playbook_data(u) or {}
        except Exception:
            pb = {}
        try:
            q = journal_service(u).queue().get("count", 0)
        except Exception:
            q = 0
        reg, rr = pb.get("regime") or {}, pb.get("risk_room") or {}
        st = nadv.status()
        adv = hub.advisor(u) if hub and os.environ.get("NORTHCHART_LOCAL") != "1" else None
        return {"regime": reg.get("verdict"), "favoured": reg.get("favoured"), "half": (reg.get("vol_mult") or 1) < 1,
                "risk_usd": rr.get("combined_risk_usd") if rr.get("accounts") else None,
                "accounts": len(rr.get("accounts") or []), "stopped": bool(rr.get("stopped")), "queue": q,
                "desk": bool(pb), "next": (nadv.next_runs(nadv.load_config(), datetime.now()) or [None])[0],
                "brain": adv.brain.mode if adv else st["brain"], "thinking": bool(adv and adv.thinking),
                "live": dict(adv.live) if adv and adv.live else None}

    def _deny(self):
        path = urllib.parse.urlparse(self.path).path
        wants_html = self.command == "GET" and not path.startswith("/api/") \
            and "text/html" in (self.headers.get("Accept") or "text/html")
        if self.user is None and wants_html:
            nxt = urllib.parse.quote(self.path, safe="/?=&")
            return self._send_full(302, "text/plain", b"", {"Location": "/signin?next=" + nxt})
        status = 403 if self.user else 401
        msg = self.deny_reason or "sign in to Northcharts"
        return self._send_full(status, "application/json", json.dumps({"ok": False, "error": msg}).encode())

    # ------------------------------------------------------------ accounts: pages and API
    AUTH_PAGES = ("/signin", "/signup", "/setup", "/forgot", "/reset", "/verify", "/account",
                  "/legal/terms", "/legal/privacy", "/legal/risk", "/auth/google/start", "/auth/google/callback")

    def _session_cookie(self, token, max_age=30 * 86400):
        parts = [f"nc_s={token}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
        if self._is_https():
            parts.append("Secure")
        return "; ".join(parts)

    def _google(self, path, q, acc, pages, u, via, base):
        import northchart_accounts as na
        import northchart_google as ng
        def bad(msg, st=400, to="/signin"):
            # back to the page the person came from, with the reason shown in place
            return self._send_full(302, "text/plain", b"", {"Location": to + "?gerr=" + urllib.parse.quote(msg[:200])})
        if not ng.enabled():
            return bad("Google sign-in is not switched on for this desk yet. Sign in with email and password.")
        nxt = safe_next(q("next"))
        if path == "/auth/google/start":
            mode = "link" if q("mode") == "link" else "signin"
            if mode == "link" and via != "session":
                return bad("Sign in first, then connect Google from your account page.")
            url, state = _google_service().start(base, nxt, q("invite")[:40], mode, u["uid"] if mode == "link" else None)
            cookie = f"nc_g={state}; Path=/auth/google; HttpOnly; SameSite=Lax; Max-Age=600" + \
                ("; Secure" if self._is_https() else "")
            return self._send_full(302, "text/plain", b"", {"Location": url, "Set-Cookie": cookie})
        if q("error"):
            return bad("Google sign-in was cancelled.")
        p = {}
        try:
            claims, p = _google_service().finish(base, q("code"), q("state"), self._cookie("nc_g"))
            user, created = acc.google_user(claims, p.get("invite") or "", self._client_ip(), p["mode"], p.get("uid"))
        except (ValueError, na.AuthError) as e:
            dest = "/account" if p.get("mode") == "link" else ("/signup" if "invite" in str(e).lower() else "/signin")
            return bad(str(e), to=dest)
        if p["mode"] == "link":
            dest = "/account?google=linked"
            tok = self._cookie("nc_s")
        else:
            tok = acc.new_session(user["uid"], self._client_ip(), self.headers.get("User-Agent") or "")
            dest = "/account?welcome=1" if created else (p.get("next") or "/")
        headers = {"Location": dest}
        if tok:
            headers["Set-Cookie"] = self._session_cookie(tok)
        return self._send_full(302, "text/plain", b"", headers)

    def _auth_http(self, method, parsed):
        """Handle sign-in pages and /api/auth/*. Returns True when the request was answered."""
        path = parsed.path.rstrip("/") or "/"
        if not (path in self.AUTH_PAGES or path.startswith("/api/auth/")):
            return False
        import northchart_accounts as na
        import northchart_auth_pages as pages
        acc = accounts_service()
        qs = urllib.parse.parse_qs(parsed.query)
        q = lambda k: (qs.get(k) or [""])[0]
        base = self._base_url()
        html_ = lambda b, status=200, extra=None: self._send_full(status, "text/html; charset=utf-8", b, extra)
        js = lambda obj, status=200, extra=None: self._send_full(status, "application/json",
                                                               json.dumps(obj, default=str).encode(), extra)
        u, via = self._identify()
        self.user, self.via = u, via
        if method == "GET" and path.startswith("/auth/google/"):
            return self._google(path, q, acc, pages, u, via, base) or True
        if method == "GET":
            if path == "/signin":
                if u and via != "open" and acc.has_users():
                    return self._send_full(302, "text/plain", b"", {"Location": "/"}) or True
                return html_(pages.signin(acc.signup_mode(), acc.has_users(), acc.smtp_ready(),
                                          _google_enabled())) or True
            if path == "/setup":
                if acc.has_users():
                    return self._send_full(302, "text/plain", b"", {"Location": "/signin"}) or True
                return html_(pages.setup_page(bool(self._auth_creds()[1]))) or True
            if path == "/signup":
                return html_(pages.signup(acc.signup_mode() if acc.has_users() else "closed", q("invite"),
                                          _google_enabled())) or True
            if path == "/forgot":
                return html_(pages.forgot(acc.smtp_ready())) or True
            if path == "/reset":
                return html_(pages.reset(q("token"))) or True
            if path == "/verify":
                try:
                    acc.verify(q("token"))
                    return html_(pages.message("Email confirmed", "Thanks. Your email address is confirmed.")) or True
                except na.AuthError as e:
                    return html_(pages.message("Link not valid", str(e), "/account", "Go to your account"), 400) or True
            if path.startswith("/legal/"):
                return html_(pages.legal(path.split("/")[-1])) or True
            if path == "/api/auth/state":
                return js({"has_users": acc.has_users(), "signup_mode": acc.signup_mode(),
                           "smtp": acc.smtp_ready(), "google": _google_enabled()}) or True
            if path == "/api/auth/me":
                signed = via in ("session", "basic", "open")
                return js({"user": acc.public(u) if signed else None,
                           "signup_mode": acc.signup_mode(), "has_users": acc.has_users(),
                           "via": via, "google": _google_enabled(),
                           "plan": billing_service().plan_of(u) if signed else None,
                           "billing": __import__("northchart_billing").mode()}) or True
        # everything below needs a signed-in user
        public_post = ("/api/auth/signin", "/api/auth/signup", "/api/auth/setup", "/api/auth/forgot",
                       "/api/auth/reset")
        if method == "POST" and not self._same_origin() and via != "basic":
            return js({"ok": False, "error": "cross-site request refused"}, 403) or True
        body = {}
        if method == "POST":
            ln = int(self.headers.get("Content-Length", 0) or 0)
            if ln > 20000:
                return js({"ok": False, "error": "body too large"}, 413) or True
            try:
                body = json.loads(self.rfile.read(ln) or b"{}")
                body = body if isinstance(body, dict) else {}
            except Exception:
                return js({"ok": False, "error": "invalid JSON"}, 400) or True
        b = lambda k: str(body.get(k) or "")
        ip, ua = self._client_ip(), self.headers.get("User-Agent") or ""
        try:
            if method == "POST" and path in public_post:
                if path == "/api/auth/signin":
                    user, tok = acc.login(b("email"), b("password"), ip, ua)
                elif path == "/api/auth/setup":
                    loop_ip = ip if not (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For")) \
                        else "203.0.113.1"
                    user = acc.setup_owner(b("email"), b("name"), b("password"), b("legacy_password"), loop_ip)
                    tok = acc.new_session(user["uid"], ip, ua)
                elif path == "/api/auth/signup":
                    user = acc.signup(b("email"), b("name"), b("password"), b("invite"), ip)
                    tok = acc.new_session(user["uid"], ip, ua)
                    acc.send_verify(user, base)
                elif path == "/api/auth/forgot":
                    acc.start_reset(b("email"), base, ip)
                    return js({"ok": True}) or True
                else:   # reset
                    user = acc.finish_reset(b("token"), b("password"))
                    tok = acc.new_session(user["uid"], ip, ua)
                return js({"ok": True, "user": acc.public(user)}, 200,
                          {"Set-Cookie": self._session_cookie(tok)}) or True
            if not u or via not in ("session", "basic", "open"):
                if path == "/account":
                    return self._send_full(302, "text/plain", b"", {"Location": "/signin?next=/account"}) or True
                return js({"ok": False, "error": "sign in first"}, 401) or True
            if via == "open":
                if path == "/account":
                    return self._send_full(302, "text/plain", b"", {"Location": "/setup"}) or True
                return js({"ok": False, "error": "create the owner account first at /setup"}, 400) or True
            uid, tok = u["uid"], self._cookie("nc_s")
            enter_user(u)
            if method == "GET":
                if path == "/account":
                    return html_(pages.account()) or True
                if path == "/api/auth/sessions":
                    return js({"sessions": acc.sessions(uid, tok)}) or True
                if path == "/api/auth/tokens":
                    return js({"tokens": acc.ingest_tokens(uid)}) or True
                if path == "/api/auth/invites":
                    if u.get("role") != "owner":
                        return js({"ok": False, "error": "only the desk owner can invite"}, 403) or True
                    return js({"invites": acc.invites()}) or True
                if path == "/api/auth/export.zip":
                    mod = _tracker_module()
                    data = mod.backup_zip() if mod else b""
                    return self._send_full(200, "application/zip", data, {
                        "Content-Disposition": 'attachment; filename="northchart-journal.zip"'}) or True
            else:
                if path == "/api/auth/signout":
                    acc.logout(tok)
                    return js({"ok": True}, 200, {"Set-Cookie": self._session_cookie("", 0)}) or True
                if path == "/api/auth/profile":
                    acc.update_profile(uid, b("name"))
                    return js({"ok": True}) or True
                if path == "/api/auth/google/unlink":
                    acc.unlink_google(uid)
                    return js({"ok": True}) or True
                if path == "/api/auth/password":
                    acc.change_password(uid, b("old"), b("new"), keep_token=tok)
                    return js({"ok": True}) or True
                if path == "/api/auth/verify/resend":
                    acc.send_verify(u, base)
                    return js({"ok": True, "emailed": acc.smtp_ready()}) or True
                if path == "/api/auth/sessions/revoke":
                    acc.revoke_sessions(uid, sid=None if body.get("others") else b("sid"), keep_token=tok)
                    return js({"ok": True}) or True
                if path == "/api/auth/tokens":
                    import northchart_billing as nbl
                    try:
                        billing_service().require(u, "broker_sync")
                    except nbl.Upgrade as e:
                        return js(e.payload(), 402) or True
                    return js({"ok": True, "token": acc.new_ingest_token(uid, b("label"))}) or True
                if path == "/api/auth/tokens/revoke":
                    acc.revoke_ingest(uid, b("id"))
                    return js({"ok": True}) or True
                if path in ("/api/auth/invites", "/api/auth/invites/revoke"):
                    if u.get("role") != "owner":
                        return js({"ok": False, "error": "only the desk owner can invite"}, 403) or True
                    if path.endswith("revoke"):
                        acc.revoke_invite(b("id"))
                        return js({"ok": True}) or True
                    return js({"ok": True, "code": acc.new_invite(uid, b("email"))}) or True
                if path == "/api/auth/delete":
                    acc.delete(uid, b("password"))
                    return js({"ok": True}, 200, {"Set-Cookie": self._session_cookie("", 0)}) or True
        except na.AuthError as e:
            return js({"ok": False, "error": str(e)}, 400) or True
        return js({"ok": False, "error": "not found"}, 404) or True

    def _send(self, body, ctype):
        return self._send_full(200, ctype, body)

    def _send_full(self, status, ctype, body, headers=None):
        hdr = {"Content-Type": ctype, "Cache-Control": "no-store"}
        for k, v in (headers or {}).items():       # caller's headers win over the defaults
            hdr = {key: val for key, val in hdr.items() if key.lower() != k.lower()}
            hdr[k] = v
        if len(body) > 1400 and ctype.startswith(GZIP_TYPES) and "content-encoding" not in {k.lower() for k in hdr} \
                and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            body = gzip.compress(body, 6)
            hdr["Content-Encoding"] = "gzip"
            hdr["Vary"] = "Accept-Encoding"
        hdr["Content-Length"] = str(len(body))
        self.send_response(status)
        for k, v in hdr.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _tracker(self, method, parsed, body=None):
        mod = _tracker_module()
        if mod is None:
            return self._send_full(503, "application/json",
                                   b'{"ok": false, "error": "tracker not installed"}')
        qs = urllib.parse.parse_qs(parsed.query)
        status, ctype, out, headers = mod.handle(method, parsed.path, qs, body,
                                                 paper_source=_paper_tickets)
        self._send_full(status, ctype, out, headers)

    def _router(self, method, parsed, body=None):
        mod = _router_module()
        if mod is None:
            return self._send_full(503, "application/json",
                                   b'{"ok": false, "error": "router not installed"}')
        qs = urllib.parse.parse_qs(parsed.query)

        def latest_signal(sym):
            with state_lock:
                return json.loads(json.dumps(latest.get(sym) or {}))
        status, ctype, out, headers = mod.handle(method, parsed.path, qs, body,
                                                 latest_signal=latest_signal)
        self._send_full(status, ctype, out, headers)

    # ------------------------------------------------ Northcharts Connect (MCP)
    def _base_url(self):
        fixed = os.environ.get("NORTHCHART_PUBLIC_URL")
        if fixed:
            return fixed.rstrip("/")
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip() or "http"
        host = (self.headers.get("X-Forwarded-Host") or self.headers.get("Host")
                or f"localhost:{PORT}").split(",")[0].strip()
        return f"{proto}://{host}"

    def _connect_http(self, method):
        parsed = urllib.parse.urlparse(self.path)
        body = b""
        if method == "POST":
            ln = int(self.headers.get("Content-Length", 0) or 0)
            if ln > TRACKER_MAX_BODY:
                return self._send_full(413, "application/json", b'{"error": "body too large"}')
            body = self.rfile.read(ln) if ln else b""
        ip = (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For")
              or self.client_address[0]).split(",")[0].strip()
        status, headers, out = connect_service().handle(
            method, parsed.path, parsed.query, self.headers, body, self._base_url(), ip)
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        if "Content-Length" not in headers:
            self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        if method != "HEAD" and out:
            self.wfile.write(out)

    def _is_connect(self):
        import northchart_connect as nc
        return nc.is_public_path(urllib.parse.urlparse(self.path).path)

    def do_OPTIONS(self):
        if self._is_connect():
            return self._connect_http("OPTIONS")
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        if self._is_connect():
            return self._connect_http("HEAD")
        if not self._authorized():
            return self._deny()
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_DELETE(self):
        if self._is_connect():
            return self._connect_http("DELETE")
        self.send_response(405)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _agent_stream(self, svc, body):
        """Stream an agent answer as Server-Sent Events (tool steps, charts, text)."""
        import northchart_agent as na
        agent = na.DeskAgent(svc, lambda: SYMBOLS)
        q = str(body.get("question") or "")
        sym = str(body.get("symbol") or "XAUUSD").upper()
        hist = body.get("history") if isinstance(body.get("history"), list) else []
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for ev in agent.stream(q, sym, hist):
                self.wfile.write(b"data: " + json.dumps(ev, default=str).encode() + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # the user pressed Stop or closed the panel

    def _agent_post(self, parsed):
        ln = int(self.headers.get("Content-Length", 0) or 0)
        if ln > TRACKER_MAX_BODY:
            return self._send_full(413, "application/json", b'{"ok": false, "error": "body too large"}')
        try:
            body = json.loads(self.rfile.read(ln) or b"{}")
        except Exception:
            body = None
        if not isinstance(body, dict):
            return self._send_full(400, "application/json", b'{"ok": false, "error": "invalid JSON"}')
        svc = connect_service()
        if parsed.path == "/api/agent/stream":
            import northchart_billing as nbl
            try:
                billing_service().use_agent(self.user)
            except nbl.Upgrade as e:
                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                ev = {"type": "upgrade", "message": e.text,
                      "need": e.need, "href": "/billing?plan=" + e.need,
                      "plan_name": nbl.PLANS[e.need]["name"]}
                for x in (ev, {"type": "done"}):
                    self.wfile.write(b"data: " + json.dumps(x).encode() + b"\n\n")
                return
            return self._agent_stream(svc, body)
        if parsed.path == "/api/agent/run":
            ok, result = svc.run_tool(str(body.get("tool") or ""), body.get("args") or {},
                                      client="Northcharts UI")
            return self._send(json.dumps({"ok": ok, "result": result}, default=str).encode(),
                              "application/json")
        if parsed.path == "/api/agent/revoke":
            svc.revoke_all()
            return self._send(b'{"ok": true}', "application/json")
        return self._send_full(404, "application/json", b'{"ok": false, "error": "not found"}')

    # ------------------------------------------------------------ brokers
    def _brokers_http(self, method, parsed):
        path = parsed.path
        if not (path.startswith("/api/brokers") or path.startswith("/api/ingest/") or path.startswith("/bridge/")):
            return False
        import northchart_brokers as nb
        js = lambda obj, status=200: self._send_full(status, "application/json", json.dumps(obj, default=str).encode())
        u = self.user
        conns = broker_connections(u)
        if method == "GET":
            if path == "/api/brokers":
                cat = nb.catalogue(metaapi_client() is not None)
                return js({**cat, "connections": conns.list(), "desk_url": self._base_url(),
                           "secret_from_env": bool(os.environ.get("NORTHCHART_SECRET_KEY"))}) or True
            if path in ("/bridge/NorthchartBridge.mq5", "/bridge/NorthchartBridge.mq4"):
                fn = os.path.join(BASE_DIR, "tools", "northchart_bridge", os.path.basename(path))
                try:
                    with open(fn, "rb") as f:
                        data = f.read().replace(b'"https://desktrading-today.precifarm.com"; // Northcharts address',
                                                ('"' + self._base_url() + '"; // Northcharts address').encode())
                except OSError:
                    return js({"ok": False, "error": "bridge file missing"}, 404) or True
                return self._send_full(200, "application/octet-stream", data, {
                    "Content-Disposition": f'attachment; filename="{os.path.basename(path)}"'}) or True
            return js({"ok": False, "error": "not found"}, 404) or True
        ln = int(self.headers.get("Content-Length", 0) or 0)
        limit = 12_000_000 if path == "/api/brokers/import" else 4_000_000
        if ln > limit:
            return js({"ok": False, "error": "file too large (12 MB at most)"}, 413) or True
        try:
            body = json.loads(self.rfile.read(ln) or b"{}")
            body = body if isinstance(body, dict) else {}
        except Exception:
            return js({"ok": False, "error": "invalid JSON"}, 400) or True
        b = lambda k, d="": str(body.get(k) if body.get(k) is not None else d).strip()
        acct_type = lambda v: {"REAL": "PERSONAL", "LIVE": "PERSONAL", "PERSONAL": "PERSONAL", "DEMO": "DEMO",
                               "PROP": "PROP"}.get(str(v or "").upper(), "PERSONAL")
        label_of = lambda broker, login: re.sub(r"[^A-Z0-9]+", "-", f"{broker}-{login}".upper()).strip("-")[:40]
        import northchart_billing as nbl
        try:
            if path in ("/api/ingest/bridge", "/api/brokers/metaapi", "/api/brokers/sync"):
                billing_service().require(u, "metaapi" if path != "/api/ingest/bridge" else "broker_sync")
            if path == "/api/ingest/bridge":
                _require_broker_room(u, conns, {"kind": "bridge", "login": b("login"), "server": b("server")})
            if path == "/api/brokers/metaapi":
                _require_broker_room(u, conns, {"kind": "metaapi", "login": b("login"), "server": b("server")})
        except nbl.Upgrade as e:
            return self._upgrade(e) or True
        try:
            if path == "/api/ingest/bridge":
                login, server = b("login"), b("server")
                if not login or not server:
                    return js({"ok": False, "error": "login and server are required"}, 400) or True
                broker = b("broker", "MetaTrader")[:60]
                fills = nb.bridge_fills(body)
                res = conns.ingest({"kind": "bridge", "login": login, "server": server}, "bridge", broker,
                                   label_of(broker, login), acct_type(body.get("account_mode")), fills,
                                   broker=broker, platform=b("platform", "mt5"),
                                   currency=b("currency"), label=f"{broker} {login}")
                return js({"ok": True, **res}) or True
            if path == "/api/brokers/manual":      # a trade typed in by hand: part of every plan
                fill = nb.manual_fill(body)
                res = conns.ingest({"kind": "manual", "account_label": "MANUAL"}, "manual", "Added by hand", "MANUAL",
                                   acct_type(body.get("account_type")), [fill], broker="Added by hand",
                                   label="Trades added by hand")
                if res.get("errors"):
                    return js({"ok": False, "error": res["errors"][0]}, 400) or True
                if res.get("duplicates"):
                    return js({"ok": False, "error": "This trade is already in your journal."}, 409) or True
                try:
                    res["journal"] = journal_service(u).auto_pass(force=True)
                except Exception as e:
                    res["journal"] = {"errors": [str(e)[:120]]}
                return js({"ok": True, "id": fill["broker_trade_id"], **res}) or True
            if path == "/api/brokers/import":
                raw = base64.b64decode(b("content_b64") or "")
                offset = float(body.get("offset_hours") or 0)
                kind, fills, info = nb.parse_statement(b("filename"), raw, offset, body.get("mapping") or None)
                if info.get("error") or info.get("missing"):
                    return js({"ok": False, "kind": kind, "error": info.get("error") or
                               "Some columns could not be matched. Pick them below.", **info}, 400) or True
                if not fills:
                    return js({"ok": False, "kind": kind, "error": "No closed trades found in this file."}, 400) or True
                broker = b("broker", "Statement")[:60]
                label = b("account_label") or label_of(broker, "IMPORT")
                res = conns.ingest({"kind": "statement", "account_label": label}, "statement", broker, label,
                                   acct_type(body.get("account_type")), fills, broker=broker,
                                   label=f"{broker} statement", last_file=b("filename")[:80])
                return js({"ok": True, "kind": kind, "found": len(fills), **res, **({"mapping": info.get("mapping")}
                                                                                    if info.get("mapping") else {})}) or True
            if path == "/api/brokers/metaapi":
                api = metaapi_client()
                if api is None:
                    return js({"ok": False, "error": "MetaApi is not switched on for this desk. Use the free "
                                                     "Northcharts Bridge instead."}, 400) or True
                login, server, pw = b("login"), b("server"), str(body.get("password") or "")
                platform = b("platform", "mt5").lower()
                if not (login and server and pw) or platform not in ("mt4", "mt5"):
                    return js({"ok": False, "error": "Enter the account number, server and investor password."}, 400) or True
                broker = b("broker", "MetaTrader")[:60]
                acc_id, region = api.create(login, pw, server, platform, f"northchart {label_of(broker, login)}")
                del pw, body["password"]
                st, info = api.info(acc_id, region)
                if st == 200 and info.get("investorMode") is False:
                    api.remove(acc_id)
                    return js({"ok": False, "error": "That is the master (trading) password. Northcharts only "
                                                     "accepts the investor (read-only) password."}, 400) or True
                c = conns.upsert({"kind": "metaapi", "login": login, "server": server}, broker=broker,
                                 platform=platform, account_label=label_of(broker, login),
                                 account_type=acct_type(body.get("account_type")), label=f"{broker} {login}",
                                 state="connecting", secret=_vault.seal({"account_id": acc_id, "region": region}),
                                 investor_checked=(st == 200 and info.get("investorMode") is True))
                threading.Thread(target=self._metaapi_first_sync, args=(u, c["id"]), daemon=True).start()
                return js({"ok": True, "connection": c}) or True
            if path == "/api/brokers/sync":
                api = metaapi_client()
                if api is None:
                    return js({"ok": False, "error": "MetaApi is not switched on for this desk"}, 400) or True
                return js({"ok": True, **conns.sync_metaapi(b("id"), api)}) or True
            if path == "/api/brokers/remove":
                c = conns.get(b("id"))
                if not c:
                    return js({"ok": False, "error": "unknown connection"}, 404) or True
                if c.get("kind") == "metaapi" and metaapi_client():
                    try:
                        metaapi_client().remove(_vault.open(c["secret"])["account_id"])
                    except Exception:
                        pass
                conns.remove(c["id"])
                return js({"ok": True}) or True
        except (ValueError, KeyError) as e:
            return js({"ok": False, "error": str(e)}, 400) or True
        return js({"ok": False, "error": "not found"}, 404) or True

    # ------------------------------------------------------------ billing
    BILLING_CALLBACKS = ("/api/billing/paystack/webhook", "/api/billing/mpesa/callback", "/api/billing/mpesa/ratiba",
                         "/api/billing/mpesa/c2b/confirm", "/api/billing/mpesa/c2b/validate")

    def _billing_public(self, method, parsed):
        """Pricing page, card return and payment-provider callbacks: no sign-in, each checked its own way."""
        path = parsed.path.rstrip("/") or "/"
        import northchart_billing as nbl
        if method == "GET" and path == "/pricing":
            import northchart_billing_pages as bp
            u, via = self._identify()
            signed = bool(u) and via in ("session", "basic")
            return self._send_full(200, "text/html; charset=utf-8",
                                   bp.pricing(signed, billing_service().catalogue())) or True
        if method == "GET" and path == "/billing/return":
            ref = (urllib.parse.parse_qs(parsed.query).get("reference") or [""])[0][:40]
            try:
                st = billing_service().check(ref)
            except nbl.PaymentError as e:
                st = str(e)
            dest = "/billing?paid=1" if st == "paid" else \
                "/billing?payerr=" + urllib.parse.quote("The card payment was not completed." if st != "pending"
                                                       else "The bank is still confirming the payment. It will show here shortly.")
            return self._send_full(302, "text/plain", b"", {"Location": dest}) or True
        if method != "POST" or path not in self.BILLING_CALLBACKS:
            return False
        ln = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(min(ln, 200_000)) if ln else b""
        bl = billing_service()
        ok_mpesa = lambda: self._send_full(200, "application/json", b'{"ResultCode": 0, "ResultDesc": "Accepted"}') or True
        try:
            body = json.loads(raw or b"{}")
            body = body if isinstance(body, dict) else {}
        except ValueError:
            body = {}
        try:
            if path == "/api/billing/paystack/webhook":
                good = bl.paystack_webhook(raw, self.headers.get("x-paystack-signature") or "")
                return self._send_full(200 if good else 401, "application/json", b"{}") or True
            if path == "/api/billing/mpesa/callback":
                threading.Thread(target=bl.mpesa_callback, args=(body,), daemon=True).start()
                return ok_mpesa()    # answer Safaricom at once; the status query runs behind
            if path == "/api/billing/mpesa/ratiba":
                bl.ratiba_callback(body)
                return ok_mpesa()
            if path == "/api/billing/mpesa/c2b/validate":
                return ok_mpesa()
            if path == "/api/billing/mpesa/c2b/confirm":
                bl.c2b_confirmation(body, self._client_ip())
                return ok_mpesa()
        except Exception as e:
            print(f"billing callback {path}: {e}", file=sys.stderr)
            return self._send_full(200, "application/json", b"{}") or True
        return False

    def _billing_http(self, method, parsed):
        path = parsed.path.rstrip("/") or "/"
        if not (path in ("/billing", "/billing/receipt") or path.startswith("/api/billing/")):
            return False
        import northchart_billing as nbl
        import northchart_billing_pages as bp
        bl = billing_service()
        u = self.user
        owner = _is_owner(u)
        qs = urllib.parse.parse_qs(parsed.query)
        q = lambda k, d="": (qs.get(k) or [d])[0]
        js = lambda obj, status=200: self._send_full(status, "application/json", json.dumps(obj, default=str).encode()) or True
        try:
            if method == "GET":
                if path == "/billing":
                    return self._send_full(200, "text/html; charset=utf-8", bp.billing()) or True
                if path == "/billing/receipt":
                    p = bl.payment(q("ref")[:40], None if owner else u["uid"])
                    if not p or p["status"] != "paid":
                        return self._send_full(404, "text/plain", b"receipt not found") or True
                    who = accounts_service().get(p["uid"]) or {"email": "", "name": ""}
                    return self._send_full(200, "text/html; charset=utf-8", bp.receipt(p, who)) or True
                if path == "/api/billing/state":
                    return js({**bl.status(u), "catalogue": bl.catalogue()})
                if path == "/api/billing/quote":
                    return js({"ok": True, **bl.quote(u, q("plan"), q("interval", "month"))})
                if path == "/api/billing/status":
                    ref = q("ref")[:40]
                    st = bl.check(ref, u["uid"])
                    p = bl.payment(ref)
                    return js({"ok": True, "status": st, "note": p.get("note") or ""})
                if path == "/api/billing/admin":
                    if not owner:
                        return js({"ok": False, "error": "only the desk owner"}, 403)
                    d = bl.daraja
                    return js({**bl.overview(), "setup": {
                        "daraja": d.ready(), "daraja_env": d.env, "shortcode": d.shortcode, "till": d.till,
                        "mpesa_via": nbl.mpesa_via(),
                        "paystack": bl.paystack.ready(), "paystack_test": bl.paystack.test_mode(),
                        "public_url": bool(os.environ.get("NORTHCHART_PUBLIC_URL")),
                        "signup_open": accounts_service().signup_mode() == "open"}})
                return js({"ok": False, "error": "not found"}, 404)
            ln = int(self.headers.get("Content-Length", 0) or 0)
            try:
                body = json.loads(self.rfile.read(ln) or b"{}") if ln <= 20000 else {}
                body = body if isinstance(body, dict) else {}
            except ValueError:
                body = {}
            b = lambda k: str(body.get(k) or "").strip()
            base = self._base_url()
            if path == "/api/billing/checkout":
                return js({"ok": True, **bl.checkout(u, b("plan"), b("interval") or "month", b("method"), base, b("phone"))})
            if path == "/api/billing/cancel":
                return js({"ok": True, "until": bl.cancel(u)})
            if path == "/api/billing/resume":
                bl.resume(u)
                return js({"ok": True})
            if path == "/api/billing/autopay":
                return js({"ok": True, **bl.set_autopay(u, b("method"), base, b("phone"))})
            if path.startswith("/api/billing/admin/"):
                if not owner:
                    return js({"ok": False, "error": "only the desk owner"}, 403)
                if path == "/api/billing/admin/grant":
                    bl.grant(b("uid"), b("plan"), int(body.get("days") or 30), b("note"))
                    return js({"ok": True})
                if path == "/api/billing/admin/register-c2b":
                    bl.daraja.register_c2b(base + "/api/billing/mpesa/c2b/confirm", base + "/api/billing/mpesa/c2b/validate")
                    return js({"ok": True})
        except nbl.PaymentError as e:
            return js({"ok": False, "error": str(e)}, 400)
        return js({"ok": False, "error": "not found"}, 404)

    def _upgrade(self, e):
        return self._send_full(402, "application/json", json.dumps(e.payload()).encode())

    def _metaapi_first_sync(self, u, cid):
        enter_user(u)
        try:
            time.sleep(5)
            broker_connections(u).sync_metaapi(cid, metaapi_client())
        except Exception as e:
            print(f"brokers: first sync {cid}: {e}", file=sys.stderr)

    def _do_POST(self):
        if self._is_connect():
            return self._connect_http("POST")
        if self._billing_public("POST", urllib.parse.urlparse(self.path)):
            return
        if self._auth_http("POST", urllib.parse.urlparse(self.path)):
            return
        if not self._authorized():
            return self._deny()
        parsed = urllib.parse.urlparse(self.path)
        import northchart_billing as nbl
        try:
            if self.via == "ingest" and parsed.path.startswith("/api/tracker/import/fills"):
                billing_service().require(self.user, "broker_sync")       # TradingView sync
            if parsed.path == "/api/journal/draft":
                billing_service().require(self.user, "journal_drafts")
        except nbl.Upgrade as e:
            return self._upgrade(e)
        if self._billing_http("POST", parsed):
            return
        if self._brokers_http("POST", parsed):
            return
        if parsed.path.startswith("/api/agent/"):
            return self._agent_post(parsed)
        if parsed.path.startswith("/api/advisor/"):
            return self._advisor_http("POST", parsed)
        if parsed.path == "/api/playbook/account":
            ln = int(self.headers.get("Content-Length", 0) or 0)
            try:
                body = json.loads(self.rfile.read(ln) or b"{}") if ln <= TRACKER_MAX_BODY else {}
                act = str(body.get("action") or "update")
                if act == "add":
                    playbook_store().add(str(body.get("firm") or ""), body.get("size"), str(body.get("name") or ""))
                elif act == "remove":
                    playbook_store().remove(str(body.get("id") or ""))
                else:
                    fields = {k: v for k, v in (body.get("fields") or {}).items()}
                    playbook_store().update(str(body.get("id") or ""), fields)
                return self._send(json.dumps(playbook_data(fresh=True), default=str).encode(), "application/json")
            except Exception as e:
                return self._send_full(400, "application/json",
                                       json.dumps({"ok": False, "error": str(e)}).encode())
        if parsed.path in ("/api/journal/update", "/api/journal/sync", "/api/journal/review", "/api/journal/draft"):
            ln = int(self.headers.get("Content-Length", 0) or 0)
            try:
                body = json.loads(self.rfile.read(ln) or b"{}") if ln <= TRACKER_MAX_BODY else {}
            except Exception:
                body = {}
            jn = journal_service()
            try:
                if parsed.path == "/api/journal/sync":
                    out = {"ok": True, **jn.auto_pass(force=True)}
                elif parsed.path == "/api/journal/review":
                    out = jn.review(str(body.get("id") or ""), body)
                elif parsed.path == "/api/journal/draft":
                    out = jn.draft_with_claude(str(body.get("id") or ""))
                else:
                    out = jn.update(str(body.get("id") or ""), str(body.get("field") or ""), body.get("value"))
                return self._send(json.dumps(out).encode(), "application/json")
            except Exception as e:
                return self._send_full(400, "application/json",
                                       json.dumps({"ok": False, "error": str(e)}).encode())
        if parsed.path.startswith("/api/router/"):
            ln = int(self.headers.get("Content-Length", 0) or 0)
            if ln > TRACKER_MAX_BODY:
                return self._send_full(413, "application/json",
                                       b'{"ok": false, "error": "body too large"}')
            try:
                body = json.loads(self.rfile.read(ln) or b"{}")
            except Exception:
                return self._send_full(400, "application/json",
                                       b'{"ok": false, "error": "invalid JSON"}')
            return self._router("POST", parsed, body if isinstance(body, dict) else {})
        if parsed.path.startswith("/api/tracker/"):
            ln = int(self.headers.get("Content-Length", 0) or 0)
            if ln > TRACKER_MAX_BODY:
                return self._send_full(413, "application/json",
                                       b'{"ok": false, "error": "body too large"}')
            try:
                body = json.loads(self.rfile.read(ln) or b"{}")
            except Exception:
                return self._send_full(400, "application/json",
                                       b'{"ok": false, "error": "invalid JSON"}')
            if not isinstance(body, dict):
                body = {}
            return self._tracker("POST", parsed, body)
        if self.path != "/api/tv_login":
            return self._send_full(404, "application/json", b'{"ok": false, "error": "not found"}')
        try:
            ln = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(ln) or b"{}")
        except Exception:
            body = {}
        mode = body.get("mode")
        if mode == "logout":
            tv_auth.update({"sessionid": None, "sessionid_sign": None,
                            "username": None})
            save_auth()
            resp = {"ok": True, "username": None}
        elif mode == "cookie":
            sid = (body.get("sessionid") or "").strip()
            sign = (body.get("sessionid_sign") or "").strip() or None
            user = tv_validate_cookie(sid, sign) if sid else None
            if user:
                tv_auth.update({"sessionid": sid, "sessionid_sign": sign,
                                "username": user})
                save_auth()
                resp = {"ok": True, "username": user}
            else:
                resp = {"ok": False, "error": "cookie rejected - copy fresh "
                        "sessionid AND sessionid_sign while logged in"}
        elif mode == "password":
            r = tv_login_password(body.get("username", ""),
                                  body.get("password", ""))
            if r.get("ok"):
                tv_auth.update({"sessionid": r["sessionid"],
                                "sessionid_sign": r.get("sessionid_sign"),
                                "username": r["username"]})
                save_auth()
                resp = {"ok": True, "username": r["username"]}
            else:
                resp = r
        else:
            resp = {"ok": False, "error": "bad request"}
        self._send(json.dumps(resp).encode(), "application/json")

    def _do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if self._is_connect():
            return self._connect_http("GET")
        # Desktop app (PWA) assets are public: browsers fetch the manifest without credentials.
        import northchart_pwa
        if parsed.path in northchart_pwa.PUBLIC_PATHS:
            ctype, body = northchart_pwa.serve(parsed.path)
            return self._send_full(200, ctype, body, {"Service-Worker-Allowed": "/"}
                                   if parsed.path == "/sw.js" else None)
        # Render/platform health probes must not require HTTP Basic auth.
        if parsed.path == "/api/health":
            with state_lock:
                ok = sum(1 for s in SYMBOLS
                         if latest.get(s, {}).get("status") == "ok")
            self._send(json.dumps({
                "status": "ok", "engine": ENGINE_V, "symbols_ok": ok,
                "symbols_total": len(SYMBOLS),
                "macro_ts": macro_cache.get("ts"),
                "port": PORT,
            }).encode(), "application/json")
            return
        if self._billing_public("GET", parsed):
            return
        if self._auth_http("GET", parsed):
            return
        if not self._authorized():
            return self._deny()
        if self._billing_http("GET", parsed):
            return
        if self._brokers_http("GET", parsed):
            return
        if parsed.path.startswith("/static/"):
            name = os.path.basename(parsed.path)
            ext = next((e for e in STATIC_TYPES if name.endswith(e)), None)
            fn = os.path.join(STATIC_DIR, name)
            if not ext or not os.path.isfile(fn):
                return self._send_full(404, "text/plain", b"not found")
            with open(fn, "rb") as f:
                return self._send_full(200, STATIC_TYPES[ext], f.read(), {"Cache-Control": "public, max-age=86400"})
        if parsed.path == "/api/chart/bars":
            q = urllib.parse.parse_qs(parsed.query)
            try:
                out = bars_service().get((q.get("sym") or ["XAUUSD"])[0], (q.get("tf") or ["15m"])[0])
                return self._send(json.dumps(out).encode(), "application/json")
            except ValueError as e:
                return self._send_full(400, "application/json", json.dumps({"ok": False, "error": str(e)}).encode())
            except Exception as e:
                print(f"chart bars failed: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                return self._send_full(502, "application/json", json.dumps(
                    {"ok": False, "error": "Price history is not available right now."}).encode())
        qs = urllib.parse.parse_qs(parsed.query)
        sym = (qs.get("sym") or ["XAUUSD"])[0]
        if sym not in SYMBOLS:
            sym = "XAUUSD"
        if parsed.path == "/api/signal":
            with state_lock:
                body = json.dumps(latest[sym]).encode()
            self._send(body, "application/json")
        elif parsed.path == "/api/ask":
            q = (qs.get("q") or [""])[0]
            import northchart_billing as nbl
            try:
                billing_service().use_agent(self.user)
                ans = copilot_answer(sym, q)
            except nbl.Upgrade as e:
                ans = str(e)
            self._send(json.dumps({"answer": ans}).encode(),
                       "application/json")
        elif parsed.path == "/api/desk/brief":
            extra = {
                "calendar": (qs.get("calendar") or [None])[0],
                "open_positions": (qs.get("open_positions") or [None])[0],
                "account_balance": (qs.get("account_balance") or [None])[0],
                "secondary": (qs.get("secondary") or [None])[0],
            }
            text = precifarm_brief_for(sym, extra)
            fmt = (qs.get("format") or ["text"])[0]
            if fmt == "json":
                body = json.dumps({"sym": sym, "brief": text}).encode()
                self._send(body, "application/json")
            else:
                self._send(text.encode("utf-8"), "text/plain; charset=utf-8")
        elif parsed.path == "/api/roster":
            self._send(json.dumps(roster_payload()).encode(), "application/json")
        elif parsed.path == "/api/agent/status":
            left, cap = billing_service().agent_left(self.user)
            self._send(json.dumps({**connect_service().status(self._base_url()), "agent_left": left,
                                   "agent_cap": cap}).encode(), "application/json")
        elif parsed.path == "/api/agent/activity":
            try:
                n = int((qs.get("limit") or ["50"])[0] or 50)
            except ValueError:
                n = 50
            self._send(json.dumps({"activity": connect_service().activity_feed(min(n, 300))}).encode(),
                       "application/json")
        elif parsed.path.startswith("/api/tracker/"):
            self._tracker("GET", parsed)
        elif parsed.path.startswith("/api/router/"):
            self._router("GET", parsed)
        elif parsed.path in ("/router", "/router/", "/tracker", "/tracker/"):
            # Tracker and Router pages were replaced by the automatic journal.
            self.send_response(302)
            self.send_header("Location", "/journal")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif parsed.path in ("/advisor", "/advisor/"):
            import northchart_advisor_page
            import northchart_ui
            self._send(northchart_ui.inject(northchart_advisor_page.PAGE.encode("utf-8"), "advisor"),
                       "text/html; charset=utf-8")
        elif parsed.path == "/advisor/install.cmd":
            import northcharts_advisor
            body = northcharts_advisor.install_cmd(str(PORT)).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="Install Northcharts Advisor.cmd"')
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif parsed.path.startswith("/api/advisor/"):
            self._advisor_http("GET", parsed)
        elif parsed.path in ("/advisor/app", "/advisor/app/"):
            if os.environ.get("NORTHCHART_LOCAL") == "1":
                import northcharts_advisor as nadv
                port = nadv.load_config().get("app_port", 8897)
                return self._send_full(302, "text/plain", b"", {"Location": f"http://localhost:{port}/"})
            import northcharts_advisor_app as napp
            u = self.user or {}
            self._send(napp.page(napp.APP_PAGE, cloud=True, name=u.get("name") or ""), "text/html; charset=utf-8")
        elif parsed.path == "/advisor/app/manifest.webmanifest":
            import northcharts_advisor_app as napp
            self._send(napp.manifest(cloud=True), "application/manifest+json")
        elif parsed.path == "/advisor/app/sw.js":
            import northcharts_advisor_app as napp
            self._send_full(200, "text/javascript", napp.SW, {"Service-Worker-Allowed": "/advisor/app/"})
        elif parsed.path in ("/today", "/today/"):
            import northchart_today_page
            import northchart_ui
            self._send(northchart_ui.inject(northchart_today_page.PAGE.encode("utf-8"), "today"),
                       "text/html; charset=utf-8")
        elif parsed.path in ("/playbook", "/playbook/"):
            import northchart_playbook_page
            import northchart_ui
            self._send(northchart_ui.inject(northchart_playbook_page.PAGE.encode("utf-8"), "playbook"),
                       "text/html; charset=utf-8")
        elif parsed.path == "/api/playbook":
            fresh = (qs.get("fresh") or ["0"])[0] in ("1", "true")
            self._send(json.dumps(playbook_data(fresh=fresh), default=str).encode(), "application/json")
        elif parsed.path in ("/screener", "/screener/"):
            import northchart_screener
            import northchart_ui
            self._send(northchart_ui.inject(northchart_screener.PAGE.encode("utf-8"), "screener"),
                       "text/html; charset=utf-8")
        elif parsed.path == "/api/screener":
            import northchart_screener
            self._send(json.dumps(northchart_screener.cached_screen()).encode(), "application/json")
        elif parsed.path in ("/journal", "/journal/"):
            try:
                with open(JOURNAL_FILE, "rb") as f:
                    body = f.read()
                import northchart_ui
                body = northchart_ui.inject(body, "journal")
            except Exception:
                body = b"<h3>journal.html missing</h3>"
            self._send(body, "text/html; charset=utf-8")
        elif parsed.path == "/api/journal/queue":
            q = journal_service().queue()
            self._send(json.dumps({"count": q["count"]}).encode(), "application/json")
        elif parsed.path == "/api/journal/sheet":
            paper = (qs.get("paper") or ["0"])[0] in ("1", "true")
            self._send(json.dumps(journal_service().sheet(include_paper=paper), default=str).encode(),
                       "application/json")
        elif parsed.path == "/" or parsed.path.startswith("/index"):
            try:
                with open(DASH_FILE, "rb") as f:
                    body = f.read()
            except Exception:
                body = b"<h3>dashboard.html missing</h3>"
            import northchart_ui
            self._send(northchart_ui.inject(body, "home"), "text/html; charset=utf-8")
        else:
            wants_json = parsed.path.startswith("/api/")
            self._send_full(404, "application/json" if wants_json else "text/html; charset=utf-8",
                            b'{"ok": false, "error": "not found"}' if wants_json else NOT_FOUND_PAGE)


def safe_next(n) -> str:
    """Only same-site paths: never //host, /\\host or a scheme, so sign-in cannot bounce you elsewhere."""
    n = str(n or "")
    if not n.startswith("/") or n.startswith("//") or "\\" in n or any(ord(c) < 32 for c in n):
        return "/"
    return n


def main():
    try:
        # 0.0.0.0 so the dashboard is reachable over Tailscale / LAN.
        # The Windows Firewall rule limits inbound to the Tailscale range.
        srv = ThreadingHTTPServer(("127.0.0.1" if os.environ.get("NORTHCHART_LOCAL") == "1" else "0.0.0.0", PORT), Handler)
    except OSError as e:
        print(f"FATAL: cannot bind 0.0.0.0:{PORT} — {e}", file=sys.stderr)
        sys.exit(1)
    load_auth()
    threading.Thread(target=poller, daemon=True).start()
    if os.environ.get("NORTHCHART_LOCAL") != "1" and os.environ.get("NORTHCHART_ADVISOR_CLOUD", "1") != "0":
        try:
            global ADVISOR_HUB
            import northcharts_advisor as nadv
            ADVISOR_HUB = nadv.Hub(PORT, INTERNAL_TOKEN, accounts_service(), DATA_DIR, accounts_service().user_dir)
            ADVISOR_HUB.start()
        except Exception as e:
            print("advisor hub:", e)
    try:
        import northchart_pwa
        northchart_pwa.warm()
    except Exception:
        pass
    print(f"Northcharts (engine v{ENGINE_V}) -> http://localhost:{PORT} (and Tailscale devices)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
