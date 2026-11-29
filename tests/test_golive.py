"""Going live for many people: open sign-up, each member's own Playbook accounts, owner-only Advisor,
safe sign-in redirects and a lockout that cannot be dodged with a forged address."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_accounts import Client  # noqa: E402
from test_agent import DeskServer, sd, seed  # noqa: E402

import northchart_accounts as na  # noqa: E402
import northchart_playbook as npb  # noqa: E402


class GoLive(unittest.TestCase):
    def setUp(self):
        seed()
        self.dir = tempfile.mkdtemp(prefix="nc-live-")
        self._saved = sd._accounts
        sd._accounts = na.Accounts(self.dir, lambda: "trader", lambda: "desk-pass-123")
        sd._user_journals.clear()
        sd._playbook_cache.clear()
        os.environ["NORTHCHART_SIGNUP"] = "open"

    def tearDown(self):
        os.environ.pop("NORTHCHART_SIGNUP", None)
        sd._accounts = self._saved
        sd._user_journals.clear()
        sd._playbook_cache.clear()
        sd.enter_user(None)

    def owner_and_member(self, s):
        o = Client(s.port)
        st, out, _ = o.req("POST", "/api/auth/setup", {"email": "owner@example.com", "name": "Owner",
                                                         "password": "a-long-owner-pass", "legacy_password": "desk-pass-123"})
        self.assertEqual(st, 200, out)
        m = Client(s.port)
        st, out, _ = m.req("POST", "/api/auth/signup", {"email": "ann@example.com", "name": "Ann",
                                                         "password": "member-pass-long"})
        self.assertEqual(st, 200, out)
        self.assertEqual(out["user"]["role"], "member")
        return o, m

    def test_members_get_their_own_playbook(self):
        with DeskServer() as s:
            o, m = self.owner_and_member(s)
            st, pb, _ = m.req("GET", "/api/playbook")
            self.assertEqual(pb["risk_room"]["accounts"], [])           # nobody else's accounts
            st, pb, _ = m.req("POST", "/api/playbook/account", {"action": "add", "firm": "FTMO", "size": 50000})
            self.assertEqual(st, 200, pb)
            self.assertEqual([a["firm"] for a in pb["risk_room"]["accounts"]], ["FTMO"])
            st, out, _ = m.req("POST", "/api/playbook/account", {"action": "add", "firm": "Nope", "size": 50000})
            self.assertEqual(st, 400)
            st, pb_o, _ = o.req("GET", "/api/playbook?fresh=1")
            self.assertNotIn("FTMO1", [a["id"] for a in pb_o["risk_room"]["accounts"]])
            aid = pb["risk_room"]["accounts"][0]["id"]
            st, pb, _ = m.req("POST", "/api/playbook/account", {"action": "remove", "id": aid})
            self.assertEqual(pb["risk_room"]["accounts"], [])

    def test_advisor_is_per_user(self):
        with DeskServer() as s:
            o, m = self.owner_and_member(s)
            o.req("POST", "/api/advisor/config", {"memory": {"notes": "owner secret note"}})
            st, out, _ = m.req("GET", "/api/advisor/state")
            self.assertEqual(st, 200)
            self.assertNotIn("owner secret note", str(out))
            st, out, _ = m.req("GET", "/advisor/install.cmd")
            self.assertEqual(st, 403)

    def test_safe_next(self):
        for bad in ("//evil.example", "/\\evil.example", "https://evil.example", "javascript:alert(1)", "/\x00x", ""):
            self.assertEqual(sd.safe_next(bad), "/", bad)
        self.assertEqual(sd.safe_next("/journal?x=1"), "/journal?x=1")

    def test_forged_forwarding_headers_are_ignored(self):
        class H(sd.Handler):
            def __init__(self, peer, headers):
                self.client_address = (peer, 1)
                self.headers = headers
        self.assertEqual(H("203.0.113.9", {"X-Forwarded-For": "1.2.3.4"})._client_ip(), "203.0.113.9")
        self.assertEqual(H("127.0.0.1", {"X-Forwarded-For": "1.2.3.4"})._client_ip(), "1.2.3.4")


class StoreRules(unittest.TestCase):
    def test_add_remove_and_limits(self):
        p = os.path.join(tempfile.mkdtemp(), "pb.json")
        st = npb.Store(p, defaults=[])
        self.assertEqual(st.load(), [])
        st.add("FundingPips", 25000)
        st.add("FundingPips", 10000)
        names = [a["name"] for a in st.load()]
        self.assertEqual(names, ["FundingPips", "FundingPips 2"])
        with self.assertRaises(ValueError):
            st.add("FundingPips", 12345)
        st.remove(st.load()[0]["id"])
        self.assertEqual(len(st.load()), 1)
        owner = npb.Store(os.path.join(tempfile.mkdtemp(), "o.json"))
        self.assertEqual(len(owner.load()), 5)                      # the owner's plan until first save


if __name__ == "__main__":
    unittest.main()
