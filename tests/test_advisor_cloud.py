"""The cloud Advisor: every user gets their own Advisor on the server, linked to the official Telegram bot."""

import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_accounts import Client  # noqa: E402
from test_agent import DeskServer, sd, seed  # noqa: E402

import northchart_accounts as nacc  # noqa: E402
import northcharts_advisor as nadv  # noqa: E402


class CloudAdvisor(unittest.TestCase):
    def setUp(self):
        seed()
        self.dir = tempfile.mkdtemp(prefix="nc-cloud-")
        self._saved = sd._accounts, sd.DATA_DIR, sd.ADVISOR_HUB
        sd._accounts = nacc.Accounts(self.dir, lambda: "trader", lambda: "desk-pass-123")
        sd.DATA_DIR = self.dir
        sd._user_journals.clear()
        sd._playbook_cache.clear()
        os.environ["NORTHCHART_SIGNUP"] = "open"
        os.environ["NORTHCHART_TELEGRAM_BOT"] = "NorthchartsBot"

    def tearDown(self):
        os.environ.pop("NORTHCHART_SIGNUP", None)
        os.environ.pop("NORTHCHART_TELEGRAM_BOT", None)
        sd._accounts, sd.DATA_DIR, sd.ADVISOR_HUB = self._saved
        sd._user_journals.clear()
        sd._playbook_cache.clear()
        sd.enter_user(None)

    def people(self, s):
        o = Client(s.port)
        st, out, _ = o.req("POST", "/api/auth/setup", {"email": "owner@example.com", "name": "Owner One",
                                                         "password": "a-long-owner-pass", "legacy_password": "desk-pass-123"})
        self.assertEqual(st, 200, out)
        m = Client(s.port)
        st, out, _ = m.req("POST", "/api/auth/signup", {"email": "ann@example.com", "name": "Ann Wanjiru",
                                                         "password": "member-pass-long"})
        self.assertEqual(st, 200, out)
        return o, m

    def test_each_user_gets_their_own_advisor(self):
        with DeskServer() as s:
            sd.ADVISOR_HUB = nadv.Hub(s.port, sd.INTERNAL_TOKEN, sd._accounts, self.dir, sd._accounts.user_dir)
            o, m = self.people(s)
            st, d, _ = m.req("GET", "/api/advisor/state")
            self.assertEqual(st, 200, d)
            self.assertEqual(d["mode"], "cloud")
            self.assertTrue(d["status"]["running"])
            self.assertNotIn("FundingPips", json.dumps(d["config"]["memory"]))      # not the owner's rules
            self.assertEqual(d["config"]["profile"]["name"], "Ann Wanjiru")
            st, d2, _ = o.req("GET", "/api/advisor/state")
            self.assertIn("FundingPips", json.dumps(d2["config"]["memory"]))
            m.req("POST", "/api/advisor/config", {"memory": {"rules": ["Only trade gold"], "notes": "Ann's note"}})
            st, d2, _ = o.req("GET", "/api/advisor/state")
            self.assertNotIn("Ann's note", json.dumps(d2))                             # kept apart
            st, th, _ = m.req("GET", "/api/advisor/thread?since=0")
            self.assertEqual(th["items"][0]["title"], "Your Advisor is on")
            self.assertIn("context", th)
            st, out, _ = m.req("POST", "/api/advisor/chat", {"text": "watch gold above 3700"})
            self.assertTrue(out["ok"])
            u, text, src = sd.ADVISOR_HUB.chat.get(timeout=2)
            self.assertEqual((u["email"], text, src), ("ann@example.com", "watch gold above 3700", "app"))
            st, out, _ = m.req("POST", "/api/advisor/phone", {"on": True})
            self.assertEqual(st, 403)                                                  # PC-only settings
            self.assertEqual(len(sd.ADVISOR_HUB.users()), 2)

    def test_internal_token_reads_as_the_user(self):
        with DeskServer() as s:
            o, m = self.people(s)
            ann = sd._accounts.by_email("ann@example.com")
            desk = nadv.Desk(f"http://127.0.0.1:{s.port}", {"X-NC-Internal": sd.INTERNAL_TOKEN, "X-NC-User": ann["uid"]})
            pb = desk.get("/api/playbook")
            self.assertEqual(pb["risk_room"]["accounts"], [])
            bad = nadv.Desk(f"http://127.0.0.1:{s.port}", {"X-NC-Internal": "wrong", "X-NC-User": ann["uid"]})
            self.assertIsNone(bad.safe("/api/playbook"))

    def test_telegram_linking(self):
        with DeskServer() as s:
            hub = nadv.Hub(s.port, sd.INTERNAL_TOKEN, sd._accounts, self.dir, sd._accounts.user_dir)
            o, m = self.people(s)
            ann = sd._accounts.by_email("ann@example.com")
            with nadv.user_root(sd._accounts.user_dir(ann)):
                nadv.ensure_started("Ann Wanjiru", False)
            link = hub.link_code(ann)
            self.assertTrue(link["url"].startswith("https://t.me/NorthchartsBot?start="))
            code = link["url"].rsplit("=", 1)[1]
            sent = []
            old = nadv.telegram_call
            nadv.telegram_call = lambda tok, method, params, timeout=20: sent.append((method, params)) or {"ok": True}
            try:
                d = hub._links()
                hub._handle_update("t", {"update_id": 1, "message": {"chat": {"id": 555, "first_name": "Ann"},
                                                                       "text": "/start " + code}}, d)
                hub._save_links(d)
                self.assertEqual(d["chats"]["555"], ann["uid"])
                self.assertIn("Linked, Ann", sent[-1][1]["text"])
                with nadv.user_root(sd._accounts.user_dir(ann)):
                    self.assertEqual(nadv.load_config()["channels"]["telegram"]["chat_id"], "555")
                hub._handle_update("t", {"update_id": 2, "message": {"chat": {"id": 555}, "text": "status"}}, d)
                u, text, src = hub.chat.get(timeout=2)
                self.assertEqual((u["uid"], text, src), (ann["uid"], "status", "telegram"))
                hub._handle_update("t", {"update_id": 3, "message": {"chat": {"id": 999}, "text": "hi"}}, d)
                self.assertIn("not linked", sent[-1][1]["text"])
            finally:
                nadv.telegram_call = old


if __name__ == "__main__":
    unittest.main()
