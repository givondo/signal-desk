import json
import math
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import northchart_playbook as pb  # noqa: E402


def acct(**kw):
    a = {"id": "X", "name": "X", "firm": "FundingPips", "size": 25000, "phase": "Phase 1",
         "balance": 25000, "equity": 25000, "day_start": 25000}
    a.update(kw)
    return a


class Ladder(unittest.TestCase):
    def test_steps(self):
        self.assertEqual(pb.ladder_step(0.0)["mult"], 1.0)
        self.assertEqual(pb.ladder_step(0.24)["mult"], 1.0)
        self.assertEqual(pb.ladder_step(0.25)["mult"], 0.5)
        self.assertEqual(pb.ladder_step(0.6)["mult"], 0.25)
        self.assertEqual(pb.ladder_step(0.8)["mult"], 0.0)
        self.assertEqual(pb.ladder_step(5)["mult"], 0.0)


class AccountState(unittest.TestCase):
    def test_fresh_fundingpips(self):
        s = pb.account_state(acct())
        # daily floor 25,000 - 3% = 24,250; static floor 25,000 - 6% = 23,500; daily binds
        self.assertEqual(s["floor"], 24250)
        self.assertEqual(s["binding"], "daily")
        self.assertEqual(s["headroom"], 750)
        self.assertEqual(s["trades_left"], 12)          # 750 / 62.50
        self.assertEqual(s["risk_per_trade_usd"], 62.5)
        self.assertEqual(s["ladder"]["mult"], 1.0)

    def test_fundingpips_daily_uses_higher_of_balance_and_equity(self):
        s = pb.account_state(acct(balance=25500, equity=26000, day_start=25500))
        self.assertEqual(s["daily_floor"], 26000 - 750)

    def test_ftmo_daily_uses_start_balance(self):
        s = pb.account_state(acct(firm="FTMO", balance=25500, equity=26000, day_start=25500))
        self.assertEqual(s["daily_floor"], 25500 - 1250)

    def test_ladder_cuts_size_and_prebuy(self):
        # 6% max = 1,500. Down 800 -> 53% used -> quarter size, pre-buy
        s = pb.account_state(acct(balance=24200, equity=24200, day_start=24200))
        self.assertEqual(s["ladder"]["mult"], 0.25)
        self.assertTrue(s["prebuy"])
        self.assertAlmostEqual(s["risk_per_trade_usd"], 62.5 * 0.25, places=1)
        self.assertEqual(s["binding"], "maximum")

    def test_breached(self):
        s = pb.account_state(acct(balance=23400, equity=23400, day_start=23400))
        self.assertLessEqual(s["headroom"], 0)
        self.assertEqual(s["ladder"]["mult"], 0.0)
        self.assertEqual(s["trades_left"], 0)

    def test_target_progress(self):
        s = pb.account_state(acct(equity=25750, balance=25750, day_start=25750))
        self.assertEqual(s["target"]["level"], 26500)
        self.assertAlmostEqual(s["target"]["progress"], 0.5)

    def test_room_combines_accounts(self):
        room = pb.risk_room([dict(a, phase="Phase 1") for a in pb.DEFAULT_ACCOUNTS])
        self.assertEqual(room["combined_risk_usd"], 5 * 62.5)
        self.assertEqual(room["trading"], 5)
        self.assertEqual(room["tightest"], "FundingPips 1")
        self.assertEqual(room["losses_before_first_breach"], 12)


class EdgeStats(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(pb.edge_stats([])["verdict"], "No trades yet")

    def test_plan_sample(self):
        e = pb.edge_stats(pb.plan_rs())
        self.assertEqual(e["n"], 100)
        self.assertAlmostEqual(e["win_rate"], 0.45)
        self.assertAlmostEqual(e["expectancy_r"], 0.35, places=6)
        self.assertAlmostEqual(e["payoff"], 2.0)
        self.assertAlmostEqual(e["kelly"], 0.45 - 0.55 / 2, places=6)
        self.assertAlmostEqual(e["profit_factor"], 90 / 55, places=3)
        self.assertGreater(e["p_edge_positive"], 0.9)
        self.assertIn(e["verdict"], ("Validated", "Edge looks real", "Promising, not proven"))

    def test_losing_record(self):
        e = pb.edge_stats([-1, -1, 0.5, -1, 1] * 6)
        self.assertEqual(e["verdict"], "No edge yet")

    def test_too_early(self):
        self.assertEqual(pb.edge_stats([2, -1, 2])["verdict"], "Too early")

    def test_ci_contains_mean(self):
        rng = random.Random(3)
        rs = [rng.choice([2.0, -1.0, -1.0, 1.5]) for _ in range(60)]
        e = pb.edge_stats(rs)
        self.assertLessEqual(e["ci95"][0], e["expectancy_r"])
        self.assertGreaterEqual(e["ci95"][1], e["expectancy_r"])


class PassOdds(unittest.TestCase):
    def test_sure_winner_always_passes(self):
        o = pb.pass_odds([1.0], 1.0, 6, 6, 3, sims=200)
        self.assertEqual(o["pass"], 1.0)
        self.assertEqual(o["median_trades"], 6)

    def test_sure_loser_always_fails(self):
        o = pb.pass_odds([-1.0], 1.0, 6, 6, 3, sims=200, daily_stop_pct=None)
        self.assertEqual(o["fail"], 1.0)

    def test_plan_edge_beats_coin_flip(self):
        o = pb.pass_odds(pb.plan_rs(), 0.25, 6, 6, 3, sims=800)
        self.assertGreater(o["pass"], 0.6)
        self.assertAlmostEqual(o["pass"] + o["fail"] + o["open"], 1.0, places=2)

    def test_deterministic(self):
        a = pb.pass_odds(pb.plan_rs(), 0.5, 6, 6, 3, sims=300, seed=5)
        b = pb.pass_odds(pb.plan_rs(), 0.5, 6, 6, 3, sims=300, seed=5)
        self.assertEqual(a["pass"], b["pass"])

    def test_table_covers_every_firm(self):
        t = pb.pass_table(pb.plan_rs())
        self.assertEqual({r["firm"] for r in t}, set(pb.FIRMS))
        for r in t:
            self.assertEqual(set(r["odds"]), {"0.25", "0.5", "1.0"})


class Regime(unittest.TestCase):
    def test_short_history(self):
        self.assertEqual(pb.regime([1, 2, 3])["verdict"], "Not enough history")

    def test_uptrend(self):
        cs = [100 * math.exp(0.001 * i) for i in range(300)]
        g = pb.regime(cs)
        self.assertEqual(g["favoured"], "LONG")
        self.assertEqual(g["trend"], 4)
        self.assertTrue(g["above_ma200"])

    def test_downtrend(self):
        g = pb.regime([100 * math.exp(-0.001 * i) for i in range(300)])
        self.assertEqual(g["favoured"], "SHORT")
        self.assertEqual(g["trend"], -4)

    def test_high_volatility_halves_size(self):
        rng = random.Random(1)
        cs, p = [], 100.0
        for i in range(300):
            p *= math.exp(rng.gauss(0, 0.005 if i < 280 else 0.04))
            cs.append(p)
        g = pb.regime(cs)
        self.assertGreaterEqual(g["vol_percentile"], 0.8)
        self.assertEqual(g["vol_mult"], 0.5)


class StoreTests(unittest.TestCase):
    def test_defaults_and_update(self):
        with tempfile.TemporaryDirectory() as d:
            st = pb.Store(os.path.join(d, "x", "acc.json"))
            self.assertEqual(len(st.load()), 5)
            st.update("FP1", {"equity": "24900", "phase": "Phase 1"})
            again = pb.Store(st.path).load()
            fp1 = next(a for a in again if a["id"] == "FP1")
            self.assertEqual(fp1["equity"], 24900)
            self.assertEqual(fp1["phase"], "Phase 1")

    def test_rejects_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            st = pb.Store(os.path.join(d, "acc.json"))
            with self.assertRaises(ValueError):
                st.update("FP1", {"equity": "lots"})
            with self.assertRaises(ValueError):
                st.update("FP1", {"phase": "Moon"})
            with self.assertRaises(ValueError):
                st.update("FP1", {"owner": "me"})
            with self.assertRaises(ValueError):
                st.update("NOPE", {"equity": 1})


class PayloadTests(unittest.TestCase):
    def test_payload_shape_and_json(self):
        cs = [100 * math.exp(0.0005 * i) for i in range(300)]
        p = pb.payload(pb.DEFAULT_ACCOUNTS, [], "your journal", cs)
        self.assertIn("plan's assumptions", p["edge_sample"])
        self.assertEqual(len(p["principles"]), 8)
        for pr in p["principles"]:
            self.assertTrue(pr["source"].startswith("https://"))
        json.dumps(p)

    def test_page_has_no_long_dashes(self):
        import northchart_playbook_page as page
        self.assertNotIn("–", page.PAGE)
        self.assertNotIn("—", page.PAGE)
        for pr in pb.PRINCIPLES:
            for v in pr.values():
                self.assertNotIn("–", v)
                self.assertNotIn("—", v)


if __name__ == "__main__":
    unittest.main()
