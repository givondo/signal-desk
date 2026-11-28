"""Northcharts Advisor: scheduling, proposals, watches, inbox decisions and the HTTP API."""

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import northcharts_advisor as na  # noqa: E402


def gold_signal(direction="SHORT", grade="A", tradeable=True):
    return {"status": "ok", "sym": "XAUUSD", "price": 3650.0, "direction": direction, "grade": grade,
            "confidence": 70, "tradeable": tradeable, "dp": 2, "per_point": 100, "size_note": "1 lot = 100oz",
            "levels": {"entry": 3650.0, "pullback": 3660.0, "sl": 3675.0, "tp1": 3625.0, "tp2": 3600.0,
                       "tp3": 3575.0, "model": "MARKET"},
            "reasons": {"items": [{"t": "Trend down on the daily", "ok": True}]}, "desk_action": {"detail": "Sell"}}


def playbook(favoured="SHORT", vol_mult=1.0, stopped=False):
    return {"regime": {"verdict": "Trend down on every horizon", "favoured": favoured, "vol_mult": vol_mult,
                       "detail": "Trade with the favoured side."},
            "risk_room": {"trading": not stopped, "stopped": stopped, "combined_risk_usd": 125.0,
                          "accounts": [{"id": "FP1", "name": "FundingPips 1", "risk_per_trade_usd": 62.5},
                                       {"id": "FTMO", "name": "FTMO", "risk_per_trade_usd": 62.5}]}}


class FakeDesk:
    def __init__(self):
        self.roster = {"symbols": [{"sym": "XAUUSD", "direction": "SHORT", "grade": "A", "confidence": 70,
                                    "price": 3650.0, "status": "ok", "mode": "TRADE", "tradeable": True},
                                   {"sym": "EURUSD", "direction": "NEUTRAL", "grade": "-", "price": 1.09,
                                    "status": "ok", "mode": "TRADE"}]}
        self.signal = gold_signal()
        self.pb = playbook()
        self.queue = 2

    def safe(self, path, default=None, timeout=45):
        if path == "/api/roster":
            return self.roster
        if path.startswith("/api/signal"):
            return self.signal if "XAUUSD" in path else {"status": "ok", "direction": "NEUTRAL"}
        if path == "/api/playbook":
            return self.pb
        if path == "/api/journal/queue":
            return {"count": self.queue}
        if path == "/api/journal/sheet":
            return {"rows": []}
        if path == "/api/screener":
            return {"rows": [{"ticker": "V", "name": "Visa", "group": "US stocks", "close": 430, "score": 91,
                              "band": "Passes", "perf3m": 13.0, "rsi": 62, "reasons": ["Above its 200-day average"]}]}
        return default

    def up(self):
        return True


class Base(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get("DATA_DIR")
        os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="adv-")
        cfg = na.load_config()
        cfg["channels"]["windows"] = False
        cfg["brain"]["use_claude"] = False
        na.save_config(cfg)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("DATA_DIR", None)
        else:
            os.environ["DATA_DIR"] = self._old

    def advisor(self, now=datetime(2026, 11, 30, 8, 40)):
        a = na.Advisor(desk=FakeDesk(), clock=lambda: now)
        a.brain.checked = time.time()            # skip the Claude Code probe
        return a


class Scheduling(Base):
    def test_due_inside_window_once_a_day(self):
        cfg = na.load_config()
        mon = datetime(2026, 11, 30, 8, 40)       # a Monday
        self.assertIn("morning", na.due_routines(cfg, {"last_runs": {}}, mon))
        self.assertNotIn("morning", na.due_routines(cfg, {"last_runs": {"morning": "2026-11-30 08:31"}}, mon))
        self.assertNotIn("morning", na.due_routines(cfg, {"last_runs": {}}, datetime(2026, 11, 30, 12, 0)))
        self.assertNotIn("morning", na.due_routines(cfg, {"last_runs": {}}, datetime(2026, 11, 29, 8, 40)))  # Sunday
        self.assertIn("weekly", na.due_routines(cfg, {"last_runs": {}}, datetime(2026, 11, 29, 18, 5)))

    def test_next_runs_sorted(self):
        nx = na.next_runs(na.load_config(), datetime(2026, 11, 30, 9, 0))
        self.assertEqual(nx[0]["routine"], "london")
        self.assertEqual([n["ts"] for n in nx], sorted(n["ts"] for n in nx))


class Proposals(Base):
    def facts(self, **kw):
        return {"signals": {"XAUUSD": kw.pop("signal", gold_signal())}, **playbook(**kw)}

    def test_sized_per_account(self):
        p = na.make_proposals(self.facts(), na.load_config(), set())
        self.assertEqual(len(p), 1)
        # $62.50 risk / (25 points * $100 a point) = 0.025, rounded down to 0.02 lots
        self.assertEqual([s["lots"] for s in p[0]["sizes"]], [0.02, 0.02])
        self.assertEqual(p[0]["total_risk_usd"], 125.0)
        self.assertFalse(p[0]["half"])

    def test_regime_and_risk_rules(self):
        cfg = na.load_config()
        self.assertEqual(na.make_proposals(self.facts(signal=gold_signal("LONG", "A")), cfg, set()), [])
        p = na.make_proposals(self.facts(signal=gold_signal("LONG", "A+")), cfg, set())
        self.assertTrue(p[0]["half"])
        self.assertEqual(p[0]["sizes"][0]["risk_usd"], 31.25)
        self.assertTrue(na.make_proposals(self.facts(vol_mult=0.5), cfg, set())[0]["half"])
        self.assertEqual(na.make_proposals(self.facts(stopped=True), cfg, set()), [])
        self.assertEqual(na.make_proposals(self.facts(signal=gold_signal(grade="C")), cfg, set()), [])
        self.assertEqual(na.make_proposals(self.facts(signal=gold_signal(tradeable=False)), cfg, set()), [])

    def test_no_repeat_within_six_hours(self):
        cfg = na.load_config()
        key = na.make_proposals(self.facts(), cfg, set())[0]["key"]
        self.assertEqual(na.make_proposals(self.facts(), cfg, {key}), [])


class Service(Base):
    def test_routine_writes_brief_and_proposal(self):
        a = self.advisor()
        a.tick(1)
        items = na.inbox()
        kinds = sorted(i["kind"] for i in items)
        self.assertEqual(kinds, ["brief", "proposal"])
        brief = next(i for i in items if i["kind"] == "brief")
        self.assertIn("Gold regime", brief["body"])
        self.assertNotIn("—", brief["body"])
        self.assertEqual(na.load_state()["last_runs"]["morning"][:10], "2026-11-30")
        a.tick(2)                                           # does not run twice
        self.assertEqual(len([i for i in na.inbox() if i["kind"] == "brief"]), 1)

    def test_approved_proposal_alerts_at_entry_and_stop(self):
        a = self.advisor()
        a.run_routine("morning")
        prop = next(i for i in na.inbox() if i["kind"] == "proposal")
        na.decide(prop["id"], "approved")
        a.check_armed()                                     # price 3650 is the entry
        self.assertTrue(any(i["title"].startswith("Entry zone") for i in na.inbox()))
        a.check_armed()
        self.assertEqual(sum(i["title"].startswith("Entry zone") for i in na.inbox()), 1)

    def test_watches(self):
        a = self.advisor()
        cfg = na.load_config()
        cfg["watches"].append({"id": "w-px", "type": "price_above", "sym": "XAUUSD", "level": 3640, "on": True})
        na.save_config(cfg)
        a.cfg = na.load_config()
        a.check_watches()
        titles = [i["title"] for i in na.inbox()]
        self.assertTrue(any("above 3,640" in t for t in titles), titles)
        self.assertTrue(any(t.startswith("A setup: Short XAUUSD") for t in titles), titles)
        a.desk.roster["symbols"][0]["direction"] = "LONG"
        a.check_watches()
        self.assertTrue(any("call changed to Long" in i["title"] for i in na.inbox()))
        n = len(na.inbox())
        a.check_watches()
        self.assertEqual(len(na.inbox()), n)               # nothing new, nothing repeated
        a.desk.roster["symbols"][0].update({"direction": None, "grade": None, "status": "loading"})
        a.check_watches()                                   # desk restarting: no false "call changed"
        a.desk.roster["symbols"][0].update({"direction": "LONG", "grade": "A", "status": "ok"})
        a.check_watches()
        self.assertEqual(len(na.inbox()), n)

    def test_commands_from_the_app(self):
        a = self.advisor(datetime(2026, 11, 30, 13, 0))
        na.queue_command("run", routine="stocks")
        a.check_commands()
        brief = next(i for i in na.inbox() if i["kind"] == "brief")
        self.assertIn("Visa", brief["body"])
        a.check_commands()
        self.assertEqual(len(na.inbox()), 1)


class Api(Base):
    def test_state_config_decide(self):
        code, st = na.api("GET", "state")
        self.assertEqual(code, 200)
        self.assertIn("morning", st["meta"]["routines"])
        self.assertFalse(st["status"]["running"])
        st["config"]["memory"]["notes"] = "FP1 in phase 2"
        na.api("POST", "config", st["config"])
        self.assertEqual(na.load_config()["memory"]["notes"], "FP1 in phase 2")
        code, out = na.api("POST", "run", {"routine": "morning"})
        self.assertFalse(out["ok"])                         # not running: tells you to install
        self.assertEqual(na.api("POST", "run", {"routine": "nope"})[0], 400)
        na.api("POST", "secret", {"telegram_token": "123:abc"})
        self.assertTrue(na.api("GET", "state")[1]["secrets"]["telegram"])
        self.assertNotIn("123:abc", json.dumps(na.api("GET", "state")[1]))

    def test_installer(self):
        cmd = na.install_cmd("8899")
        self.assertIn("-EncodedCommand", cmd)
        ps = na.install_ps("8899")
        self.assertIn("Startup", ps)
        self.assertIn("Northcharts Advisor.lnk", ps)
        self.assertIn("--app=http://localhost:$app/", ps)        # opens the standalone app


if __name__ == "__main__":
    unittest.main()


class Conversation(Base):
    def test_commands_and_answers(self):
        a = self.advisor(datetime(2026, 11, 30, 15, 0))
        a.answer = lambda text: ("Short gold on a pullback to 3,660.", "rules")
        r = a.handle_message("watch gold above 3700", "app")
        self.assertIn("Watching XAUUSD above 3700", r["body"])
        self.assertTrue(any(w.get("sym") == "XAUUSD" and w.get("level") == 3700 for w in na.load_config()["watches"]))
        r = a.handle_message("remember that FTMO is in phase 2", "telegram")
        self.assertIn("FTMO is in phase 2", na.load_config()["memory"]["notes"])
        r = a.handle_message("can I trade gold today?", "app")
        self.assertEqual(r["body"], "Short gold on a pullback to 3,660.")
        kinds = [i["kind"] for i in reversed(na.inbox())]
        self.assertEqual(kinds, ["you", "reply", "you", "reply", "you", "reply"])
        self.assertTrue(all(i["read"] for i in na.inbox()))
        a.handle_message("brief me", "app")             # a manual brief keeps the scheduled slot
        self.assertTrue(any(i["kind"] == "brief" for i in na.inbox()))
        self.assertNotIn("newyork", na.load_state().get("last_runs", {}))

    def test_symbol_detection(self):
        a = self.advisor()
        syms = ["XAUUSD", "BTCUSD", "EURUSD"]
        self.assertEqual(a.symbol_in("what about bitcoin?", syms), "BTCUSD")
        self.assertEqual(a.symbol_in("EUR/USD view", syms), "EURUSD")
        self.assertIsNone(a.symbol_in("hello", syms))

    def test_rules_answer_without_claude(self):
        a = self.advisor()
        na.desk_agent_answer = lambda desk, q, sym: ""      # desk agent unreachable
        text, by = a.answer("can I trade today?")
        self.assertEqual(by, "rules")
        self.assertIn("Gold regime", text)


class AppServer(Base):
    def test_app_pages_pairing_and_chat(self):
        import http.client
        import northcharts_advisor_app as app
        adv = self.advisor()
        srv = app.serve(adv, "127.0.0.1", 0)
        port = srv.server_address[1]
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("GET", "/")
            r = c.getresponse()
            html = r.read().decode()
            self.assertEqual(r.status, 200)
            self.assertIn("Message your Advisor", html)
            c.request("GET", "/manifest.webmanifest")
            m = json.loads(c.getresponse().read())
            self.assertEqual(m["name"], "Northcharts Advisor")
            c.request("POST", "/api/chat", body=json.dumps({"text": "status"}), headers={"Content-Type": "application/json"})
            self.assertTrue(json.loads(c.getresponse().read())["ok"])
            text, src = app.CHAT.get(timeout=2)
            self.assertEqual((text, src), ("status", "app"))
            c.request("GET", "/api/thread?since=0")
            d = json.loads(c.getresponse().read())
            self.assertIn("context", d)
            # phone pairing: wrong PIN refused, right PIN gives a cookie
            c.request("POST", "/api/phone", body=json.dumps({"on": True}), headers={"Content-Type": "application/json"})
            pin = json.loads(c.getresponse().read())["pin"]
            self.assertEqual(len(pin), 6)
            c.request("POST", "/api/pair", body=json.dumps({"pin": "000000" if pin != "000000" else "111111"}),
                      headers={"Content-Type": "application/json"})
            self.assertEqual(c.getresponse().status, 403)
            c.request("POST", "/api/pair", body=json.dumps({"pin": pin}), headers={"Content-Type": "application/json"})
            r = c.getresponse()
            r.read()
            self.assertIn("nc_adv=", r.getheader("Set-Cookie"))
            c.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_remote_needs_pairing(self):
        import northcharts_advisor_app as app

        class Fake(app.Handler):
            def __init__(self):
                self.client_address = ("192.168.1.20", 5000)
                self.headers = {}
        h = Fake()
        self.assertFalse(h._paired())
        sec = na.load_secrets()
        sec["pair_tokens"] = ["tok123"]
        na.save_secrets(sec)
        h.headers = {"Cookie": "nc_adv=tok123"}
        self.assertTrue(h._paired())


class PlainText(unittest.TestCase):
    def test_markdown_becomes_chat_text(self):
        out = na.plain("**No trade.** Closed.\n#### Why\n- Break below 3620\n_Research only._")
        self.assertNotIn("**", out)
        self.assertNotIn("#", out)
        self.assertIn("• Break below 3620", out)
        self.assertNotIn("Research only", out)             # boilerplate is dropped


class DeskReplies(unittest.TestCase):
    def test_condensed_for_chat(self):
        raw = ("**No bias.**\n**Risk manager: no trade.** Market closed.\n\nGOLD SPOT: 3652. Bias NEUTRAL 6%, grade -. MTF 0% aligned.\n\n"
               "#### What the specialists found\n- **Market, bullish:** score 0.23\n\n#### What would change the view\n- Break below 3620\n\n"
               "_Research from the desk team, not personalised advice._")
        out = na.condense_desk(raw)
        self.assertIn("Risk manager: no trade.", out)
        self.assertIn("• Break below 3620", out)
        self.assertNotIn("MTF", out)
        self.assertNotIn("specialists", out)
        self.assertNotIn("personalised advice", out)
