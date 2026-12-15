"""A+ "Take it" alerts (desk_push): crypto vectors, the trigger and subscriptions. No network.

Run: python -m unittest discover -s tests
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import desk_push as dp  # noqa: E402


def take_sig(direction="SHORT", grade="A+", mode="EXECUTE", tradeable=True):
    return {"status": "ok", "direction": direction, "grade": grade, "tradeable": tradeable,
            "desk_action": {"mode": mode}, "confidence": 87, "price": 31.21, "dp": 2,
            "levels": {"entry": 31.20, "sl": 31.55, "tp1": 30.85, "tp2": 30.40}}


class Crypto(unittest.TestCase):
    def test_aes_fips197_vector(self):
        rk = dp._expand(bytes.fromhex("000102030405060708090a0b0c0d0e0f"))
        out = dp._encrypt_block(rk, bytes.fromhex("00112233445566778899aabbccddeeff"))
        self.assertEqual(out.hex(), "69c4e0d86a7b0430d8cdb78070b4c55a")

    def test_gcm_nist_case_3(self):
        k = bytes.fromhex("feffe9928665731c6d6a8f9467308308")
        iv = bytes.fromhex("cafebabefacedbaddecaf888")
        p = bytes.fromhex("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72"
                          "1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255")
        want = ("42831ec2217774244b7221b784d0d49ce3aa212f2c02a4e035c17e2329aca12e"
                "21d514b25466931c7d8f6a5aac84aa051ba30b396a0aac973d58e091473f5985"
                "4d5c2af327cd64a62cf35abd2ba6fab4")
        self.assertEqual(dp.aes128gcm_encrypt(k, iv, p).hex(), want)

    def test_ecdh_is_symmetric_and_keys_on_curve(self):
        a, pa = dp.new_keypair()
        b, pb = dp.new_keypair()
        self.assertTrue(dp._on_curve(pa) and dp._on_curve(pb))
        self.assertEqual(dp.ecdh(a, pb), dp.ecdh(b, pa))

    def test_rejects_point_off_curve(self):
        with self.assertRaises(ValueError):
            dp._decode_point(b"\x04" + bytes(63) + b"\x01")

    def test_round_trip_with_reference_library_when_present(self):
        try:
            import http_ece
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric import ec
        except ImportError:
            self.skipTest("cryptography/http_ece not installed")
        ua = ec.generate_private_key(ec.SECP256R1())
        raw = ua.public_key().public_bytes(serialization.Encoding.X962,
                                           serialization.PublicFormat.UncompressedPoint)
        auth = os.urandom(16)
        msg = json.dumps(dp.build_alert("XAGUSD", take_sig())).encode()
        body = dp.encrypt_payload(msg, dp.b64u(raw), dp.b64u(auth))
        self.assertEqual(http_ece.decrypt(body, private_key=ua, auth_secret=auth,
                                          version="aes128gcm"), msg)


class Trigger(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="sd-push-")
        self.sent = []
        self.p = dp.Pusher(self.dir, grades="A+", cooldown_min=120,
                           send=lambda ep, body, h: self.sent.append((ep, h)) or 201)
        self.p.send_async = self.p.send_all   # synchronous in tests
        _, pub = dp.new_keypair()
        self.sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/x1",
                    "keys": {"p256dh": dp.b64u(dp._encode_point(pub)),
                             "auth": dp.b64u(os.urandom(16))}}
        self.p.subscribe(self.sub, "phone")

    def test_alerts_once_when_a_plus_turns_take_it(self):
        self.assertIsNone(self.p.check("XAGUSD", take_sig(mode="PREPARE"), now=1000))
        msg = self.p.check("XAGUSD", take_sig(), now=1015)
        self.assertEqual(msg["title"], "Take it: XAGUSD SELL · A+")
        self.assertIn("Entry 31.20 · Stop 31.55 · Target 30.40", msg["body"])
        self.assertIsNone(self.p.check("XAGUSD", take_sig(), now=1030))   # still the same setup
        self.assertEqual(len(self.sent), 1)
        h = self.sent[0][1]
        self.assertEqual(h["Content-Encoding"], "aes128gcm")
        self.assertTrue(h["Authorization"].startswith("vapid t="))

    def test_grade_a_and_watch_only_do_not_alert(self):
        self.assertIsNone(self.p.check("BTCUSD", take_sig(grade="A"), now=1000))
        self.assertIsNone(self.p.check("US30", take_sig(tradeable=False), now=1000))
        self.assertIsNone(self.p.check("US30", take_sig(mode="CAUTION"), now=1000))
        self.assertEqual(self.sent, [])

    def test_cooldown_blocks_flapping_but_not_a_new_direction(self):
        self.p.check("XAUUSD", take_sig(), now=0 + 10_000)
        self.p.check("XAUUSD", take_sig(mode="PREPARE"), now=10_015)
        self.assertIsNone(self.p.check("XAUUSD", take_sig(), now=10_030))      # flapped back
        self.assertIsNotNone(self.p.check("XAUUSD", take_sig("LONG"), now=10_045))
        self.p.check("XAUUSD", take_sig(mode="PREPARE"), now=10_060)
        self.assertIsNotNone(self.p.check("XAUUSD", take_sig(), now=10_000 + 7300))
        self.assertEqual(len(self.sent), 3)

    def test_cooldown_survives_restart(self):
        self.p.check("XAUUSD", take_sig(), now=5000)
        again = dp.Pusher(self.dir, grades="A+", cooldown_min=120,
                          send=lambda *a: self.sent.append(a) or 201)
        self.assertEqual(again.public_key(), self.p.public_key())
        self.assertIsNone(again.check("XAUUSD", take_sig(), now=5100))

    def test_expired_subscription_is_dropped(self):
        self.p._send = lambda ep, body, h: 410
        self.p.check("XAUUSD", take_sig(), now=1000)
        self.assertEqual(self.p.status()["devices"], 0)

    def test_subscribe_validates(self):
        with self.assertRaises(ValueError):
            self.p.subscribe({"endpoint": "http://x", "keys": {}})
        self.assertEqual(self.p.subscribe(self.sub), 1)   # same endpoint replaces, no duplicate
        self.assertTrue(self.p.status(self.sub["endpoint"])["this_device"])


class Wiring(unittest.TestCase):
    def test_service_worker_handles_push_and_click(self):
        import desk_pwa
        sw = desk_pwa.asset("/sw.js")[1]
        self.assertIn(b"addEventListener('push'", sw)
        self.assertIn(b"notificationclick", sw)


if __name__ == "__main__":
    unittest.main()
