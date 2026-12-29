"""
Signal Desk v5.0 - trading desk backend
-----------------------------------------------------
Serves http://localhost:8899 (dashboard.html) and a JSON API:

  /api/signal?sym=XAUUSD|BTCUSD   full state: price, MTF matrix, confluence
                                  scores, entry models, reasons, macro, news,
                                  alerts, performance analytics
  /api/ask?sym=..&q=..            rule-based copilot answers from live state
  /api/desk/brief?sym=XAUUSD      Precifarm analyst brief (plain text)
  /api/bars?sym=XAUUSD&tf=1h      candles for the page's chart (15m, 1h, 1d)
  /api/roster                     every instrument, risk governor, proof, trend trades
  /api/push/key|subscribe|test    phone and PC alerts for A+ "Take it" setups
  /api/tv_login (POST)            TradingView account session
  /tracker                        Trading OS tracker (journal, prop, capital)
  /api/tracker/*                  tracker API, see trading_tracker.py

Data: TradingView scanner (multi-timeframe technicals), Yahoo (macro complex,
15m candles, RSS news), optional Bloomberg Terminal via blpapi.
Educational tool - NOT financial advice.  Stdlib only.
"""

import base64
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
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import desk_pwa  # installable app: manifest, service worker, icons
import desk_proof  # candle replay and the "is it proven?" verdicts
import desk_push  # A+ "Take it" alerts to phone and PC (Web Push)
import desk_trend  # trend trades on paper trial

# Optional HTTP Basic auth: set SIGNALDESK_PASS (and optionally
# SIGNALDESK_USER, default "trader") to require login on every route.
# Unset = open, for localhost/Tailscale-only deployments.
AUTH_USER = os.environ.get("SIGNALDESK_USER", "trader")
AUTH_PASS = os.environ.get("SIGNALDESK_PASS")

ENGINE_V = "5.0"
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
             "candles": "YM=F", "news_sym": "^DJI", "session_filter": True,
             "rt": True, "pred_file": _pf("predictions_us30.json")},
    "NAS100": {"tv": "FOREXCOM:NAS100", "name": "NASDAQ 100", "word": "the Nasdaq",
               "cls": "index", "grp": "Indices", "dp": 1, "per_point": 1,
               "size_note": "$1 / point (CFD)", "spread_est": 1.5,
               "candles": "NQ=F", "news_sym": "^NDX", "session_filter": True,
               "rt": True, "pred_file": _pf("predictions_nas.json")},
    "USOIL": {"tv": "TVC:USOIL", "name": "WTI CRUDE", "word": "oil",
              "cls": "energy", "grp": "Energy", "dp": 2, "per_point": 1000,
              "size_note": "1 lot = 1000 bbl = $1000/pt", "spread_est": 0.03,
              "candles": "CL=F", "news_sym": "CL=F", "session_filter": True,
              "rt": True, "pred_file": _pf("predictions_oil.json")},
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
               "Pivot.M.Classic.Middle", "current_session"]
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
# Defaults are David's Trading OS limits at 0.25% a trade: 0.5% a day = 2R,
# 1.5% a week = 6R, done for the day after two losses in a row.
DAILY_STOP_R = float(os.environ.get("DESK_DAILY_STOP_R", "2"))
WEEKLY_STOP_R = float(os.environ.get("DESK_WEEKLY_STOP_R", "6"))
STOP_AFTER_LOSSES = int(os.environ.get("DESK_STOP_AFTER_LOSSES", "2"))   # 0 = off
MAX_OPEN = int(os.environ.get("DESK_MAX_OPEN", "4"))
LOSS_STREAK_TIGHTEN = int(os.environ.get("DESK_LOSS_STREAK_TIGHTEN", "2"))
# Correlated exposure: three crypto shorts are one bet, not three. Open tickets
# are capped per risk cluster (crypto, metals, indices, energy, and FX majors by
# the direction they put on the US dollar).
MAX_PER_CLUSTER = int(os.environ.get("DESK_MAX_PER_CLUSTER", "1"))
# "Take it" needs proof. 0 brings back the old behaviour (every top grade says it).
REQUIRE_PROOF = os.environ.get("DESK_REQUIRE_PROOF", "1") != "0"
FROZEN_S = 600             # a live market that has not ticked for this long is shut
GAP_S = 180                # unseen for longer than this: replay candles, do not guess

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
LEARN_FILE = os.path.join(BASE_DIR, "learn.html")      # the trading course
TRACKER_FILE = os.path.join(BASE_DIR, "tracker.html")  # Trading OS tracker page
ROUTER_FILE = os.path.join(BASE_DIR, "router.html")  # live/prop portfolio router page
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
    return {s: [p for p in t.resolved if p.get("chk") != "none"] for s, t in trackers.items()}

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


def desk_week_start(epoch=None):
    """Monday 00:00 in the desk timezone, as an epoch."""
    epoch = time.time() if epoch is None else epoch
    tz = DESK_TZ or timezone.utc
    d = datetime.fromtimestamp(epoch, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return (d - timedelta(days=d.weekday())).timestamp()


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


tv_pause = {"until": 0, "wait": 0}


def tv_refused(now=None):
    """TradingView said no (403 or 429). Stop asking: 5 minutes, then 10, 20, 40, 60."""
    tv_pause["wait"] = min(3600, tv_pause["wait"] * 2 or 300)
    tv_pause["until"] = (now or time.time()) + tv_pause["wait"]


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
    q = data["chart"]["result"][0]["indicators"]["quote"][0]
    hs, ls, cs = [], [], []
    for h, l, c in zip(q["high"], q["low"], q["close"]):
        if h is not None and l is not None and c is not None:
            hs.append(h)
            ls.append(l)
            cs.append(c)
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


APLUS = {"conf": 70, "quality": 72, "mtf": 68, "adx": 25, "ext": 2.0}


def aplus_checks(conf, aligned, regime, macro, score, direction, mtf_pct=0,
                 daily_ok=True, extension_atr=0.0, quality=0):
    """The nine checks behind an A+, in plain words: [label, passed, where it stands].
    The grade is decided by this list, so the page can never disagree with the engine."""
    adx = regime.get("adx")
    return [
        ["Clear direction", direction != "NEUTRAL", ""],
        ["Strong 1h trend", regime.get("state") == "TRENDING",
         f"ADX {adx:.0f}, needs {APLUS['adx']}" if adx is not None else "no reading"],
        ["15m, 1h and 4h agree", bool(aligned), ""],
        ["Most timeframes agree", mtf_pct >= APLUS["mtf"], f"{mtf_pct}%, needs {APLUS['mtf']}%"],
        ["Daily chart agrees", bool(daily_ok), ""],
        ["Wider markets agree", (score > 0) == (macro > 0) or abs(macro) < 0.05, ""],
        ["Strong signal", conf >= APLUS["conf"], f"{conf}, needs {APLUS['conf']}"],
        ["High setup quality", quality >= APLUS["quality"], f"{quality}, needs {APLUS['quality']}"],
        ["Price not stretched", extension_atr < APLUS["ext"],
         f"{extension_atr:.1f} hourly moves from average, limit {APLUS['ext']:.0f}"],
    ]


def grade_for(conf, aligned, regime, macro, score, direction, mtf_pct=0,
              daily_ok=True, extension_atr=0.0, quality=0):
    if direction == "NEUTRAL":
        return "-"
    agree = (score > 0) == (macro > 0) or abs(macro) < 0.05
    state = regime.get("state", "")
    if all(ok for _, ok, _ in aplus_checks(conf, aligned, regime, macro, score, direction,
                                           mtf_pct, daily_ok, extension_atr, quality)):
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
                "detail": "Composite score is inside the neutral band: no directional edge."}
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
        detail = "Bias only: " + ", ".join(blockers) if blockers else "filters blocking auto-journal"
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


feed_state = {}


def feed_guard(sym, sig, now=None, session=None):
    """Block tickets on a dead price: exchange out of session, a holiday, a stalled
    feed, or a desk that has just started and has not seen the price move yet."""
    now = time.time() if now is None else now
    px, st = sig.get("price"), feed_state.get(sym)
    if st is None:
        st = feed_state[sym] = {"px": px, "at": now, "moved": False}
    elif px != st["px"]:
        st.update(px=px, at=now, moved=True)
    why = None
    if session and session != "market" and SYMBOLS[sym].get("session_filter"):
        why = "The exchange is closed right now, so this price is not live."
    elif now - st["at"] > FROZEN_S:
        why = (f"The price has not moved for {round((now - st['at']) / 60)} minutes. "
               "Holiday, daily break or a stalled feed.")
    elif not st["moved"]:
        why = "Checking that the price is live. This takes a minute after a start."
    sig["feed"] = {"ok": why is None, "why": why}
    if why and (sig.get("desk_action") or {}).get("mode") != "CLOSED":
        sig["tradeable"] = False
        sig["desk_action"] = {"mode": "CLOSED", "title": "No live price", "detail": why}
    return why is None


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
        warn.append("Macro feed stale, macro weight reduced")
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
            warn.append("Price above EMA stack but TA negative, mixed")
        if stack < 0 and tech > 0:
            warn.append("Price below EMA stack but TA positive, mixed")
    if tech * macro < -0.03:
        warn.append("Macro and technicals disagree - reduced conviction")

    chop_mult, is_chop = tf_chop_penalty(rec15, rec60, rec240)
    if is_chop:
        score *= (1.0 - chop_mult)
        warn.append("15m/1h/4h mixed, chop filter applied")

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
            warn.append("Volume spike, check for climax / news shock")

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
            warn.append("4h flow disagrees with bias, reduced confidence")

    daily_ok = daily_bias_ok(direction, rec1d)
    if direction != "NEUTRAL" and not daily_ok:
        confidence = max(20, confidence - 9)
        score *= 0.92
        warn.append("Daily timeframe opposes intraday bias, stand down or reduce size")

    extension_atr = price_extension_atr(px, e20h, atr_h)
    if direction == "LONG" and extension_atr >= 1.6:
        confidence = max(20, confidence - int(min(14, (extension_atr - 1.2) * 8)))
        warn.append(f"Price extended {extension_atr}× ATR above 1h EMA20, late long")
    elif direction == "SHORT" and extension_atr >= 1.6:
        confidence = max(20, confidence - int(min(14, (extension_atr - 1.2) * 8)))
        warn.append(f"Price extended {extension_atr}× ATR below 1h EMA20, late short")

    matrix = build_matrix(d)
    stoch_k = d.get("Stoch.K|15")
    if stoch_k is not None and direction == "LONG" and stoch_k > 85:
        confidence = max(20, confidence - 8)
        warn.append("15m Stoch overbought, late long risk")
    elif stoch_k is not None and direction == "SHORT" and stoch_k < 15:
        confidence = max(20, confidence - 8)
        warn.append("15m Stoch oversold, late short risk")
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
    # how close this market is to A+. With no direction yet, judge the side it leans to
    lean = direction if direction != "NEUTRAL" else "LONG" if score > 0 else "SHORT"
    l_mtf, l_daily = mtf_agreement_pct(matrix, lean), daily_bias_ok(lean, rec1d)
    checks = aplus_checks(
        confidence, aligned, regime, macro, score, direction, l_mtf, l_daily, extension_atr,
        signal_quality or compute_signal_quality(
            lean, confidence, aligned, l_mtf, regime, session, macro, score, structure_s,
            extension_atr, l_daily))
    aplus = {"side": lean, "hit": sum(1 for c in checks if c[1]), "of": len(checks),
             "checks": checks}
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
        "tradeable": tradeable, "aplus": aplus,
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

    If the desk was not watching (PC asleep, restart), the missed time is replayed on
    real candles; a ticket nobody can check is voided, never guessed.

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

    def _close(self, outcome, gross, px, now, chk="live"):
        p = self.active
        p.pop("seen", None)
        p["chk"] = chk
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

    def catch_up(self, sym, now, bars, px):
        """Settle the time the desk did not see, on real candles."""
        p = self.active
        seen = p.get("seen") or p.get("filled") or p["opened"]
        i = next((k for k in range(len(bars) - 1, -1, -1) if bars[k][0] <= seen), None)
        res = None
        if i is not None:
            ref = p.get("seen_px")
            if ref is None:
                ref = p["entry"] if p["order"] == "MARKET" and seen == p["opened"] else None
            # futures against spot: the gap between them now, or when last seen
            basis = bars[i][4] - ref if ref is not None else bars[-1][4] - px
            res = desk_proof.replay(p, bars, basis, start=seen, expiry=EXPIRY_S,
                                    pending_ttl=PENDING_TTL_S, bank=SCALE_OUT)
        if res is None:
            if p["state"] == "pending":
                return self._cancel(sym, "desk was offline", now)
            closed = self._close("VOID", 0.0, px, now, chk="none")
            closed["r"] = 0.0
            self.save()
            push_alert(sym, "TICKET", f"#{closed['id']} voided: desk was offline and no "
                                      "candles cover the gap")
            return
        if res["state"] == "cancelled":
            return self._cancel(sym, "not filled in time", now)
        p.update(mfe_r=res["mfe_r"], mae_r=res["mae_r"])
        if res.get("filled"):
            p["filled"] = res["filled"]
        if res["state"] == "closed":
            closed = self._close(res["outcome"], res["gross"],
                                 round(res["px"], SYMBOLS[sym]["dp"]), res["at"],
                                 chk="candles")
            push_alert(sym, "TICKET", f"#{closed['id']} {closed['dir']} closed "
                                      f"{closed['outcome']} {closed['r']:+.2f}R net while "
                                      "the desk was offline (from candles)")
            return
        p["state"] = res["state"]
        if res.get("tp1_ts"):
            p["tp1_ts"] = res["tp1_ts"]
        self.save()

    def recheck_old(self, bars, dp=5):
        """Once: re-score tickets booked before v5 on real candles. The first booking is
        kept in the ticket and the untouched file is saved beside this one."""
        todo = [p for p in self.resolved if "chk" not in p]
        if not todo:
            return 0
        bak = self.path + ".before-check"
        if os.path.exists(self.path) and not os.path.exists(bak):
            with open(self.path, "rb") as a, open(bak, "wb") as b:
                b.write(a.read())
        for p in todo:
            res = desk_proof.recheck(p, bars, EXPIRY_S)
            p["booked"] = {k: p.get(k) for k in ("outcome", "gross_r", "r", "exit", "closed")}
            if res is None:
                p["chk"] = "none"
                continue
            void = res["outcome"] == "VOID"
            p.update(chk="candles", outcome=res["outcome"], gross_r=round(res["gross"], 2),
                     r=0.0 if void else round(res["gross"] - self._cost_r(p["sl_dist"]), 2),
                     exit=round(res["px"], dp), closed=int(res["at"]),
                     mfe_r=res.get("mfe_r", 0.0), mae_r=res.get("mae_r", 0.0),
                     dur_min=round((res["at"] - (res.get("filled") or p["opened"])) / 60))
        self.save()
        return len(todo)

    def update(self, sym, sig, now=None, bars=None):
        """`bars()` fetches 5m candles; it is only called after a gap."""
        if sig.get("status") != "ok":
            return
        px, now = sig["price"], (time.time() if now is None else now)
        d = sig["direction"]
        if self.active and bars is not None:
            last = self.active.get("seen") or self.active.get("filled") or self.active["opened"]
            if now - last > GAP_S:
                try:
                    got = bars()
                except Exception:
                    got = None
                if got is None and now - last < 24 * 3600:
                    return                       # no candles right now: try again next poll
                self.catch_up(sym, now, got or [], px)
        if self.active:
            stale = now - (self.active.get("seen") or 0) > 60
            self.active.update(seen=int(now), seen_px=px)
            if stale:
                self.save()
        if not (sig.get("feed") or {"ok": True})["ok"]:
            return                               # a dead price can fill or stop nothing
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
                           "sl_dist": sig["sl_dist"], "px0": px, "seen": int(now),
                           "seen_px": px,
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
        # tickets too old to check on candles were often booked at stale prices: leave them out
        resolved = [p for p in self.resolved if desk_proof.counted(p)]
        rs = [p["r"] for p in resolved]
        wins = [r for r in rs if r > 0.05]
        losses = [r for r in rs if r < -0.05]
        cum, curve, peak, max_dd = 0.0, [], 0.0, 0.0
        for p in resolved:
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
        for p in resolved:
            day = desk_day(p.get("closed", p["opened"]))
            daily[day] = round(daily.get(day, 0) + p["r"], 2)
        outcomes = {}
        for p in resolved:
            outcomes[p["outcome"]] = outcomes.get(p["outcome"], 0) + 1
        by_dir = {}
        for side in ("LONG", "SHORT"):
            sub = [p["r"] for p in resolved if p["dir"] == side]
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
        mfe = [p["mfe_r"] for p in resolved if "mfe_r" in p]
        mae = [p["mae_r"] for p in resolved if "mae_r" in p]
        return {"n": len(rs), "wins": len(wins), "losses": len(losses),
                "win_rate": wr, "total_r": round(sum(rs), 2),
                "avg_r": round(statistics.mean(rs), 2) if rs else None,
                "profit_factor": pf, "sharpe": sharpe, "sortino": sortino,
                "expectancy": round(statistics.mean(rs), 2) if rs else None,
                "max_dd": round(max_dd, 2) if rs else None,
                "avg_hold": round(statistics.mean(
                    [p["dur_min"] for p in resolved]), 0) if rs else None,
                "streak_w": streak_w, "streak_l": streak_l,
                "kelly": kelly, "avg_win": avg_w, "avg_loss": avg_l,
                "cost_r": round(sum(p.get("cost_r", 0) for p in resolved), 2),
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
pusher = desk_push.Pusher(DATA_DIR)
trend_book = desk_trend.TrendBook(_pf("trend_book.json"),
                                  {s: c["spread_est"] for s, c in SYMBOLS.items()},
                                  {s: c["cls"] for s, c in SYMBOLS.items()})
trend_state = {"hour": {}, "rows": [], "proof": desk_proof.verdict([])}
proof_state = {}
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
    now = time.time() if now is None else now
    today = desk_day(now)
    done = [p for t in trackers.values() for p in t.resolved if p.get("outcome") != "VOID"]
    closed = sorted((p for p in done
                     if now - p.get("closed", p["opened"]) < 36 * 3600
                     and desk_day(p.get("closed", p["opened"])) == today),
                    key=lambda p: p.get("closed", p["opened"]))
    day_r = round(sum(p["r"] for p in closed), 2)
    week = desk_week_start(now)
    week_r = round(sum(p["r"] for p in done if p.get("closed", p["opened"]) >= week), 2)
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
    why = None
    if day_r <= -DAILY_STOP_R:
        why = f"Daily stop hit: {day_r:+.2f}R against a -{DAILY_STOP_R:g}R limit. Done until tomorrow."
    elif week_r <= -WEEKLY_STOP_R:
        why = f"Weekly stop hit: {week_r:+.2f}R against a -{WEEKLY_STOP_R:g}R limit. Done until Monday."
    elif STOP_AFTER_LOSSES and streak >= STOP_AFTER_LOSSES:
        why = f"{streak} losses in a row today. Done until tomorrow."
    halted = why is not None
    tight = streak >= LOSS_STREAK_TIGHTEN
    return {"day": today, "day_r": day_r, "trades_today": len(closed),
            "daily_stop_r": DAILY_STOP_R, "week_r": week_r,
            "weekly_stop_r": WEEKLY_STOP_R, "halt_why": why,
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
            "mode": "HALT", "title": "Desk stopped",
            "detail": gov["halt_why"]}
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
            return act.get("detail", "Wait: no edge in the neutral band.")
        if not sig["tradeable"]:
            return (f"Yes, wait. {act.get('detail', 'Filters blocking a live ticket.')} "
                    f"MTF agreement {sig.get('mtf_agreement', 0)}%.")
        g = sig["grade"]
        if act.get("mode") == "PAPER":
            return "Paper only. " + act.get("detail", "")
        return (f"Desk says {act.get('mode', 'PREPARE')}: grade {g}, {conf}% confidence, "
                f"{sig['regime']['state']}. "
                + ("Actionable with risk-engine sizing."
                   if g in ("A+", "A", "B") else "Low grade, waiting costs nothing."))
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
        return (f"Desk pick: {c['name']} {d}: entry {c['entry']}, stop {c['sl']}, "
                f"TP2 {c['tp2']} (RR 1:{c.get('rr', TP_R[1])}, {c['prob']}% est). {c.get('note', '')}")
    if "risk" in ql or "size" in ql:
        return (f"Use the risk engine: {conf}% confidence, stop distance {sig.get('sl_dist')}, "
                f"grade {sig['grade']}. Journal {'ON' if sig.get('tradeable') else 'PAUSED'}: "
                f"{(sig.get('desk_action') or {}).get('detail', '')}")
    # default: summary
    act = (sig.get("desk_action") or {}).get("mode", "")
    return (f"{sig['sym_name']}: {sig['price']} ({sig['change_pct']:+.2f}%). "
            f"Bias {d} {conf}%, grade {sig['grade']}, desk {act}. "
            f"MTF {sig.get('mtf_agreement', 0)}% aligned. "
            f"Regime {sig['regime']['state']}, {sig['session']['name']}. "
            f"Macro {sig['macro_score']:+.2f}. Evidence: {evidence()}.")


# ---------------------------------------------------------------- loop

CHART_TF = {"15m": ("15m", "5d", 180), "1h": ("1h", "60d", 300), "1d": ("1d", "1y", 3600)}
chart_cache, chart_locks = {}, {(s, tf): threading.Lock() for s in SYMBOLS for tf in CHART_TF}


def chart_bars(sym, tf, now=None):
    """Candles for the page's own chart, moved onto the broker's price scale. Yahoo is
    asked at most once per market and timeframe every few minutes."""
    now = time.time() if now is None else now
    interval, rng, ttl = CHART_TF[tf]
    with chart_locks[(sym, tf)]:            # one download per market, others don't wait
        at, bars = chart_cache.get((sym, tf), (0, None))
        if bars is None or now - at > ttl:
            try:
                bars = desk_proof.fetch_bars(SYMBOLS[sym]["candles"], interval, rng)
                at = now
            except Exception:
                if bars is None:
                    raise
                at = now - ttl + 30             # keep the old candles, ask again in 30 s
            chart_cache[(sym, tf)] = (at, bars)
    with state_lock:
        px = (latest.get(sym) or {}).get("price")
    off = px - bars[-1][4] if px and bars else 0.0
    if bars and abs(off) > 0.03 * bars[-1][4]:
        off = 0.0
    dp = SYMBOLS[sym]["dp"]
    return {"sym": sym, "tf": tf, "dp": dp,
            "bars": [[int(b[0])] + [round(x + off, dp) for x in b[1:5]] for b in bars]}


def refresh_trend(sym, now=None):
    """Once an hour per market, just after the candle closes."""
    now = time.time() if now is None else now
    hour = int(now // 3600)
    if sym not in desk_trend.MARKETS or now % 3600 < 45 or trend_state["hour"].get(sym) == hour:
        return
    bars = desk_proof.fetch_bars(SYMBOLS[sym]["candles"], "1h", "1y")
    trend_state["hour"][sym] = hour
    with state_lock:
        px = (latest.get(sym) or {}).get("price")
    events = trend_book.step(sym, bars, now)
    trend_book.set_spot(sym, px)
    for kind, p in events:
        off = (trend_book.view.get(sym) or {}).get("off", 0.0)
        pusher.announce(desk_push.trend_alert(kind, sym, p, off, SYMBOLS[sym]["dp"]))


def closed_tickets():
    """Every closed desk ticket, oldest first, with the checked and the first result."""
    out = []
    for s, t in trackers.items():
        for p in list(t.resolved):
            out.append({"sym": s, "id": p.get("id"), "dir": p.get("dir"),
                        "grade": p.get("grade"), "opened": p.get("opened"),
                        "closed": p.get("closed"), "entry": p.get("entry"),
                        "exit": p.get("exit"), "outcome": p.get("outcome"), "r": p.get("r"),
                        "ok": desk_proof.counted(p),
                        "booked": (p.get("booked") or p).get("r"), "dp": SYMBOLS[s]["dp"]})
    return sorted(out, key=lambda p: p["closed"] or 0)


def refresh_proof():
    """Verdicts and trend rows for the page and for the "Take it" gate."""
    with state_lock:
        spot = {s: (latest.get(s) or {}).get("price") for s in desk_trend.MARKETS}
    groups = desk_proof.desk_groups(trackers)
    rows = trend_book.rows(spot)
    for r in rows:
        r.update(dp=SYMBOLS[r["sym"]]["dp"], per_point=SYMBOLS[r["sym"]]["per_point"],
                 grp=SYMBOLS[r["sym"]]["grp"])
    trend_state.update(rows=rows, proof=desk_proof.verdict([p["r"] for p in trend_book.closed]))
    proof_state.clear()
    proof_state.update(groups)


def poller():
    n = 0
    while True:
        try:
            todo = [s for s, t in trackers.items()
                    if any("chk" not in p for p in t.resolved)]
            if todo:                                 # one market per poll, in turn
                old = todo[n % len(todo)]
                trackers[old].recheck_old(desk_proof.fetch_bars(SYMBOLS[old]["candles"]),
                                          SYMBOLS[old]["dp"])
        except Exception as e:
            print(f"recheck: {e}", file=sys.stderr)
        try:
            refresh_proof()
        except Exception as e:
            print(f"proof: {e}", file=sys.stderr)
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
                if time.time() < tv_pause["until"]:
                    raise RuntimeError("TradingView refused; waiting")
                try:
                    raw = fetch_tv(SYMBOLS[sym]["tv"])
                    tv_pause["wait"] = 0
                except urllib.error.HTTPError as e:
                    if e.code in (403, 429):
                        tv_refused()
                    raise
                sig = build_signal(sym, raw)
                gov = desk_governor()
                if sig.get("price"):
                    feed_guard(sym, sig, session=raw.get("current_session"))
                apply_governor(sym, sig, gov)
                if REQUIRE_PROOF:
                    desk_proof.apply_proof(sig, proof_state)
                if sig.get("price"):
                    price_history[sym].append([int(time.time()), sig["price"]])
                    trackers[sym].update(
                        sym, sig, bars=lambda s=sym: desk_proof.fetch_bars(
                            SYMBOLS[s]["candles"], "5m", "5d"))
                    detect_alerts(sym, sig)
                    try:
                        pusher.check(sym, sig)
                    except Exception:
                        pass
                    sig["alerts"] = list(alerts[sym])
                sig["history"] = list(price_history[sym])
                sig["perf"] = trackers[sym].perf()
                sig["governor"] = desk_governor()
                with state_lock:
                    latest[sym] = sig
                    governor_state.update(sig["governor"])
                try:
                    refresh_trend(sym)
                except Exception as e:
                    trend_state["error"] = str(e)
                rmod = _router_module()
                if rmod is not None:
                    rmod.on_signal(sym, sig)
            except Exception as e:
                gov = desk_governor()
                with state_lock:
                    latest[sym] = {"status": "error", "error": str(e), "governor": gov,
                                   "paused_until": int(tv_pause["until"]) if time.time() < tv_pause["until"] else None,
                                   "ts": time.strftime("%H:%M:%S"),
                                   "history": list(price_history[sym])}
        n += 1
        time.sleep(POLL_SECONDS)


# ---------------------------------------------------------------- http

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _auth_creds(self):
        user = os.environ.get("SIGNALDESK_USER") or AUTH_USER
        passwd = os.environ.get("SIGNALDESK_PASS")
        if passwd is None:
            passwd = AUTH_PASS
        return user, passwd

    def _authorized(self):
        user, passwd = self._auth_creds()
        if not passwd:
            return True
        h = self.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                u, _, p = base64.b64decode(h[6:]).decode().partition(":")
                return (hmac.compare_digest(u.encode(), user.encode())
                        & hmac.compare_digest(p.encode(), passwd.encode()))
            except Exception:
                return False
        return False

    def _deny(self):
        body = (b"<html><body><h3>Signal Desk</h3>"
                b"<p>Login required. User: <b>trader</b> (unless you changed "
                b"SIGNALDESK_USER). Cancel and retry if the password failed."
                b"</p></body></html>")
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Signal Desk"')
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send(self, body, ctype):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_full(self, status, ctype, body, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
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

    def do_POST(self):
        if not self._authorized():
            return self._deny()
        parsed = urllib.parse.urlparse(self.path)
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
        if parsed.path.startswith("/api/push/"):
            ln = int(self.headers.get("Content-Length", 0) or 0)
            if ln > 8192:
                return self._send_full(413, "application/json",
                                       b'{"ok": false, "error": "body too large"}')
            try:
                body = json.loads(self.rfile.read(ln) or b"{}")
            except Exception:
                body = {}
            return self._push("POST", parsed.path, body if isinstance(body, dict) else {})
        if self.path != "/api/tv_login":
            self.send_response(404)
            self.end_headers()
            return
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

    def _push(self, method, path, body):
        """Phone and PC alerts for A+ "Take it" setups (desk_push)."""
        try:
            if method == "GET" and path == "/api/push/key":
                ep = (urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                      .get("endpoint") or [""])[0]
                out = dict(pusher.status(ep), ok=True, key=pusher.public_key())
            elif method == "POST" and path == "/api/push/subscribe":
                n = pusher.subscribe(body.get("subscription"), body.get("label", ""))
                out = {"ok": True, "devices": n}
            elif method == "POST" and path == "/api/push/unsubscribe":
                out = {"ok": True, "devices": pusher.unsubscribe(body.get("endpoint", ""))}
            elif method == "POST" and path == "/api/push/test":
                sent = pusher.send_all(desk_push.test_alert(), only=body.get("endpoint") or None)
                out = {"ok": sent > 0, "sent": sent,
                       "error": None if sent else "the push service did not accept the alert"}
            else:
                return self._send_full(404, "application/json", b'{"ok": false}')
        except ValueError as e:
            out = {"ok": False, "error": str(e)}
        self._send(json.dumps(out).encode(), "application/json")

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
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
        # App install files (manifest, service worker, icons) carry no data, so they skip the
        # password; phones and browsers fetch them without credentials when installing.
        _app = desk_pwa.asset(parsed.path)
        if _app:
            ctype, body = _app
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache" if parsed.path == "/sw.js" else "public, max-age=86400")
            self.end_headers()
            self.wfile.write(body)
            return
        if not self._authorized():
            return self._deny()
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
            ans = copilot_answer(sym, q)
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
            with state_lock:
                rows = []
                for s, c in SYMBOLS.items():
                    st = latest.get(s) or {}
                    rows.append({
                        "sym": s, "grp": c.get("grp"), "name": c.get("name"),
                        "status": st.get("status", "starting"),
                        "direction": st.get("direction"),
                        "price": st.get("price"),
                        "change_pct": st.get("change_pct"),
                        "grade": st.get("grade"),
                        "confidence": st.get("confidence"),
                        "tradeable": st.get("tradeable"),
                        "mode": (st.get("desk_action") or {}).get("mode"),
                        # entry and exit for the setups card (already computed, no extra feed calls)
                        "levels": st.get("levels"),
                        "rr": max([m.get("rr") or 0 for m in (st.get("models") or [])] or [None]) if st.get("models") else None,
                        "quality": st.get("signal_quality"),
                        "dp": c.get("dp"),
                        "aligned": st.get("aligned"),
                        "aplus": st.get("aplus"),
                        "liq": (st.get("session") or {}).get("liq"),
                    })
                gov = dict(governor_state)
            self._send(json.dumps({"ts": time.strftime("%H:%M:%S"),
                                   "symbols": rows, "governor": gov,
                                   "proof": {"desk": dict(proof_state),
                                             "trend": trend_state["proof"],
                                             "test": desk_proof.TWO_YEAR_TEST,
                                             "need": desk_proof.PROVEN_TRADES,
                                             "since": trend_book.started},
                                   "trend": trend_state["rows"]}).encode(),
                       "application/json")
        elif parsed.path == "/api/bars":
            q = urllib.parse.parse_qs(parsed.query)
            sym, tf = q.get("sym", ["XAUUSD"])[0], q.get("tf", ["1h"])[0]
            if sym not in SYMBOLS or tf not in CHART_TF:
                self._send_full(400, "application/json", b'{"error": "unknown market or timeframe"}')
                return
            try:
                body = chart_bars(sym, tf)
            except Exception as e:
                body = {"sym": sym, "tf": tf, "bars": [], "error": str(e)}
            self._send(json.dumps(body, separators=(",", ":")).encode(), "application/json")
        elif parsed.path == "/api/record":
            self._send(json.dumps({"desk": closed_tickets()}).encode(), "application/json")
        elif parsed.path in ("/learn", "/learn/"):
            try:
                with open(LEARN_FILE, "rb") as f:
                    body = f.read()
            except OSError:
                body = b"<h3>learn.html missing</h3>"
            self._send(body, "text/html; charset=utf-8")
        elif parsed.path.startswith("/api/push/"):
            self._push("GET", parsed.path, {})
        elif parsed.path.startswith("/api/tracker/"):
            self._tracker("GET", parsed)
        elif parsed.path.startswith("/api/router/"):
            self._router("GET", parsed)
        elif parsed.path in ("/router", "/router/"):
            try:
                with open(ROUTER_FILE, "rb") as f:
                    body = f.read()
            except Exception:
                body = b"<h3>router.html missing</h3>"
            self._send(body, "text/html; charset=utf-8")
        elif parsed.path in ("/tracker", "/tracker/"):
            try:
                with open(TRACKER_FILE, "rb") as f:
                    body = f.read()
            except Exception:
                body = b"<h3>tracker.html missing</h3>"
            self._send(body, "text/html; charset=utf-8")
        elif parsed.path == "/" or parsed.path.startswith("/index"):
            try:
                with open(DASH_FILE, "rb") as f:
                    body = f.read()
            except Exception:
                body = b"<h3>dashboard.html missing</h3>"
            self._send(body, "text/html; charset=utf-8")
        else:
            self.send_response(404)
            self.end_headers()


def main():
    try:
        # 0.0.0.0 so the dashboard is reachable over Tailscale / LAN.
        # The Windows Firewall rule limits inbound to the Tailscale range.
        srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    except OSError as e:
        print(f"FATAL: cannot bind 0.0.0.0:{PORT} — {e}", file=sys.stderr)
        sys.exit(1)
    load_auth()
    threading.Thread(target=poller, daemon=True).start()
    print(f"Signal Desk v{ENGINE_V} -> http://localhost:{PORT} (and Tailscale devices)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
