"""Evidence layer: candle replay, sleep gaps, dead prices, verdicts, trend rule."""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="sd-test-"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import desk_proof as dp  # noqa: E402
import desk_push  # noqa: E402
import desk_trend as dt  # noqa: E402
import xauusd_trader as sd  # noqa: E402
from test_desk import SYM, T, sig, tracker  # noqa: E402


def bars(path, start=T, step=300):
    """Candles that travel through the given prices."""
    out, prev = [], path[0]
    for i, px in enumerate(path):
        out.append([start + i * step, prev, max(prev, px), min(prev, px), px])
        prev = px
    return out


class SleepGap(unittest.TestCase):
    def open_long(self):
        t = tracker()
        t.update(SYM, sig(2000), now=T)
        return t

    def test_stop_hit_while_asleep_is_minus_one_not_the_wake_up_price(self):
        t = self.open_long()
        path = [2000] * 3 + [1994, 1988, 1960, 1961]
        t.update(SYM, sig(1961), now=T + 40_000, bars=lambda: bars(path, T - 300))
        p = t.resolved[-1]
        self.assertEqual((p["outcome"], p["gross_r"], p["chk"]), ("SL", -1.0, "candles"))
        self.assertLess(p["closed"], T + 2000)

    def test_no_phantom_win_when_the_stop_went_first(self):
        t = self.open_long()
        path = [2000, 2000, 1989, 2000, 2050]
        t.update(SYM, sig(2050), now=T + 9000, bars=lambda: bars(path, T - 300))
        self.assertEqual(t.resolved[-1]["outcome"], "SL")

    def test_futures_basis_is_removed(self):
        t = self.open_long()                       # spot 2000, futures 25 higher
        path = [2025, 2025, 2030, 2041]
        t.update(SYM, sig(2016), now=T + 900, bars=lambda: bars(path, T - 300))
        self.assertEqual(t.active["state"], "runner")   # TP1 is 2015 spot, 2040 futures

    def test_ticket_nobody_can_check_is_voided_and_never_counted(self):
        t = self.open_long()
        t.update(SYM, sig(2060), now=T + 90_000, bars=lambda: [])
        self.assertEqual(t.resolved[-1]["outcome"], "VOID")
        self.assertEqual(t.perf()["n"], 0)
        self.assertFalse(dp.counted(t.resolved[-1]))

    def test_candle_outage_waits_instead_of_guessing(self):
        t = self.open_long()

        def down():
            raise OSError("no network")
        t.update(SYM, sig(1900), now=T + 4000, bars=down)
        self.assertIsNotNone(t.active)
        self.assertEqual(t.resolved, [])

    def test_pending_order_that_expired_while_asleep_is_not_filled(self):
        t = tracker()
        t.update(SYM, sig(2000, entry=1995, model="PULLBACK"), now=T)
        path = [2000] * 40 + [1980]
        t.update(SYM, sig(1980, entry=1995, model="PULLBACK"), now=T + 12_100,
                 bars=lambda: bars(path, T - 300))
        self.assertEqual(t.resolved, [])
        self.assertEqual(t.cancelled, 1)

    def test_watched_ticket_never_fetches_candles(self):
        t = self.open_long()
        for i in range(1, 20):
            t.update(SYM, sig(2001), now=T + 15 * i, bars=self.fail)


class Recheck(unittest.TestCase):
    def old(self, **kw):
        return dict({"id": 1, "opened": T, "dir": "LONG", "order": "MARKET", "entry": 2000.0,
                     "sl": 1990.0, "tp1": 2015.0, "tp2": 2030.0, "sl_dist": 10.0,
                     "outcome": "TP2", "gross_r": 2.25, "cost_r": 0.03, "r": 2.22,
                     "exit": 2100.0, "closed": T + 700_000, "grade": "A+", "acct": 2}, **kw)

    def test_phantom_win_is_corrected_and_the_first_booking_kept(self):
        t = tracker()
        t.resolved = [self.old()]
        t.save()
        self.assertEqual(t.recheck_old(bars([2000, 2000, 1985, 2100], T - 300)), 1)
        p = t.resolved[0]
        self.assertEqual((p["outcome"], p["r"], p["chk"]), ("SL", -1.03, "candles"))
        self.assertEqual(p["booked"]["r"], 2.22)
        self.assertTrue(os.path.exists(t.path + ".before-check"))
        self.assertEqual(t.recheck_old([]), 0)          # once only

    def test_trade_opened_while_the_market_was_shut_is_void(self):
        b = bars([2000, 2000], T - 600) + bars([2010, 2010], T + 50_000)
        self.assertEqual(dp.recheck(self.old(), b)["outcome"], "VOID")

    def test_booking_stands_when_the_desk_was_awake(self):
        p = self.old(outcome="SL", gross_r=-1.06, r=-1.09, exit=1989.4, closed=T + 900,
                     filled=T, mfe_r=0.2, mae_r=-1.06)
        r = dp.recheck(p, bars([2000, 2001, 1995, 1989.8, 1989], T - 300))
        self.assertEqual((r["outcome"], r["gross"]), ("SL", -1.06))

    def test_no_history_is_not_judged(self):
        self.assertIsNone(dp.recheck(self.old(), bars([2000] * 9, T + 5000)))


class DeadPrice(unittest.TestCase):
    def s(self, px):
        return {"price": px, "tradeable": True, "desk_action": {"mode": "EXECUTE"}}

    def setUp(self):
        sd.feed_state.clear()

    def test_needs_to_see_the_price_move_first(self):
        self.assertFalse(sd.feed_guard("NAS100", self.s(100), now=T, session="market"))
        self.assertTrue(sd.feed_guard("NAS100", self.s(101), now=T + 15, session="market"))

    def test_frozen_holiday_price_blocks_the_ticket(self):
        sd.feed_guard("US30", self.s(100), now=T)
        sd.feed_guard("US30", self.s(101), now=T + 15)
        s = self.s(101)
        self.assertFalse(sd.feed_guard("US30", s, now=T + 15 + sd.FROZEN_S + 1))
        self.assertFalse(s["tradeable"])
        t = tracker()
        t.update("US30", dict(sig(101), **s), now=T)
        self.assertIsNone(t.active)

    def test_exchange_session_flag_blocks_but_not_for_crypto(self):
        for sym, ok in (("NAS100", False), ("BTCUSD", True)):
            sd.feed_guard(sym, self.s(1), now=T)
            self.assertEqual(sd.feed_guard(sym, self.s(2), now=T + 15,
                                           session="out_of_session"), ok)


class Verdict(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(dp.verdict([])["k"], "early")
        self.assertEqual(dp.verdict([2.0] * 29)["k"], "early")
        self.assertEqual(dp.verdict([-1, 0.5] * 20)["k"], "losing")
        self.assertEqual(dp.verdict([1.0, -0.99] * 20)["k"], "none")
        self.assertEqual(dp.verdict([2.0, -1.0] * 20)["k"], "promising")   # good, too few
        self.assertEqual(dp.verdict([2.0, -1.0] * 40)["k"], "proven")

    def test_unproven_setup_is_paper_and_proven_one_is_take_it(self):
        def s():
            return {"grade": "A+", "tradeable": True, "desk_action": {"mode": "EXECUTE"}}
        a = s()
        dp.apply_proof(a, {"A+": dp.verdict([-1.0] * 40)})
        self.assertEqual(a["desk_action"]["mode"], "PAPER")
        self.assertTrue(a["tradeable"])                 # still logged on paper
        b = s()
        dp.apply_proof(b, {"A+": dp.verdict([2.0, -1.0] * 40)})
        self.assertEqual(b["desk_action"]["mode"], "EXECUTE")

    def test_alert_says_paper_only(self):
        s = dict(sig(2000), dp=2, desk_action={"mode": "PAPER"})
        m = desk_push.build_alert(SYM, s)
        self.assertTrue(m["title"].startswith("Paper only: XAUUSD BUY"))
        self.assertIn("not proven", m["body"])


class Governor(unittest.TestCase):
    def test_two_losses_or_a_bad_week_stop_the_desk(self):
        now = 1_800_000_000
        book = {"XAUUSD": tracker()}
        with mock.patch.dict(sd.trackers, book, clear=True):
            def add(r, at):
                book["XAUUSD"].resolved.append({"r": r, "opened": at - 9, "closed": at,
                                                "outcome": "SL", "dir": "LONG"})
            add(-0.5, now - 300)
            self.assertFalse(sd.desk_governor(now)["halted"])
            add(-0.5, now - 200)
            self.assertIn("2 losses in a row", sd.desk_governor(now)["halt_why"])
            book["XAUUSD"].resolved.clear()
            add(-6.1, sd.desk_week_start(now) + 5)
            self.assertIn("Weekly stop",
                          sd.desk_governor(sd.desk_week_start(now) + 3 * 86400)["halt_why"])


class Trend(unittest.TestCase):
    """Synthetic hourly market: a long climb, a tight range, then a breakout."""

    def market(self, tail):
        t0, px, out = 1_700_000_000 // 3600 * 3600, 1000.0, []
        for i in range(24 * 80):
            o = px
            px += 0.5 if i % 4 else -0.7
            out.append([t0 + i * 3600, o, max(o, px) + .5, min(o, px) - .5, px])
        for i in range(60):
            out.append([out[-1][0] + 3600, px, px + 1, px - 1, px])
        for c in tail:
            o = out[-1][4]
            out.append([out[-1][0] + 3600, o, max(o, c), min(o, c), c])
        return out

    def book(self, started):
        path = os.path.join(tempfile.mkdtemp(), "trend.json")
        return dt.TrendBook(path, {SYM: 0.3}, {SYM: "metal"}, started=started)

    def test_breakout_enters_and_trails_out(self):
        top = self.market([])[-1][4]
        b = self.market([top + 8, top + 30, top + 60, top + 90, top + 20, top - 40])
        n = len(b)
        book = self.book(b[-7][0])
        book.step(SYM, b[:n - 6], b[n - 7][0] + 3600)      # nothing yet
        self.assertEqual(book.pos, {})
        ev = book.step(SYM, b[:n - 5], b[n - 6][0] + 3600)
        self.assertEqual([k for k, _ in ev], ["open"])       # told at the close, not an hour later
        self.assertEqual(book.rows({SYM: b[n - 6][4]})[0]["state"], "open")
        book.step(SYM, b, b[-1][0] + 3600)
        self.assertEqual(len(book.closed), 1)
        self.assertEqual(book.closed[0]["entry"], b[n - 5][1])
        again = dt.TrendBook(book.path, {SYM: 0.3}, {SYM: "metal"})
        self.assertEqual(again.closed, book.closed)
        self.assertEqual(again.step(SYM, b, b[-1][0] + 3600), [])   # restart repeats nothing

    def test_unfinished_candle_cannot_trigger(self):
        top = self.market([])[-1][4]
        b = self.market([top + 50])
        book = self.book(b[0][0])
        book.step(SYM, b, b[-1][0] + 1800)
        self.assertEqual(book.pos, {})
        self.assertEqual(book.rows({})[0]["state"], "wait")

    def test_breakout_against_the_daily_trend_is_ignored(self):
        top = self.market([])[-1][4]
        b = self.market([top - 8, top - 9])
        book = self.book(b[0][0])
        self.assertEqual(book.step(SYM, b, b[-1][0] + 3600), [])
        self.assertTrue(all(p["dir"] == "LONG" for p in book.closed))


class Pages(unittest.TestCase):
    def test_record_lists_checked_and_first_booking(self):
        t = tracker()
        t.resolved = [{"id": 1, "dir": "LONG", "grade": "A", "opened": 1, "closed": 5, "entry": 1,
                       "exit": 2, "outcome": "SL", "r": -1.0, "booked": {"r": 2.2}},
                      {"id": 2, "dir": "LONG", "grade": "A", "opened": 1, "closed": 3, "entry": 1,
                       "exit": 2, "outcome": "TP2", "r": 2.1}]
        with mock.patch.dict(sd.trackers, {"XAUUSD": t}, clear=True):
            rows = sd.closed_tickets()
        self.assertEqual([(p["id"], p["r"], p["booked"]) for p in rows],
                         [(2, 2.1, 2.1), (1, -1.0, 2.2)])

    def test_tickets_that_cannot_be_checked_never_count(self):
        t = sd.Tracker.__new__(sd.Tracker)
        base = {"dir": "LONG", "grade": "A", "opened": 1, "closed": 2, "outcome": "TP2", "dur_min": 0}
        t.active, t.cancelled = None, 0
        t.resolved = [dict(base, id=1, r=1.5, chk="none"), dict(base, id=2, r=-1.0, chk="candles")]
        self.assertEqual((t.perf()["n"], t.perf()["total_r"]), (1, -1.0))
        with mock.patch.dict(sd.trackers, {"XAUUSD": t}, clear=True):
            self.assertEqual([p["ok"] for p in sd.closed_tickets()], [False, True])
            self.assertEqual([p["id"] for p in sd._paper_tickets()["XAUUSD"]], [2])
            self.assertEqual(sd.desk_proof.desk_groups(sd.trackers)["A"]["n"], 1)

    def test_pages_ship_with_the_desk(self):
        for f in (sd.DASH_FILE, sd.LEARN_FILE):
            with open(f, encoding="utf-8") as h:
                self.assertIn("Signal Desk", h.read())


class Refused(unittest.TestCase):
    def test_each_refusal_waits_longer_up_to_an_hour(self):
        with mock.patch.dict(sd.tv_pause, {"until": 0, "wait": 0}):
            waits = []
            for _ in range(6):
                sd.tv_refused(1000)
                waits.append(sd.tv_pause["until"] - 1000)
        self.assertEqual(waits, [300, 600, 1200, 2400, 3600, 3600])


class ChartBars(unittest.TestCase):
    BARS = [[3600 * i, 100.0, 101.0, 99.0, 100.0] for i in range(1, 5)]

    def setUp(self):
        sd.chart_cache.clear()

    def test_candles_move_to_the_brokers_price_and_are_cached(self):
        with mock.patch.dict(sd.latest, {"XAUUSD": {"price": 100.5}}), \
                mock.patch.object(sd.desk_proof, "fetch_bars", return_value=self.BARS) as f:
            a = sd.chart_bars("XAUUSD", "1h", now=1000)
            sd.chart_bars("XAUUSD", "1h", now=1100)
            self.assertEqual(f.call_count, 1)
            sd.chart_bars("XAUUSD", "1h", now=1000 + sd.CHART_TF["1h"][2] + 1)
            self.assertEqual(f.call_count, 2)
        self.assertEqual(a["bars"][-1], [14400, 100.5, 101.5, 99.5, 100.5])

    def test_a_price_far_from_the_candles_is_not_used(self):
        with mock.patch.dict(sd.latest, {"XAUUSD": {"price": 140.0}}), \
                mock.patch.object(sd.desk_proof, "fetch_bars", return_value=self.BARS):
            self.assertEqual(sd.chart_bars("XAUUSD", "1h", now=1)["bars"][-1][4], 100.0)

    def test_old_candles_stay_when_the_download_fails(self):
        with mock.patch.dict(sd.latest, {"XAUUSD": {"price": 100.0}}), \
                mock.patch.object(sd.desk_proof, "fetch_bars", side_effect=[self.BARS, OSError("down")]):
            sd.chart_bars("XAUUSD", "1h", now=1000)
            self.assertEqual(len(sd.chart_bars("XAUUSD", "1h", now=9000)["bars"]), 4)


class APlus(unittest.TestCase):
    def test_the_checklist_is_the_same_rule_as_before(self):
        import random
        rnd, hits = random.Random(1), 0
        for _ in range(20000):
            conf, q, mtf = rnd.randint(60, 90), rnd.randint(62, 90), rnd.randint(55, 100)
            al, daily, ext = rnd.random() < .9, rnd.random() < .9, rnd.uniform(0, 2.4)
            st = rnd.choice(["TRENDING", "TRENDING", "MILD TREND"])
            macro, score, d = rnd.uniform(-.3, .3), rnd.choice([-.4, .4]), rnd.choice(["LONG", "SHORT"])
            old = (conf >= 70 and q >= 72 and al and st == "TRENDING"
                   and ((score > 0) == (macro > 0) or abs(macro) < 0.05)
                   and mtf >= 68 and daily and ext < 2.0)
            new = sd.grade_for(conf, al, {"state": st, "adx": 27.0}, macro, score, d, mtf, daily, ext, q)
            hits += old
            self.assertEqual(new == "A+", old)
        self.assertGreater(hits, 500)

    def test_no_direction_is_never_a_plus(self):
        c = sd.aplus_checks(90, True, {"state": "TRENDING", "adx": 40.0}, .2, .1, "NEUTRAL", 100, True, 0.5, 90)
        self.assertEqual([x[0] for x in c if not x[1]], ["Clear direction"])


if __name__ == "__main__":
    unittest.main()
