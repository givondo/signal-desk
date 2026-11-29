"""Northcharts Advisor: an always-on trading advisor that runs on your own computer.

It works like a teammate rather than a chat window:

* **Routines** run on a schedule (morning brief, London and New York open checks,
  evening review, weekly review, stock ideas) and land in the Advisor inbox.
* **Watches** fire when something you care about happens: a price level, a desk
  call changing, an A-grade setup, a regime change, a journal backlog.
* **Proposals** are sized trade ideas for each of your accounts. You approve or
  dismiss them; an approved proposal is watched until its entry or its stop.
  The Advisor never places orders: you place them by hand.
* **Memory** holds your rules and notes, read before every brief and proposal.
* **Brain**: Claude Code on this computer (your Claude subscription) writes the
  briefs. If it is missing or signed out, the desk's rules engine writes them.
* **Channels**: the inbox in the app, Windows notifications, Telegram, and
  Gmail drafts (drafts only, never sent).

Run it with ``python northcharts_advisor.py``. The desk server serves the
Advisor page at /advisor and reads the same files under DATA_DIR/advisor/.
Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VERSION = "1.0"
GRADES = ["A+", "A", "B", "C"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAYS = [0, 1, 2, 3, 4]

ROUTINES = {
    "morning": {"name": "Morning brief", "time": "08:30", "days": WEEKDAYS,
                "about": "Regime, the best setups, your risk room and what to watch today"},
    "london": {"name": "London open check", "time": "10:45", "days": WEEKDAYS,
               "about": "Fresh calls after the London open, with sized proposals"},
    "newyork": {"name": "New York open check", "time": "16:15", "days": WEEKDAYS,
                "about": "The overlap you trade: calls, proposals and what changed since London"},
    "evening": {"name": "Evening review", "time": "21:30", "days": WEEKDAYS,
                "about": "Today's trades, rule breaks and the review queue"},
    "weekly": {"name": "Weekly review", "time": "18:00", "days": [6],
               "about": "The week in R, what worked, and next week's plan"},
    "stocks": {"name": "Stock ideas", "time": "10:00", "days": [5],
               "about": "The screener's strongest US stocks, ETFs, gold and crypto"},
}

WATCH_TYPES = {
    "price_above": "Price rises above",
    "price_below": "Price falls below",
    "call_change": "Desk call changes",
    "grade": "A setup appears",
    "regime": "Gold regime changes",
    "journal": "Trades waiting for review",
    "risk": "Risk room changes",
}

DEFAULT_RULES = [
    "Risk 0.25% per trade, 0.5% a day and 1.5% a week. Stop for the day after two losses in a row.",
    "Five 25K prop accounts: two FundingPips, one each at FTMO, FundedNext and Hola Prime. Same ideas, one combined position.",
    "Trade with the gold regime. A trade against every horizon needs an A+ grade and half size.",
    "Halve size when volatility is in the top fifth of the past year.",
    "Main window: the London and New York overlap, Nairobi afternoon.",
    "No automatic execution. Every order is placed by hand after review.",
]

GENERIC_RULES = [
    "Risk 0.25% to 0.5% of the account per trade, and stop for the day after two losses in a row.",
    "Trade with the gold regime. A trade against every horizon needs an A+ grade and half size.",
    "Halve size when volatility is in the top fifth of the past year.",
    "No automatic execution. Every order is placed by hand after review.",
]

DEFAULT_CONFIG = {
    "profile": {"name": "", "owner": True},
    "memory": {"rules": DEFAULT_RULES, "notes": ""},
    "routines": {k: {"on": True, "time": v["time"], "days": list(v["days"])} for k, v in ROUTINES.items()},
    "watches": [
        {"id": "w-grade", "type": "grade", "grade": "A", "on": True},
        {"id": "w-gold", "type": "call_change", "sym": "XAUUSD", "on": True},
        {"id": "w-regime", "type": "regime", "on": True},
        {"id": "w-risk", "type": "risk", "on": True},
    ],
    "proposals": {"on": True, "min_grade": "B", "valid_hours": 3},
    "channels": {"windows": True, "telegram": {"on": False, "chat_id": ""},
                 "email": {"on": False, "address": "", "briefs_only": True}},
    "brain": {"use_claude": True, "claude_path": ""},
    "phone": {"on": False, "pin": ""},
    "app_port": 8897,
}


# ------------------------------------------------------------------ files
_ctx = threading.local()


def data_dir() -> str:
    """This user's Advisor folder. The desk server points each request and each scheduled run at the
    right user with user_root(); the PC service uses DATA_DIR."""
    base = getattr(_ctx, "base", None) or os.environ.get("DATA_DIR", BASE_DIR)
    d = os.path.join(base, "advisor")
    os.makedirs(d, exist_ok=True)
    return d


class user_root:
    """with user_root(path): every Advisor file call inside reads and writes that user's folder."""

    def __init__(self, base):
        self.base = base

    def __enter__(self):
        self.prev = getattr(_ctx, "base", None)
        _ctx.base = self.base
        return self

    def __exit__(self, *a):
        _ctx.base = self.prev


def _p(name):
    return os.path.join(data_dir(), name)


_lock = threading.Lock()


def _read_json(name, default):
    try:
        with open(_p(name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(name, obj):
    tmp = _p(name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
    os.replace(tmp, _p(name))


def _append_jsonl(name, obj):
    with _lock, open(_p(name), "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _read_jsonl(name, limit=400):
    try:
        with open(_p(name), encoding="utf-8") as f:
            lines = f.readlines()[-limit:]
    except Exception:
        return []
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return out


def _merge(base, over):
    if not isinstance(base, dict) or not isinstance(over, dict):
        return over if over is not None else base
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(base.get(k), v) if isinstance(base.get(k), dict) else v
    return out


def load_config():
    cfg = _merge(json.loads(json.dumps(DEFAULT_CONFIG)), _read_json("config.json", {}))
    for k, v in ROUTINES.items():                      # new routines appear switched on
        cfg["routines"].setdefault(k, {"on": True, "time": v["time"], "days": list(v["days"])})
    return cfg


def ensure_started(name="", owner=True):
    """First visit: write this user's settings (members get general rules, not the owner's) and a welcome."""
    if os.path.exists(_p("config.json")):
        cfg = load_config()
        if name and cfg.get("profile", {}).get("name") != name:
            cfg.setdefault("profile", {})["name"] = name
            save_config(cfg)
        return False
    cfg = load_config()
    cfg["profile"] = {"name": name or "", "owner": bool(owner)}
    if not owner:
        cfg["memory"]["rules"] = list(GENERIC_RULES)
    save_config(cfg)
    first = (name or "").split(" ")[0]
    _append_jsonl("inbox.jsonl", {"id": uuid.uuid4().hex[:12], "ts": time.time(), "kind": "note",
                                  "title": "Your Advisor is on",
                                  "body": ("Hello " + first + ". " if first else "") +
                                  "I watch the markets for you all day: briefs before each session, alerts when "
                                  "something you care about moves, and sized ideas you approve. Ask me anything. "
                                  "I never place orders.", "data": {}})
    return True


def save_config(cfg):
    _write_json("config.json", cfg)


def load_secrets():
    return _read_json("secrets.json", {})


def save_secrets(sec):
    _write_json("secrets.json", sec)


def load_state():
    return _read_json("state.json", {})


def inbox(limit=200):
    """Inbox items newest first, with your decisions merged in."""
    items = _read_jsonl("inbox.jsonl", 600)
    dec = _read_json("decisions.json", {})
    now = time.time()
    out = []
    for it in reversed(items):
        d = dec.get(it.get("id"), {})
        it["status"] = d.get("status", "new")
        it["read"] = bool(d.get("read")) or it["status"] in ("approved", "dismissed")
        if it.get("kind") == "proposal" and it["status"] == "new" and it.get("expires") and it["expires"] < now:
            it["status"] = "expired"
        out.append(it)
    return out[:limit]


def record_exchange(question, answer, by="desk", source="site"):
    """A question asked on the site and its answer, kept in the Advisor's thread so the app, the phone and
    Telegram share one conversation. Both are marked read: you have already seen them."""
    q = clean(str(question or "")).strip()[:2000]
    a = plain(str(answer or "")).strip()[:6000]
    if not q or not a:
        raise ValueError("question and answer are both needed")
    now = time.time()
    you = {"id": uuid.uuid4().hex[:12], "ts": now, "kind": "you", "title": "", "body": q,
           "data": {"source": str(source or "site")[:20]}}
    rep = {"id": uuid.uuid4().hex[:12], "ts": now + 0.001, "kind": "reply", "title": "", "body": a,
           "data": {"by": by if by in ("claude", "desk", "rules") else "desk", "source": "site"}}
    _append_jsonl("inbox.jsonl", you)
    _append_jsonl("inbox.jsonl", rep)
    decide(you["id"], "read")
    decide(rep["id"], "read")
    return {"ids": [you["id"], rep["id"]]}


def decide(item_id, status):
    if status not in ("approved", "dismissed", "read", "new"):
        raise ValueError("unknown status")
    with _lock:
        dec = _read_json("decisions.json", {})
        cur = dec.get(item_id, {})
        if status == "read":
            cur["read"] = True
        else:
            cur.update({"status": status, "read": True, "ts": time.time()})
        dec[item_id] = cur
        _write_json("decisions.json", dec)
    return cur


def mark_all_read():
    with _lock:
        dec = _read_json("decisions.json", {})
        for it in _read_jsonl("inbox.jsonl", 600):
            dec.setdefault(it["id"], {})["read"] = True
        _write_json("decisions.json", dec)


def queue_command(cmd, **kw):
    c = {"id": uuid.uuid4().hex[:10], "cmd": cmd, "ts": time.time(), **kw}
    _append_jsonl("commands.jsonl", c)
    return c


def status():
    st = load_state()
    hb = st.get("heartbeat") or 0
    return {"running": time.time() - hb < 120, "heartbeat": hb, "brain": st.get("brain", "rules"),
            "brain_note": st.get("brain_note", ""), "last_runs": st.get("last_runs", {}),
            "version": st.get("version", VERSION), "next": st.get("next", [])}


# ------------------------------------------------------------------ text helpers
def clean(text: str) -> str:
    """House style: no em or en dashes."""
    text = (text or "").replace(" — ", ", ").replace(" – ", ", ").replace("—", ", ").replace("–", "-")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def plain(text: str) -> str:
    """Chat text, not markdown: no bold marks, headings or italics."""
    text = re.sub(r"^#{1,6}\s*", "", text or "", flags=re.M)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"(?<![\w*])_(.+?)_(?![\w*])", r"\1", text)
    text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.M)
    text = "\n".join(ln for ln in text.split("\n") if not re.search(r"not personali[sz]ed advice|^Research (only|from the desk)", ln.strip(), re.I))
    return clean(text)


def condense_desk(text: str) -> str:
    """The desk team's report, cut to what a chat needs: the call, the risk view and what would change it."""
    keep = []
    for para in plain(text).split("\n\n"):
        head = para.strip().split("\n")[0]
        if not para.strip():
            continue
        if "MTF" in para and "Bias" in para:                 # the raw statistics line
            continue
        if head.lower().startswith("what the specialists found"):
            continue
        keep.append(para.strip())
    return "\n\n".join(keep)


def fmt(x, dp=2):
    try:
        return f"{float(x):,.{dp}f}"
    except Exception:
        return str(x)


def side_word(d):
    return {"LONG": "Long", "SHORT": "Short"}.get(d, "Wait")


def grade_ok(g, min_g):
    if g not in GRADES:
        return False
    return GRADES.index(g) <= GRADES.index(min_g if min_g in GRADES else "B")


# ------------------------------------------------------------------ scheduling
def due_routines(cfg, state, now: datetime):
    """Routines whose time has come today and that have not run today.
    A routine missed while the PC was off runs if it is less than three hours late."""
    out = []
    last = state.get("last_runs", {})
    for key, r in cfg["routines"].items():
        if key not in ROUTINES or not r.get("on"):
            continue
        if now.weekday() not in r.get("days", []):
            continue
        try:
            hh, mm = [int(x) for x in str(r.get("time", "")).split(":")]
        except Exception:
            continue
        at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if at <= now < at + timedelta(hours=3) and str(last.get(key, ""))[:10] != now.strftime("%Y-%m-%d"):
            out.append(key)
    return out


def next_runs(cfg, now: datetime, n=4):
    out = []
    for key, r in cfg["routines"].items():
        if key not in ROUTINES or not r.get("on"):
            continue
        try:
            hh, mm = [int(x) for x in str(r.get("time", "")).split(":")]
        except Exception:
            continue
        for d in range(8):
            day = now + timedelta(days=d)
            at = day.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if at > now and day.weekday() in r.get("days", []):
                out.append({"routine": key, "name": ROUTINES[key]["name"], "at": at.strftime("%a %H:%M"),
                            "ts": at.timestamp()})
                break
    return sorted(out, key=lambda x: x["ts"])[:n]


# ------------------------------------------------------------------ desk access
class Desk:
    """Reads the local desk server's API."""

    def __init__(self, base=None, headers=None):
        self.base = base or f"http://127.0.0.1:{os.environ.get('PORT', '8899')}"
        self.headers = headers or {}

    def get(self, path, timeout=45):
        req = urllib.request.Request(self.base + path, headers=self.headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def safe(self, path, default=None, timeout=45):
        try:
            return self.get(path, timeout)
        except Exception:
            return default

    def up(self):
        try:
            with socket.create_connection(("127.0.0.1", int(os.environ.get("PORT", "8899"))), 2):
                return True
        except OSError:
            return False


def gather(desk: Desk, kind: str):
    """The facts a routine needs, trimmed to what a brief uses."""
    roster = desk.safe("/api/roster", {}) or {}
    syms = roster.get("symbols") or []
    pb = desk.safe("/api/playbook", {}) or {}
    q = (desk.safe("/api/journal/queue", {}) or {}).get("count", 0)
    live = [s for s in syms if s.get("direction") in ("LONG", "SHORT") and s.get("status") == "ok"]
    live.sort(key=lambda s: (GRADES.index(s["grade"]) if s.get("grade") in GRADES else 9, -(s.get("confidence") or 0)))
    focus = ["XAUUSD"] + [s["sym"] for s in live[:4] if s["sym"] != "XAUUSD"]
    signals = {}
    for sym in focus:
        sg = desk.safe("/api/signal?sym=" + urllib.parse.quote(sym), None)
        if sg and sg.get("status") == "ok":
            signals[sym] = {k: sg.get(k) for k in ("sym", "price", "direction", "grade", "confidence", "tradeable",
                                                   "levels", "sl_dist", "per_point", "size_note", "warnings",
                                                   "regime", "session", "desk_action", "reasons", "dp", "change_pct")}
    rr = pb.get("risk_room") or {}
    facts = {
        "when": datetime.now().strftime("%A %d %B %Y, %H:%M"),
        "roster": [{k: s.get(k) for k in ("sym", "direction", "grade", "confidence", "price", "mode", "tradeable")}
                   for s in syms],
        "signals": signals,
        "regime": pb.get("regime") or {},
        "risk_room": {"trading": rr.get("trading"), "stopped": rr.get("stopped"),
                      "combined_risk_usd": rr.get("combined_risk_usd"), "risk_pct": rr.get("risk_pct"),
                      "accounts": [{k: a.get(k) for k in ("id", "name", "firm", "phase", "headroom", "trades_left",
                                                          "risk_per_trade_usd", "binding")}
                                   for a in rr.get("accounts") or []]},
        "edge": pb.get("edge") or {},
        "journal_queue": q,
    }
    if kind in ("evening", "weekly"):
        sheet = desk.safe("/api/journal/sheet", {}) or {}
        days = 1 if kind == "evening" else 7
        since = (datetime.utcnow() - timedelta(days=days)).isoformat()
        rows = [r for r in sheet.get("rows") or [] if str(r.get("closed") or r.get("opened") or "") >= since]
        facts["trades"] = [{k: r.get(k) for k in ("instrument", "side", "account", "type", "r", "net", "session",
                                                  "setup", "flags", "status", "emotion")} for r in rows[:40]]
    if kind == "stocks":
        sc = desk.safe("/api/screener", {}, timeout=120) or {}
        facts["screener"] = [{k: r.get(k) for k in ("ticker", "name", "group", "close", "score", "band",
                                                    "perf3m", "rsi", "reasons")}
                             for r in (sc.get("rows") or [])[:12]]
    return facts


# ------------------------------------------------------------------ proposals
def make_proposals(facts, cfg, recent):
    """Sized trade ideas from the desk's live calls. Numbers are computed here,
    never by the language model. ``recent`` holds keys proposed in the last 6 hours."""
    pc = cfg.get("proposals", {})
    if not pc.get("on", True):
        return []
    rr = facts.get("risk_room") or {}
    if rr.get("stopped") or rr.get("trading") is False:
        return []
    regime = facts.get("regime") or {}
    out = []
    for sym, sg in (facts.get("signals") or {}).items():
        d, g, lv = sg.get("direction"), sg.get("grade"), sg.get("levels")
        if d not in ("LONG", "SHORT") or not lv or not sg.get("tradeable"):
            continue
        if not grade_ok(g, pc.get("min_grade", "B")):
            continue
        half = False
        notes = []
        if sym == "XAUUSD" and regime.get("favoured"):
            if regime["favoured"] != d:
                if g != "A+":
                    continue
                half = True
                notes.append("Against the gold regime: A+ only, half size.")
            if (regime.get("vol_mult") or 1) < 1:
                half = True
                notes.append("Volatility is high: half size.")
        key = f"{sym}:{d}:{fmt(lv.get('entry'), sg.get('dp') or 2)}"
        if key in recent:
            continue
        sl_dist = abs(float(lv["entry"]) - float(lv["sl"])) or float(sg.get("sl_dist") or 0)
        per_point = float(sg.get("per_point") or 0)
        sizes = []
        for a in rr.get("accounts") or []:
            risk = float(a.get("risk_per_trade_usd") or 0) * (0.5 if half else 1)
            lots = (risk / (sl_dist * per_point)) if sl_dist and per_point else 0
            lots = int(lots * 100) / 100
            sizes.append({"id": a.get("id"), "name": a.get("name"), "risk_usd": round(risk, 2), "lots": lots})
        out.append({
            "key": key, "sym": sym, "direction": d, "grade": g, "confidence": sg.get("confidence"),
            "entry": lv.get("entry"), "pullback": lv.get("pullback"), "sl": lv.get("sl"),
            "tp1": lv.get("tp1"), "tp2": lv.get("tp2"), "tp3": lv.get("tp3"), "sl_dist": round(sl_dist, 5),
            "dp": sg.get("dp") or 2, "half": half, "sizes": sizes,
            "total_risk_usd": round(sum(s["risk_usd"] for s in sizes), 2), "notes": notes,
            "reasons": [i.get("t") for i in ((sg.get("reasons") or {}).get("items") or []) if i.get("t")][:5],
            "size_note": sg.get("size_note"),
        })
    return out


def proposal_text(p):
    dp = p["dp"]
    lines = [f"{side_word(p['direction'])} {p['sym']}, grade {p['grade']}, confidence {p['confidence']}.",
             f"Entry {fmt(p['entry'], dp)} (pullback {fmt(p['pullback'], dp)}), stop {fmt(p['sl'], dp)}, "
             f"targets {fmt(p['tp1'], dp)} / {fmt(p['tp2'], dp)} / {fmt(p['tp3'], dp)}.",
             "Size: " + "; ".join(f"{s['name']} {s['lots']:.2f} lots (${s['risk_usd']:.0f})" for s in p["sizes"])
             + f". Total risk ${p['total_risk_usd']:.0f}."]
    lines += p["notes"]
    return "\n".join(lines)


# ------------------------------------------------------------------ the rules-engine writer
def rules_brief(kind, facts, proposals):
    """Plain briefs written without a language model."""
    reg = facts.get("regime") or {}
    rr = facts.get("risk_room") or {}
    live = [s for s in facts.get("roster") or [] if s.get("direction") in ("LONG", "SHORT")]
    live.sort(key=lambda s: (GRADES.index(s["grade"]) if s.get("grade") in GRADES else 9, -(s.get("confidence") or 0)))
    gold = (facts.get("signals") or {}).get("XAUUSD") or {}
    out = []
    if kind == "stocks":
        rows = facts.get("screener") or []
        out.append("Strongest names on the screener this week:")
        for r in rows[:8]:
            out.append(f"{r['ticker']} ({r['name']}): score {fmt(r['score'], 0)}, {fmt(r['perf3m'], 1)}% over "
                       f"3 months. {'; '.join((r.get('reasons') or [])[:2])}.")
        out.append("Check earnings dates and size each one before buying.")
        return "\n".join(out)
    if rr.get("stopped"):
        out.append("Stand aside: the risk room says stop for today.")
    if reg:
        out.append(f"Gold regime: {reg.get('verdict', 'unknown')}. Favoured side: "
                   f"{side_word(reg.get('favoured'))}." + (" Half size: volatility is high." if (reg.get('vol_mult') or 1) < 1 else ""))
    if gold:
        out.append(f"Gold desk call: {side_word(gold.get('direction'))} at {fmt(gold.get('price'))}, "
                   + (f"grade {gold.get('grade')}. " if gold.get('grade') in GRADES else "")
                   + f"{(gold.get('desk_action') or {}).get('detail', '')}".strip())
    if live:
        out.append("Best setups: " + "; ".join(f"{s['sym']} {side_word(s['direction'])} ({s.get('grade')})"
                                              for s in live[:5]) + ".")
    else:
        out.append("No live setups right now.")
    if rr.get("combined_risk_usd") is not None:
        out.append(f"Risk per idea: ${fmt(rr['combined_risk_usd'], 0)} across the accounts.")
    if kind in ("evening", "weekly"):
        tr = facts.get("trades") or []
        rs = [t["r"] for t in tr if isinstance(t.get("r"), (int, float))]
        out.append(f"{len(tr)} trade{'s' if len(tr) != 1 else ''} {'today' if kind == 'evening' else 'this week'}"
                   + (f", {sum(rs):+.1f}R in total" if rs else "") + ".")
        flags = sorted({f for t in tr for f in (t.get("flags") or [])})
        if flags:
            out.append("Flags to look at: " + ", ".join(flags) + ".")
    return "\n".join(out)


# ------------------------------------------------------------------ Claude Code brain
def who(cfg):
    n = (cfg.get("profile") or {}).get("name") or ""
    return (n + ", a trader") if n else "a trader"


class Brain:
    """Writes briefs with Claude Code (`claude -p`) on this computer, using your
    Claude subscription. Falls back to the rules engine when unavailable."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.path = self._find(cfg.get("brain", {}).get("claude_path"))
        self.mode, self.note, self.checked = "rules", "", 0

    @staticmethod
    def _find(hint=""):
        cands = [hint] if hint else []
        home = os.path.expanduser("~")
        cands += [os.path.join(home, ".local", "bin", "claude.exe"), os.path.join(home, ".local", "bin", "claude"),
                  shutil.which("claude") or ""]
        return next((c for c in cands if c and os.path.exists(c)), "")

    def _run(self, prompt, timeout=240, on_text=None):
        if self.mode == "api" or (not self.path and os.environ.get("ANTHROPIC_API_KEY")):
            return self._api(prompt, timeout, on_text)
        flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
        r = subprocess.run([self.path, "-p", "--output-format", "text", "--max-turns", "1"],
                           input=prompt, capture_output=True, text=True, encoding="utf-8",
                           timeout=timeout, cwd=data_dir(), creationflags=flags)
        txt = (r.stdout or "").strip()
        if r.returncode != 0 or not txt or "Not logged in" in txt or "/login" in txt:
            raise RuntimeError(txt or (r.stderr or "").strip() or f"exit {r.returncode}")
        return txt

    @staticmethod
    def _api(prompt, timeout=120, on_text=None):
        """Claude through the Anthropic API (the server's key), for the cloud Advisor.
        With on_text, the reply streams and on_text gets the text so far as it grows."""
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("no API key")
        url = os.environ.get("NORTHCHART_ANTHROPIC_URL", "https://api.anthropic.com/v1/messages")
        payload = {"model": os.environ.get("NORTHCHART_ADVISOR_MODEL",
                                           os.environ.get("NORTHCHART_AGENT_MODEL", "claude-sonnet-5-5")),
                   "max_tokens": 700, "messages": [{"role": "user", "content": prompt}]}
        if on_text:
            payload["stream"] = True
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if on_text:
                txt = ""
                for raw in r:
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:"):
                        continue
                    try:
                        ev = json.loads(line[5:])
                    except Exception:
                        continue
                    d = ev.get("delta") or {}
                    if ev.get("type") == "content_block_delta" and d.get("type") == "text_delta":
                        txt += d.get("text", "")
                        on_text(txt)
                txt = txt.strip()
            else:
                out = json.loads(r.read())
                txt = "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text").strip()
        if not txt:
            raise RuntimeError("empty reply")
        return txt

    def check(self, force=False):
        if not force and time.time() - self.checked < 1800:
            return self.mode
        self.checked = time.time()
        if not self.cfg.get("brain", {}).get("use_claude", True):
            self.mode, self.note = "rules", "Claude is switched off in the Advisor settings."
        elif not self.path and os.environ.get("ANTHROPIC_API_KEY"):
            self.mode, self.note = "api", "Claude, run by Northcharts."
        elif not self.path and os.environ.get("NORTHCHART_LOCAL") != "1":
            self.mode, self.note = "rules", "The desk's rules engine writes briefs."
        elif not self.path:
            self.mode, self.note = "rules", "Claude Code is not installed on this computer."
        else:
            try:
                self._run("Reply with the single word: ready", timeout=90)
                self.mode, self.note = "claude", "Claude Code on this computer."
            except Exception as e:
                msg = str(e)
                self.mode = "rules"
                self.note = ("Claude Code is signed out. Open a terminal, run claude, then type /login."
                             if "login" in msg.lower() else "Claude Code did not answer: " + msg[:160])
        return self.mode

    def write(self, kind, facts, proposals, memory):
        draft = rules_brief(kind, facts, proposals)
        if self.check() not in ("claude", "api"):
            return draft, "rules"
        task = {
            "morning": "Write the morning brief for today's session.",
            "london": "Write a short London open check: what changed, and whether to act.",
            "newyork": "Write a short New York open check for the London and New York overlap.",
            "evening": "Write the evening review of today's trading: what went well, what broke a rule, what to fix.",
            "weekly": "Write the weekly review: results in R, behaviour, and a plan for next week.",
            "stocks": "Write this week's stock and ETF ideas from the screener, with one line on each and the main risk.",
        }.get(kind, "Write a short brief.")
        prompt = (
            "You are the Northcharts Advisor, a senior trading advisor to " + who(self.cfg) + ". "
            "Be direct and specific, like a head trader. Lead with the decision (trade, wait or stand aside), then the "
            "reasons, then what would change your mind. Use only the facts given; do not invent prices or news. "
            "British English. Never use em dashes or en dashes. No markdown headings; short paragraphs or a few "
            "plain bullets. At most 200 words. You never place orders and never tell him an order was placed.\n\n"
            "HIS RULES (always respect these):\n- " + "\n- ".join(memory.get("rules") or []) +
            ("\n\nHIS NOTES:\n" + memory["notes"] if memory.get("notes") else "") +
            "\n\nPROPOSALS ALREADY SIZED BY THE DESK (refer to them, do not change the numbers):\n" +
            json.dumps([{k: p[k] for k in ("sym", "direction", "grade", "entry", "sl", "tp2", "total_risk_usd", "half")}
                        for p in proposals]) +
            "\n\nFACTS:\n" + json.dumps(facts, default=str)[:24000] + "\n\nTASK: " + task)
        try:
            return clean(self._run(prompt)), "claude"
        except Exception as e:
            self.mode, self.note = "rules", "Claude Code failed on the last brief: " + str(e)[:160]
            return draft, "rules"


# ------------------------------------------------------------------ channels
def notify_windows(title, body, url="http://localhost:8899/advisor"):
    if os.name != "nt":
        return False

    def esc(s):
        return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    xml = (f'<toast activationType="protocol" launch="{esc(url)}"><visual><binding template="ToastGeneric">'
           f'<text>{esc(title)[:120]}</text><text>{esc(body)[:300]}</text></binding></visual></toast>')
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
          "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
          "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml($env:NC_TOAST);"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Northcharts.Advisor')"
          ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=30,
                       env={**os.environ, "NC_TOAST": xml}, capture_output=True, creationflags=0x08000000)
        return True
    except Exception:
        return False


def register_app_id(icon_path=""):
    """Lets Windows show toasts as 'Northcharts Advisor' without an installer package."""
    if os.name != "nt":
        return False
    try:
        import winreg
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId\Northcharts.Advisor")
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Northcharts Advisor")
        if icon_path:
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, icon_path)
        winreg.CloseKey(k)
        return True
    except Exception:
        return False


def telegram_call(token, method, params, timeout=20):
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (dict, list)) else v)
                                   for k, v in params.items()}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/{method}", data, timeout=timeout) as r:
        return json.loads(r.read().decode())


def telegram_send(token, chat_id, text):
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text[:4000],
                                   "disable_web_page_preview": "true"}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=20) as r:
        return json.loads(r.read().decode()).get("ok", False)


def telegram_find_chat(token):
    """The chat of the most recent message sent to your bot."""
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20) as r:
        res = json.loads(r.read().decode()).get("result") or []
    for u in reversed(res):
        m = u.get("message") or u.get("channel_post") or {}
        if m.get("chat", {}).get("id"):
            c = m["chat"]
            return {"chat_id": str(c["id"]), "name": c.get("first_name") or c.get("title") or ""}
    return None


def gmail_draft(address, app_password, subject, body):
    """Saves a draft in Gmail over IMAP. Nothing is ever sent."""
    import imaplib
    from email.message import EmailMessage
    from email.utils import formatdate
    msg = EmailMessage()
    msg["From"] = address
    msg["To"] = address
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg.set_content(body)
    im = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        im.login(address, app_password)
        typ, _ = im.append('"[Gmail]/Drafts"', r"(\Draft)", imaplib.Time2Internaldate(time.time()),
                           msg.as_bytes())
        return typ == "OK"
    finally:
        try:
            im.logout()
        except Exception:
            pass


def desk_agent_answer(desk, question, sym, on_text=None):
    """Ask the desk's specialist team (rules engine, or Claude if the desk has an API key)."""
    try:
        req = urllib.request.Request(desk.base + "/api/agent/stream", method="POST",
                                     data=json.dumps({"question": question, "symbol": sym}).encode(),
                                     headers={"Content-Type": "application/json", **getattr(desk, "headers", {})})
        parts = []
        with urllib.request.urlopen(req, timeout=150) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                try:
                    ev = json.loads(line[5:])
                except Exception:
                    continue
                if ev.get("type") == "text":
                    parts.append(ev.get("delta", ""))
                    if on_text:
                        on_text(condense_desk("".join(parts)))
                elif ev.get("type") == "done":
                    break
        return "".join(parts).strip()
    except Exception:
        return ""


# ------------------------------------------------------------------ the service
class Advisor:
    def __init__(self, desk=None, clock=None):
        self.desk = desk or Desk()
        self.clock = clock or datetime.now
        self.cfg = load_config()
        self.state = load_state()
        self.brain = Brain(self.cfg)
        self.state.setdefault("last_runs", {})
        self.state.setdefault("watch", {})
        self.state.setdefault("recent", {})
        self.state.setdefault("done_cmds", [])
        self.state.setdefault("armed", {})
        self.thinking = 0
        self.live = None          # {"q", "text"} while a reply is being written, for the app to stream
        self.save_lock = threading.Lock()

    def _grow(self, t):
        live = self.live
        if live is not None:
            live["text"] = t

    def first_name(self):
        return ((self.cfg.get("profile") or {}).get("name") or "").split(" ")[0]

    # -- delivery
    def deliver(self, kind, title, body, data=None, routine=None, push=True, expires=None, email=False):
        item = {"id": uuid.uuid4().hex[:12], "ts": time.time(), "kind": kind, "title": clean(title),
                "body": clean(body), "data": data or {}, "routine": routine}
        if expires:
            item["expires"] = expires
        _append_jsonl("inbox.jsonl", item)
        ch = self.cfg.get("channels", {})
        if push and ch.get("windows"):
            notify_windows(item["title"], item["body"].split("\n")[0])
        tg = ch.get("telegram") or {}
        tok = load_secrets().get("telegram_token") or os.environ.get("NORTHCHART_TELEGRAM_TOKEN")
        if push and tg.get("on") and tg.get("chat_id") and tok:
            try:
                params = {"chat_id": tg["chat_id"], "text": f"{item['title']}\n\n{item['body']}"[:4000]}
                if kind == "proposal":
                    params["reply_markup"] = {"inline_keyboard": [[
                        {"text": "Approve and watch", "callback_data": "ap:" + item["id"]},
                        {"text": "Dismiss", "callback_data": "dm:" + item["id"]}]]}
                telegram_call(tok, "sendMessage", params)
            except Exception as e:
                self._log("telegram", str(e))
        em = ch.get("email") or {}
        pw = load_secrets().get("email_app_password")
        if email and em.get("on") and em.get("address") and pw:
            try:
                gmail_draft(em["address"], pw, "Northcharts: " + item["title"], item["body"])
            except Exception as e:
                self._log("email", str(e))
        return item

    def _log(self, where, msg):
        errs = self.state.setdefault("errors", [])
        errs.append({"ts": time.time(), "where": where, "msg": msg[:300]})
        del errs[:-20]

    # -- routines
    def run_routine(self, key, manual=False):
        facts = gather(self.desk, key)
        recent = {k for k, t in self.state["recent"].items() if time.time() - t < 6 * 3600}
        props = make_proposals(facts, self.cfg, recent) if key in ("morning", "london", "newyork") else []
        text, by = self.brain.write(key, facts, props, self.cfg.get("memory", {}))
        title = f"{ROUTINES[key]['name']}, {self.clock().strftime('%a %d %b')}"
        self.deliver("brief", title, text, {"by": by}, routine=key, email=True)
        valid = float(self.cfg.get("proposals", {}).get("valid_hours", 3)) * 3600
        for p in props:
            self.state["recent"][p["key"]] = time.time()
            self.deliver("proposal", f"Proposal: {side_word(p['direction'])} {p['sym']} ({p['grade']})",
                         proposal_text(p), p, routine=key, expires=time.time() + valid)
        if not manual:
            self.state["last_runs"][key] = self.clock().strftime("%Y-%m-%d %H:%M")

    # -- watches
    def check_watches(self):
        roster = self.desk.safe("/api/roster", {}) or {}
        # only symbols the desk has actually read: during a restart calls are briefly empty
        syms = {s["sym"]: s for s in roster.get("symbols") or []
                if s.get("sym") and s.get("status") == "ok" and s.get("direction") in ("LONG", "SHORT", "NEUTRAL")}
        if not syms:
            return
        ws = self.state["watch"]
        today = self.clock().strftime("%Y-%m-%d")
        pb = None
        for w in self.cfg.get("watches", []):
            if not w.get("on"):
                continue
            t, wid = w.get("type"), w.get("id")
            s = syms.get(w.get("sym") or "")
            if t in ("price_above", "price_below") and s and s.get("price") is not None:
                lvl = float(w.get("level") or 0)
                hit = s["price"] >= lvl if t == "price_above" else s["price"] <= lvl
                if hit and not ws.get(wid):
                    ws[wid] = True
                    self.deliver("alert", f"{s['sym']} {'above' if t == 'price_above' else 'below'} {fmt(lvl, 5).rstrip('0').rstrip('.')}",
                                 f"{s['sym']} is at {fmt(s['price'], 5).rstrip('0').rstrip('.')}. Desk call: "
                                 f"{side_word(s.get('direction'))}, grade {s.get('grade')}.", {"watch": wid, "sym": s["sym"]})
                elif not hit:
                    ws[wid] = False
            elif t == "call_change" and s:
                cur = f"{s.get('direction')}:{s.get('grade')}"
                prev = ws.get(wid)
                ws[wid] = cur
                if prev and prev.split(":")[0] != cur.split(":")[0] and s.get("mode") != "CLOSED":
                    self.deliver("alert", f"{s['sym']} call changed to {side_word(s.get('direction'))}",
                                 f"Was {side_word(prev.split(':')[0])}. Now {side_word(s.get('direction'))}, grade "
                                 f"{s.get('grade')}, confidence {s.get('confidence')}.", {"watch": wid, "sym": s["sym"]})
            elif t == "grade":
                seen = ws.setdefault(wid, {})
                for sym, x in syms.items():
                    if x.get("direction") in ("LONG", "SHORT") and grade_ok(x.get("grade"), w.get("grade", "A")) \
                            and x.get("mode") != "CLOSED":
                        k = f"{sym}:{x['direction']}:{today}"
                        if k not in seen:
                            seen[k] = 1
                            self.deliver("alert", f"{x.get('grade')} setup: {side_word(x['direction'])} {sym}",
                                         f"{sym} at {fmt(x.get('price'), 5).rstrip('0').rstrip('.')}, confidence "
                                         f"{x.get('confidence')}. Open the desk for levels and size.",
                                         {"watch": wid, "sym": sym})
                for k in [k for k in seen if not k.endswith(today)]:
                    seen.pop(k, None)
            elif t in ("regime", "risk"):
                if pb is None:
                    pb = self.desk.safe("/api/playbook", {}) or {}
                if t == "regime":
                    v = (pb.get("regime") or {}).get("verdict")
                    if v and ws.get(wid) and ws[wid] != v:
                        self.deliver("alert", "Gold regime changed", f"Was: {ws[wid]}. Now: {v}. "
                                     f"{(pb.get('regime') or {}).get('detail', '')}", {"watch": wid})
                    if v:
                        ws[wid] = v
                else:
                    rr = pb.get("risk_room") or {}
                    v = "stopped" if rr.get("stopped") else "trading"
                    if rr and ws.get(wid) and ws[wid] != v:
                        self.deliver("alert", "Stop trading for today" if v == "stopped" else "Risk room open again",
                                     "The risk room changed. Check the Playbook before the next trade.", {"watch": wid})
                    if rr:
                        ws[wid] = v
            elif t == "journal":
                n = (self.desk.safe("/api/journal/queue", {}) or {}).get("count", 0)
                if n >= int(w.get("count") or 5) and ws.get(wid) != today:
                    ws[wid] = today
                    self.deliver("alert", f"{n} trades waiting for review",
                                 "Reviewing while it is fresh is where the edge comes from. Open the journal.",
                                 {"watch": wid}, push=False)

    # -- approved proposals
    def check_armed(self):
        items = {i["id"]: i for i in inbox(300) if i.get("kind") == "proposal"}
        roster = self.desk.safe("/api/roster", {}) or {}
        px = {s["sym"]: s.get("price") for s in roster.get("symbols") or []}
        for iid, it in items.items():
            p = it.get("data") or {}
            if it["status"] != "approved" or self.state["armed"].get(iid) in ("entry", "stop", "expired"):
                continue
            price = px.get(p.get("sym"))
            if price is None:
                continue
            if it.get("expires") and time.time() > it["expires"] + 6 * 3600:
                self.state["armed"][iid] = "expired"
                continue
            sgn = 1 if p["direction"] == "LONG" else -1
            near = abs(price - p["entry"]) <= 0.15 * p["sl_dist"] or abs(price - (p.get("pullback") or p["entry"])) <= 0.15 * p["sl_dist"]
            stopped = (price - p["sl"]) * sgn <= 0
            if stopped:
                self.state["armed"][iid] = "stop"
                self.deliver("alert", f"{p['sym']} idea invalidated", f"Price {fmt(price, p['dp'])} went through the stop "
                             f"{fmt(p['sl'], p['dp'])} before entry. Skip it.", {"proposal": iid})
            elif near:
                self.state["armed"][iid] = "entry"
                self.deliver("alert", f"Entry zone: {side_word(p['direction'])} {p['sym']}",
                             f"Price {fmt(price, p['dp'])} is at your approved entry. Stop {fmt(p['sl'], p['dp'])}, "
                             f"target {fmt(p['tp2'], p['dp'])}. Place it by hand if it still looks right.",
                             {"proposal": iid})

    # -- conversation
    ALIASES = {"gold": "XAUUSD", "xau": "XAUUSD", "silver": "XAGUSD", "bitcoin": "BTCUSD", "btc": "BTCUSD",
               "ether": "ETHUSD", "ethereum": "ETHUSD", "eth": "ETHUSD", "solana": "SOLUSD", "sol": "SOLUSD",
               "xrp": "XRPUSD", "euro": "EURUSD", "eur": "EURUSD", "pound": "GBPUSD", "cable": "GBPUSD",
               "gbp": "GBPUSD", "yen": "USDJPY", "jpy": "USDJPY", "aussie": "AUDUSD", "kiwi": "NZDUSD",
               "loonie": "USDCAD", "cad": "USDCAD"}

    def symbol_in(self, text, syms):
        t = text.upper()
        for s in sorted(syms, key=len, reverse=True):
            if s and s in t.replace("/", ""):
                return s
        words = re.findall(r"[a-z]+", text.lower())
        for w in words:
            if w in self.ALIASES and self.ALIASES[w] in syms:
                return self.ALIASES[w]
        return None

    def thread(self, n=12):
        items = list(reversed(inbox(80)))[-n:]
        me = self.first_name() or "Trader"
        return [{"who": me if i["kind"] == "you" else "Advisor", "kind": i["kind"],
                 "text": (i["title"] + ": " if i["kind"] not in ("you", "reply") else "") + i["body"][:600]}
                for i in items]

    def answer(self, text):
        """Reply to a message, like a head trader would. Returns (text, by).
        While handle_message runs, the reply so far is kept in self.live for the app to stream."""
        on_text = self._grow if self.live is not None else None
        roster = self.desk.safe("/api/roster", {}) or {}
        syms = [s.get("sym") for s in roster.get("symbols") or [] if s.get("sym")]
        sym = self.symbol_in(text, syms) or "XAUUSD"
        facts = gather(self.desk, "chat")
        if sym not in facts["signals"]:
            sg = self.desk.safe("/api/signal?sym=" + urllib.parse.quote(sym), None)
            if sg and sg.get("status") == "ok":
                facts["signals"][sym] = sg
        facts["focus"] = sym
        if self.brain.check() in ("claude", "api"):
            mem = self.cfg.get("memory", {})
            prompt = (
                "You are the Northcharts Advisor, the personal trading advisor of " + who(self.cfg) + ", talking "
                "like a trusted head trader over messages. Answer his latest message directly and briefly (under 150 words unless he "
                "asks for detail). Lead with the answer or the decision, then the reasons. Use only the facts given; "
                "never invent prices or news. To size a trade, lots = risk per account in dollars / (stop distance in "
                "points * per_point). You never place orders: he places them by hand. British English, no em dashes "
                "or en dashes, no markdown headings.\n\nHIS RULES:\n- " + "\n- ".join(mem.get("rules") or []) +
                ("\nHIS NOTES:\n" + mem["notes"] if mem.get("notes") else "") +
                "\n\nRECENT CONVERSATION:\n" + "\n".join(f"{m['who']}: {m['text']}" for m in self.thread()) +
                "\n\nFACTS:\n" + json.dumps(facts, default=str)[:22000] + "\n\nHIS MESSAGE: " + text)
            try:
                return plain(self.brain._run(prompt, timeout=180,
                                             on_text=(lambda t: on_text(plain(t))) if on_text else None)), "claude"
            except Exception as e:
                self.brain.mode, self.brain.note = "rules", "Claude Code failed on the last reply: " + str(e)[:160]
        out = desk_agent_answer(self.desk, text, sym, on_text) if on_text else desk_agent_answer(self.desk, text, sym)
        if out:
            return condense_desk(out), "desk"
        return rules_brief("chat", facts, []), "rules"

    def handle_message(self, text, source="app"):
        """A message from you (app or Telegram). Commands first, then a real answer."""
        text = (text or "").strip()[:2000]
        if not text:
            return None
        you = {"id": uuid.uuid4().hex[:12], "ts": time.time(), "kind": "you", "title": "", "body": text,
               "data": {"source": source}}
        _append_jsonl("inbox.jsonl", you)
        decide(you["id"], "read")
        low = text.lower().strip(" .!?")
        m = re.match(r"^(?:/)?watch\s+([a-z/]+)\s+(above|below|over|under)\s+([\d.,]+)$", low)
        if low in ("/brief", "brief", "brief me", "brief me now", "give me a brief"):
            h = self.clock().hour
            key = "morning" if h < 10 else "london" if h < 14 else "newyork" if h < 19 else "evening"
            self.run_routine(key, manual=True)
            return None
        if low in ("/status", "status"):
            st = status()
            reply = (f"Running. Brain: {'Claude Code' if self.brain.mode == 'claude' else 'desk rules engine'}. "
                     + ("Next: " + ", ".join(f"{n['name']} {n['at']}" for n in st.get("next", [])[:3]) + "." if st.get("next") else ""))
        elif m:
            sym = self.ALIASES.get(m.group(1), m.group(1).upper().replace("/", ""))
            side = "price_above" if m.group(2) in ("above", "over") else "price_below"
            lvl = float(m.group(3).replace(",", ""))
            cfg = load_config()
            cfg["watches"].append({"id": "w-" + uuid.uuid4().hex[:6], "type": side, "sym": sym, "level": lvl, "on": True})
            save_config(cfg)
            self.cfg = cfg
            reply = f"Watching {sym} {'above' if side == 'price_above' else 'below'} {lvl:g}. I'll message you when it gets there."
        elif "advisor link" in low or low in ("/app", "app link"):
            url = os.environ.get("NORTHCHART_PUBLIC_URL", "").rstrip("/")
            reply = (f"Here it is: {url}/advisor/app\nOpen it on your phone, sign in, then Add to Home Screen."
                     if url else "Open Northcharts on your phone, go to Advisor, then Add to Home Screen.")
        elif low.startswith("remember ") or low.startswith("note that "):
            note = text.split(" ", 1)[1].strip()
            if note.lower().startswith("that "):
                note = note[5:]
            cfg = load_config()
            cfg["memory"]["notes"] = (cfg["memory"].get("notes", "").rstrip() + "\n" + note).strip()
            save_config(cfg)
            self.cfg = cfg
            reply = "Noted. I'll keep that in mind in every brief and proposal."
        else:
            self.thinking = time.time()
            self.live = {"q": text, "text": ""}
            try:
                reply, by = self.answer(text)
            finally:
                self.thinking = 0
                self.live = None
            item = self.deliver("reply", "", reply, {"by": by, "source": source}, push=False)
            decide(item["id"], "read")
            return item
        item = self.deliver("reply", "", reply, {"by": "rules", "source": source}, push=False)
        decide(item["id"], "read")
        return item

    # -- commands from the app
    def check_commands(self):
        done = list(self.state["done_cmds"])
        for c in _read_jsonl("commands.jsonl", 100):
            if c["id"] in done or time.time() - c.get("ts", 0) > 3600:
                continue
            done.append(c["id"])
            self.state["done_cmds"] = done[-200:]
            try:
                if c["cmd"] == "run" and c.get("routine") in ROUTINES:
                    self.run_routine(c["routine"], manual=True)
                elif c["cmd"] == "test":
                    self.deliver("note", "Test from the Advisor", "If you can read this here, this channel works.",
                                 email=True)
                elif c["cmd"] == "chat":
                    self.handle_message(c.get("text", ""), "app")
                elif c["cmd"] == "brain":
                    self.brain.check(force=True)
            except Exception as e:
                self._log("command", f"{c.get('cmd')}: {e}")
            self.save()

    def save(self):
        with self.save_lock:
            self._save()

    def _save(self):
        self.state["heartbeat"] = time.time()
        self.state["brain"], self.state["brain_note"] = self.brain.mode, self.brain.note
        self.state["version"] = VERSION
        self.state["next"] = next_runs(self.cfg, self.clock())
        _write_json("state.json", self.state)

    def tick(self, n):
        self.cfg = load_config()
        self.brain.cfg = self.cfg
        self.check_commands()
        for key in due_routines(self.cfg, self.state, self.clock()):
            try:
                self.run_routine(key)
            except Exception as e:
                self._log(key, str(e))
                self.state["last_runs"][key] = self.clock().strftime("%Y-%m-%d %H:%M") + " (failed)"
            self.save()
        if n % 2 == 0:
            for fn in (self.check_watches, self.check_armed):
                try:
                    fn()
                except Exception as e:
                    self._log(fn.__name__, str(e))
        self.save()


# ------------------------------------------------------------------ install on Windows
def _pythonw():
    exe = sys.executable or "python"
    w = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return w if os.path.exists(w) else exe


def install_ps(port=None):
    """PowerShell that installs the Advisor for this user: a launcher, a Startup entry so it runs
    at sign-in, and a 'Northcharts Advisor' app shortcut on the desktop and in the Start menu."""
    port = port or os.environ.get("PORT", "8899")
    data = os.environ.get("DATA_DIR", BASE_DIR)
    q = lambda s: str(s).replace("'", "''")
    return f"""$ErrorActionPreference='Stop'
$base='{q(BASE_DIR)}'; $data='{q(data)}'; $port='{q(port)}'; $pyw='{q(_pythonw())}'; $app='{int(load_config().get("app_port", 8897))}'
$run=Join-Path $base 'start-northcharts-advisor.cmd'
@"
@echo off
rem Northcharts Advisor: runs in the background and starts the desk if needed.
set NORTHCHART_LOCAL=1
set DATA_DIR=$data
set PORT=$port
cd /d "$base"
start "" "$pyw" "$base\\northcharts_advisor.py"
"@ | Set-Content -Encoding ASCII $run
$open=Join-Path $base 'open-northcharts-advisor.cmd'
@"
@echo off
call "$run"
powershell -NoProfile -Command "for(`$i=0;`$i -lt 60;`$i++){{ if(Get-NetTCPConnection -LocalPort $app -State Listen -ErrorAction SilentlyContinue){{break}}; Start-Sleep -Milliseconds 500 }}"
start "" "%ProgramFiles%\\Google\\Chrome\\Application\\chrome.exe" --profile-directory=Default --app=http://localhost:$app/
"@ | Set-Content -Encoding ASCII $open
$sh=New-Object -ComObject WScript.Shell
$ico=Join-Path $base 'northcharts.ico'
$st=Join-Path ([Environment]::GetFolderPath('Startup')) 'Northcharts Advisor.lnk'
$l=$sh.CreateShortcut($st); $l.TargetPath=$run; $l.WorkingDirectory=$base; $l.WindowStyle=7; $l.Description='Starts the Northcharts Advisor at sign-in'; if(Test-Path $ico){{$l.IconLocation="$ico,0"}}; $l.Save()
$sm=Join-Path ([Environment]::GetFolderPath('Programs')) 'Northcharts Advisor.lnk'
foreach($p in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Northcharts Advisor.lnk'), $sm)){{
  $l=$sh.CreateShortcut($p); $l.TargetPath=$open; $l.WorkingDirectory=$base; $l.WindowStyle=7; $l.Description='Northcharts Advisor'; if(Test-Path $ico){{$l.IconLocation="$ico,0"}}; $l.Save() }}
$k='HKCU:\\Software\\Classes\\AppUserModelId\\Northcharts.Advisor'
New-Item -Path $k -Force | Out-Null; Set-ItemProperty $k DisplayName 'Northcharts Advisor'; if(Test-Path $ico){{Set-ItemProperty $k IconUri $ico}}
Start-Process -FilePath $run -WindowStyle Hidden
'installed'
"""


def install_cmd(port=None):
    """A downloadable .cmd that runs the installer."""
    import base64
    enc = base64.b64encode(install_ps(port).encode("utf-16-le")).decode()
    return ("@echo off\r\necho Installing the Northcharts Advisor for this user...\r\n"
            f"powershell -NoProfile -ExecutionPolicy Bypass -EncodedCommand {enc}\r\n"
            "echo Done. The Advisor now starts when you sign in to Windows.\r\ntimeout /t 4 >nul\r\n")


def install_local(port=None):
    if os.name != "nt":
        return {"ok": False, "error": "Installing needs Windows. Download the installer instead."}
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", install_ps(port)],
                       capture_output=True, text=True, timeout=90, creationflags=0x08000000)
    ok = "installed" in (r.stdout or "")
    return {"ok": ok, "error": "" if ok else ((r.stderr or r.stdout or "").strip()[-400:] or "install failed")}


# ------------------------------------------------------------------ HTTP API for the desk server
def api(method, name, body=None):
    """Handles /api/advisor/<name>. Returns (status, dict)."""
    body = body or {}
    if method == "GET" and name == "state":
        sec = load_secrets()
        cfg = load_config()
        try:
            from northcharts_advisor_app import local_ips
            ips = local_ips()
        except Exception:
            ips = []
        return 200, {"config": cfg, "status": status(), "inbox": inbox(150),
                     "phone": {"on": bool(cfg["phone"].get("on")), "pin": cfg["phone"].get("pin", ""),
                               "port": int(cfg.get("app_port", 8897)), "ips": ips},
                     "secrets": {"telegram": bool(sec.get("telegram_token")), "email": bool(sec.get("email_app_password"))},
                     "meta": {"routines": {k: {"name": v["name"], "about": v["about"]} for k, v in ROUTINES.items()},
                              "watch_types": WATCH_TYPES}}
    if method == "GET" and name == "unread":
        return 200, {"count": sum(1 for i in inbox(150) if not i["read"])}
    if method != "POST":
        return 404, {"ok": False, "error": "not found"}
    if name == "config":
        cfg = _merge(load_config(), {k: body[k] for k in ("memory", "routines", "watches", "proposals", "channels", "brain")
                                     if k in body})
        save_config(cfg)
        return 200, {"ok": True}
    if name == "decide":
        return 200, {"ok": True, **decide(str(body.get("id") or ""), str(body.get("status") or ""))}
    if name == "record":
        return 200, {"ok": True, **record_exchange(body.get("question"), body.get("answer"), body.get("by"), body.get("source"))}
    if name == "read_all":
        mark_all_read()
        return 200, {"ok": True}
    if name in ("run", "test", "brain"):
        if name == "run" and body.get("routine") not in ROUTINES:
            return 400, {"ok": False, "error": "unknown routine"}
        queue_command(name, routine=body.get("routine"))
        st = status()
        return 200, {"ok": st["running"], "error": "" if st["running"] else "The Advisor is not running. Install it first."}
    if name == "secret":
        sec = load_secrets()
        for k in ("telegram_token", "email_app_password"):
            if body.get(k):
                sec[k] = str(body[k]).strip()
        save_secrets(sec)
        return 200, {"ok": True}
    if name == "telegram_find":
        tok = load_secrets().get("telegram_token")
        if not tok:
            return 200, {"ok": False, "error": "Save your bot token first."}
        found = _read_json("telegram.json", {}).get("last_chat")
        if not found:
            try:
                found = telegram_find_chat(tok)
            except Exception as e:
                return 200, {"ok": False, "error": "Telegram did not answer: " + str(e)[:120]}
        if not found:
            return 200, {"ok": False, "error": "No message found. Send your bot any message, then try again."}
        cfg = load_config()
        cfg["channels"]["telegram"].update({"chat_id": found["chat_id"], "name": found["name"], "on": True})
        save_config(cfg)
        try:
            telegram_send(tok, found["chat_id"], "Linked. I am your Northcharts Advisor. Ask me anything, send /brief, "
                          "or tap Approve on a proposal. I never place orders.")
        except Exception:
            pass
        return 200, {"ok": True, **found}
    if name == "phone":
        import secrets as _secrets
        cfg = load_config()
        if "on" in body:
            cfg["phone"]["on"] = bool(body["on"])
            if cfg["phone"]["on"] and not cfg["phone"].get("pin"):
                cfg["phone"]["pin"] = f"{_secrets.randbelow(10**6):06d}"
        if body.get("new_pin"):
            cfg["phone"]["pin"] = f"{_secrets.randbelow(10**6):06d}"
            sec = load_secrets()
            sec["pair_tokens"] = []
            save_secrets(sec)
        save_config(cfg)
        return 200, {"ok": True, "on": cfg["phone"]["on"], "pin": cfg["phone"].get("pin", "")}
    if name == "firewall":
        if os.environ.get("NORTHCHART_LOCAL") != "1":
            return 200, {"ok": False, "error": "Only on your own computer."}
        return 200, allow_phones_firewall(load_config().get("app_port", 8897))
    if name == "install":
        if os.environ.get("NORTHCHART_LOCAL") != "1":
            return 200, {"ok": False, "error": "Install from the desk running on your own computer, or use the installer."}
        return 200, install_local()
    return 404, {"ok": False, "error": "not found"}


def allow_phones_firewall(port=8897):
    """Opens the Advisor's port to your own Wi-Fi and Tailscale only. Windows asks you to approve it."""
    if os.name != "nt":
        return {"ok": False, "error": "Needs Windows."}
    rule = (f"Remove-NetFirewallRule -DisplayName 'Northcharts Advisor' -ErrorAction SilentlyContinue; "
            f"New-NetFirewallRule -DisplayName 'Northcharts Advisor' -Direction Inbound -Protocol TCP "
            f"-LocalPort {int(port)} -RemoteAddress LocalSubnet,100.64.0.0/10 -Action Allow -Profile Any")
    import base64
    enc = base64.b64encode(rule.encode("utf-16-le")).decode()
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command",
                          f"Start-Process powershell -Verb RunAs -WindowStyle Hidden "
                          f"-ArgumentList '-NoProfile','-EncodedCommand','{enc}'"],
                         creationflags=0x08000000)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def telegram_loop(adv):
    """Two-way Telegram: you text the Advisor like a person, and tap to approve proposals."""
    tg_state = _read_json("telegram.json", {})
    offset = tg_state.get("offset", 0)
    while True:
        tok = load_secrets().get("telegram_token")
        if not tok:
            time.sleep(20)
            continue
        try:
            res = telegram_call(tok, "getUpdates", {"offset": offset, "timeout": 25,
                                                   "allowed_updates": ["message", "callback_query"]}, timeout=40)
        except Exception:
            time.sleep(15)
            continue
        for u in res.get("result") or []:
            offset = u["update_id"] + 1
            tg = load_config()["channels"]["telegram"]
            try:
                if "callback_query" in u:
                    cq = u["callback_query"]
                    msg = cq.get("message") or {}
                    chat = str((msg.get("chat") or {}).get("id", ""))
                    if not tg.get("chat_id") or chat != str(tg["chat_id"]):
                        continue
                    act, _, iid = (cq.get("data") or "").partition(":")
                    st = {"ap": "approved", "dm": "dismissed"}.get(act)
                    if st:
                        decide(iid, st)
                        telegram_call(tok, "answerCallbackQuery", {"callback_query_id": cq["id"],
                                      "text": "Approved. I will tell you at the entry." if st == "approved" else "Dismissed"})
                        telegram_call(tok, "editMessageReplyMarkup", {"chat_id": chat, "message_id": msg.get("message_id"),
                                      "reply_markup": {"inline_keyboard": [[{"text": "Approved" if st == "approved" else "Dismissed",
                                                                             "callback_data": "noop:" + iid}]]}})
                    continue
                m = u.get("message") or {}
                chat = m.get("chat") or {}
                text = (m.get("text") or "").strip()
                if not chat.get("id") or not text:
                    continue
                if not tg.get("chat_id") or str(chat["id"]) != str(tg["chat_id"]):
                    tg_state["last_chat"] = {"chat_id": str(chat["id"]), "name": chat.get("first_name") or chat.get("title") or ""}
                    continue
                if text.startswith("/start"):
                    telegram_call(tok, "sendMessage", {"chat_id": chat["id"], "text":
                                  "Hello" + ((" " + adv.first_name()) if adv.first_name() else "") + ". Ask me anything about the markets, send /brief for a brief now, or "
                                  "\"watch gold above 3700\". I never place orders."})
                    continue
                telegram_call(tok, "sendChatAction", {"chat_id": chat["id"], "action": "typing"})
                item = adv.handle_message(text, "telegram")
                if item:
                    telegram_call(tok, "sendMessage", {"chat_id": chat["id"], "text": item["body"][:4000]})
                elif not tg.get("on"):
                    telegram_call(tok, "sendMessage", {"chat_id": chat["id"], "text":
                                  "Done. Switch on Send to Telegram in Settings to get briefs here."})
            except Exception as e:
                adv._log("telegram", str(e))
            finally:
                tg_state["offset"] = offset
                _write_json("telegram.json", tg_state)


# ------------------------------------------------------------------ the cloud Advisor (inside the desk server)
class Hub:
    """Runs every user's Advisor on the server: one scheduler for routines and watches, a chat worker,
    and the official Northcharts Telegram bot. Each user's files live in their own folder."""

    def __init__(self, port, internal_token, accounts, data_dir, user_dir):
        self.port, self.token, self.acc = port, internal_token, accounts
        self.data_dir, self.user_dir = data_dir, user_dir
        self.advisors = {}
        self.chat = __import__("queue").Queue()
        self.lock = threading.Lock()

    # -- who has an Advisor
    def base_for(self, u):
        return self.data_dir if (not u or u.get("role") == "owner") else self.user_dir(u)

    def users(self):
        own = self.acc.owner()
        out = [own] if own else []
        for u in list(self.acc.data.get("users", {}).values()):
            if u.get("role") != "owner" and os.path.exists(os.path.join(self.user_dir(u), "advisor", "config.json")):
                out.append(u)
        return out

    def advisor(self, u):
        uid = (u or {}).get("uid", "owner")
        with self.lock:
            adv = self.advisors.get(uid)
            if adv is None:
                with user_root(self.base_for(u)):
                    desk = Desk(f"http://127.0.0.1:{self.port}", {"X-NC-Internal": self.token, "X-NC-User": uid})
                    adv = Advisor(desk=desk)
                self.advisors[uid] = adv
            return adv

    # -- loops
    def start(self):
        threading.Thread(target=self._schedule, daemon=True, name="advisor-hub").start()
        threading.Thread(target=self._chat_worker, daemon=True, name="advisor-chat").start()
        if os.environ.get("NORTHCHART_TELEGRAM_TOKEN"):
            threading.Thread(target=self._telegram, daemon=True, name="advisor-telegram").start()

    def _schedule(self):
        n = 0
        time.sleep(20)
        while True:
            for u in self.users():
                try:
                    adv = self.advisor(u)
                    with user_root(self.base_for(u)):
                        adv.tick(n)
                except Exception as e:
                    print(f"advisor {u.get('uid')}: {e}")
            n += 1
            time.sleep(30)

    def submit(self, u, text, source="app"):
        self.chat.put((u, text, source))

    def _chat_worker(self):
        while True:
            u, text, source = self.chat.get()
            adv = self.advisor(u)
            with user_root(self.base_for(u)):
                try:
                    if text.startswith("__run__:"):
                        adv.run_routine(text.split(":", 1)[1], manual=True)
                    else:
                        item = adv.handle_message(text, source)
                        if source == "telegram" and item:
                            self._tg_send(adv, item["body"])
                except Exception as e:
                    adv.deliver("reply", "", "Something went wrong answering that: " + str(e)[:200], push=False)

    # -- the official Telegram bot
    def _links_path(self):
        return os.path.join(self.data_dir, "advisor_telegram.json")

    def _links(self):
        try:
            with open(self._links_path(), encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"codes": {}, "chats": {}, "offset": 0}

    def _save_links(self, d):
        tmp = self._links_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, self._links_path())

    def link_code(self, u):
        """A one-time code for t.me/<bot>?start=<code>. Valid for 30 minutes."""
        import secrets as _s
        with self.lock:
            d = self._links()
            now = time.time()
            d["codes"] = {k: v for k, v in d["codes"].items() if v["exp"] > now}
            code = _s.token_urlsafe(9).replace("-", "x").replace("_", "y")
            d["codes"][code] = {"uid": u.get("uid", "owner"), "exp": now + 1800}
            self._save_links(d)
        bot = os.environ.get("NORTHCHART_TELEGRAM_BOT", "").lstrip("@")
        return {"ok": bool(bot), "url": f"https://t.me/{bot}?start={code}" if bot else "", "bot": bot}

    def _user(self, uid):
        return self.acc.owner() if uid == "owner" else self.acc.get(uid)

    def _tg_send(self, adv, text, chat_id=None):
        tok = os.environ.get("NORTHCHART_TELEGRAM_TOKEN")
        chat = chat_id or (adv.cfg.get("channels", {}).get("telegram") or {}).get("chat_id")
        if tok and chat:
            telegram_call(tok, "sendMessage", {"chat_id": chat, "text": text[:4000]})

    def _telegram(self):
        tok = os.environ["NORTHCHART_TELEGRAM_TOKEN"]
        while True:
            d = self._links()
            try:
                res = telegram_call(tok, "getUpdates", {"offset": d.get("offset", 0), "timeout": 25,
                                                       "allowed_updates": ["message", "callback_query"]}, timeout=40)
            except Exception:
                time.sleep(15)
                continue
            for up in res.get("result") or []:
                d = self._links()
                d["offset"] = up["update_id"] + 1
                try:
                    self._handle_update(tok, up, d)
                except Exception as e:
                    print("telegram:", e)
                self._save_links(d)

    def _handle_update(self, tok, up, d):
        if "callback_query" in up:
            cq = up["callback_query"]
            msg = cq.get("message") or {}
            chat = str((msg.get("chat") or {}).get("id", ""))
            uid = d["chats"].get(chat)
            act, _, iid = (cq.get("data") or "").partition(":")
            st = {"ap": "approved", "dm": "dismissed"}.get(act)
            u = self._user(uid) if uid else None
            if u and st:
                with user_root(self.base_for(u)):
                    decide(iid, st)
                telegram_call(tok, "answerCallbackQuery", {"callback_query_id": cq["id"],
                              "text": "Approved. I will tell you at the entry." if st == "approved" else "Dismissed"})
                telegram_call(tok, "editMessageReplyMarkup", {"chat_id": chat, "message_id": msg.get("message_id"),
                              "reply_markup": {"inline_keyboard": [[{"text": "Approved" if st == "approved" else "Dismissed",
                                                                     "callback_data": "noop:" + iid}]]}})
            return
        m = up.get("message") or {}
        chat = m.get("chat") or {}
        cid, text = str(chat.get("id", "")), (m.get("text") or "").strip()
        if not cid or not text:
            return
        if text.startswith("/start"):
            code = text[6:].strip()
            link = d["codes"].pop(code, None) if code else None
            if link and link["exp"] > time.time():
                u = self._user(link["uid"])
                if u:
                    for k in [k for k, v in d["chats"].items() if v == link["uid"]]:
                        d["chats"].pop(k, None)
                    d["chats"][cid] = link["uid"]
                    adv = self.advisor(u)
                    with user_root(self.base_for(u)):
                        cfg = load_config()
                        cfg["channels"]["telegram"].update({"chat_id": cid, "name": chat.get("first_name") or "", "on": True})
                        save_config(cfg)
                        adv.cfg = cfg
                    first = (u.get("name") or "").split(" ")[0]
                    telegram_call(tok, "sendMessage", {"chat_id": cid, "text":
                                  f"Linked{', ' + first if first else ''}. I am your Northcharts Advisor. Ask me anything, "
                                  "send /brief for a brief now, or tap Approve on a proposal. I never place orders."})
                    return
            if cid not in d["chats"]:
                telegram_call(tok, "sendMessage", {"chat_id": cid, "text":
                              "Open Northcharts, go to Advisor and press Connect Telegram to link this chat."})
            return
        uid = d["chats"].get(cid)
        u = self._user(uid) if uid else None
        if not u:
            telegram_call(tok, "sendMessage", {"chat_id": cid, "text":
                          "This chat is not linked yet. In Northcharts, open Advisor and press Connect Telegram."})
            return
        telegram_call(tok, "sendChatAction", {"chat_id": cid, "action": "typing"})
        self.submit(u, text, "telegram")


def ensure_desk(desk: Desk):
    """Start the desk server if it is not running (the Advisor needs its data)."""
    if desk.up():
        return True
    exe = sys.executable
    if os.name == "nt" and exe.lower().endswith("pythonw.exe") is False:
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        exe = w if os.path.exists(w) else exe
    env = {**os.environ, "NORTHCHART_LOCAL": os.environ.get("NORTHCHART_LOCAL", "1")}
    subprocess.Popen([exe, os.path.join(BASE_DIR, "xauusd_trader.py")], cwd=BASE_DIR, env=env,
                     creationflags=(0x08000000 if os.name == "nt" else 0))
    for _ in range(30):
        time.sleep(2)
        if desk.up():
            return True
    return False


def main():
    import northcharts_advisor_app as app
    adv = Advisor()
    cfg = load_config()
    port = int(cfg.get("app_port", 8897))
    host = "0.0.0.0" if cfg["phone"].get("on") else "127.0.0.1"
    try:
        srv = app.serve(adv, host, port)                # also the one-Advisor-per-computer guard
    except OSError:
        print("The Advisor is already running.")
        return
    register_app_id(os.path.join(BASE_DIR, "northcharts.ico"))
    ensure_desk(adv.desk)
    adv.brain.check(force=True)
    first = not os.path.exists(_p("inbox.jsonl"))
    adv.save()
    threading.Thread(target=app.chat_worker, daemon=True).start()
    threading.Thread(target=telegram_loop, args=(adv,), daemon=True).start()
    if first:
        adv.deliver("note", "Your Advisor is running",
                    "I run in the background on this computer, even with the app closed. Routines, watches and "
                    "proposals land here. I never place orders: you approve ideas and place them by hand.", push=True)
    print(f"Northcharts Advisor {VERSION} on http://localhost:{port}. Brain: {adv.brain.mode}.")
    n = 0
    while True:
        try:
            adv.tick(n)
            want = "0.0.0.0" if adv.cfg["phone"].get("on") else "127.0.0.1"
            if want != host:                            # phone access switched on or off
                srv.shutdown()
                srv.server_close()
                host = want
                srv = app.serve(adv, host, port)
        except Exception as e:
            adv._log("tick", str(e))
        n += 1
        time.sleep(30)


if __name__ == "__main__":
    main()
