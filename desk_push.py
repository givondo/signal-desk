"""Phone and desktop alerts for A+ "Take it" setups, sent as Web Push to the installed Signal Desk app.

Standard library only, like the rest of the desk: P-256 (ECDH and ES256 signing), HKDF and
AES-128-GCM are implemented here, following RFC 8291 (message encryption, aes128gcm) and
RFC 8292 (VAPID). The server's VAPID key pair is made on first run and kept in DATA_DIR, so
every phone or PC that turns alerts on stays subscribed across restarts and deploys.

When a setup newly reaches "Take it" (desk mode EXECUTE and tradeable after the risk governor)
at grade A+, every subscribed device gets one alert with the entry, stop and target. The same
instrument and direction is not repeated inside the cool-down (DESK_PUSH_COOLDOWN_MIN, 120 by
default). DESK_PUSH_GRADES widens the trigger (for example "A+,A"). Added 15 Dec 2026.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# ---------------------------------------------------------------- P-256

_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
      0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _jdouble(p):
    x, y, z = p
    if not y:
        return (0, 1, 0)
    yy = y * y % _P
    s = 4 * x * yy % _P
    zz = z * z % _P
    m = 3 * (x - zz) * (x + zz) % _P
    x3 = (m * m - 2 * s) % _P
    return (x3, (m * (s - x3) - 8 * yy * yy) % _P, 2 * y * z % _P)


def _jadd(p, q):
    if not p[2]:
        return q
    if not q[2]:
        return p
    z1z1 = p[2] * p[2] % _P
    z2z2 = q[2] * q[2] % _P
    u1 = p[0] * z2z2 % _P
    u2 = q[0] * z1z1 % _P
    s1 = p[1] * q[2] * z2z2 % _P
    s2 = q[1] * p[2] * z1z1 % _P
    if u1 == u2:
        return _jdouble(p) if s1 == s2 else (0, 1, 0)
    h = (u2 - u1) % _P
    r = (s2 - s1) % _P
    hh = h * h % _P
    hhh = h * hh % _P
    v = u1 * hh % _P
    x3 = (r * r - hhh - 2 * v) % _P
    return (x3, (r * (v - x3) - s1 * hhh) % _P, p[2] * q[2] * h % _P)


def _mul(k, pt):
    """k * pt for an affine point, returned affine (None for infinity)."""
    acc = (0, 1, 0)
    add = (pt[0], pt[1], 1)
    while k:
        if k & 1:
            acc = _jadd(acc, add)
        add = _jdouble(add)
        k >>= 1
    if not acc[2]:
        return None
    zi = pow(acc[2], -1, _P)
    zi2 = zi * zi % _P
    return (acc[0] * zi2 % _P, acc[1] * zi2 * zi % _P)


def _on_curve(pt):
    x, y = pt
    return 0 <= x < _P and 0 <= y < _P and (y * y - (x * x * x + _A * x + _B)) % _P == 0


def _encode_point(pt):
    return b"\x04" + pt[0].to_bytes(32, "big") + pt[1].to_bytes(32, "big")


def _decode_point(raw):
    if len(raw) != 65 or raw[0] != 4:
        raise ValueError("expected an uncompressed P-256 point")
    pt = (int.from_bytes(raw[1:33], "big"), int.from_bytes(raw[33:], "big"))
    if not _on_curve(pt):
        raise ValueError("point is not on P-256")
    return pt


def new_keypair():
    d = secrets.randbelow(_N - 1) + 1
    return d, _mul(d, _G)


def ecdh(d, peer_pt):
    shared = _mul(d, peer_pt)
    if shared is None:
        raise ValueError("bad ECDH peer key")
    return shared[0].to_bytes(32, "big")


def es256_sign(d, msg):
    """ECDSA P-256 / SHA-256, raw r||s as JWS wants it."""
    e = int.from_bytes(hashlib.sha256(msg).digest(), "big")
    while True:
        k = secrets.randbelow(_N - 1) + 1
        r = _mul(k, _G)[0] % _N
        if not r:
            continue
        s = pow(k, -1, _N) * (e + r * d) % _N
        if s:
            return r.to_bytes(32, "big") + s.to_bytes(32, "big")


# ---------------------------------------------------------------- AES-128-GCM

_SBOX = [0] * 256


def _build_sbox():
    p = q = 1
    while True:
        p = p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        _SBOX[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    _SBOX[0] = 0x63


_build_sbox()


def _xt(a):
    a <<= 1
    return (a ^ 0x1B) & 0xFF if a & 0x100 else a


def _expand(key):
    w = list(key)
    rcon = 1
    for i in range(4, 44):
        t = w[-4:]
        if i % 4 == 0:
            t = [_SBOX[t[1]] ^ rcon, _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
            rcon = _xt(rcon)
        w += [w[-16 + j] ^ t[j] for j in range(4)]
    return [w[16 * r:16 * r + 16] for r in range(11)]


def _encrypt_block(rk, block):
    s = [b ^ k for b, k in zip(block, rk[0])]
    for rnd in range(1, 11):
        s = [_SBOX[b] for b in s]
        s = [s[(i + 4 * (i % 4)) % 16] for i in range(16)]   # shift rows (column-major state)
        if rnd != 10:
            m = []
            for c in range(4):
                a = s[4 * c:4 * c + 4]
                t = a[0] ^ a[1] ^ a[2] ^ a[3]
                m += [a[i] ^ t ^ _xt(a[i] ^ a[(i + 1) % 4]) for i in range(4)]
            s = m
        s = [b ^ k for b, k in zip(s, rk[rnd])]
    return bytes(s)


def _gmul(x, y):
    r = 0
    for i in range(127, -1, -1):
        if (y >> i) & 1:
            r ^= x
        x = (x >> 1) ^ (0xE1 << 120) if x & 1 else x >> 1
    return r


def aes128gcm_encrypt(key, nonce, plaintext):
    """AES-128-GCM with a 96-bit nonce and no AAD; returns ciphertext || 16-byte tag."""
    rk = _expand(key)
    h = int.from_bytes(_encrypt_block(rk, bytes(16)), "big")
    j0 = nonce + b"\x00\x00\x00\x01"
    out = bytearray()
    ctr = 2
    for i in range(0, len(plaintext), 16):
        ks = _encrypt_block(rk, nonce + ctr.to_bytes(4, "big"))
        out += bytes(a ^ b for a, b in zip(plaintext[i:i + 16], ks))
        ctr += 1
    g = 0
    for i in range(0, len(out), 16):
        blk = bytes(out[i:i + 16]).ljust(16, b"\x00")
        g = _gmul(g ^ int.from_bytes(blk, "big"), h)
    g = _gmul(g ^ (len(out) * 8), h)   # lengths block: AAD 0 bits, ciphertext bits
    tag = (g ^ int.from_bytes(_encrypt_block(rk, j0), "big")).to_bytes(16, "big")
    return bytes(out) + tag


# ---------------------------------------------------------------- Web Push (RFC 8291 / 8292)

def b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s):
    s = s.strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _hmac(key, data):
    return hmac.new(key, data, hashlib.sha256).digest()


def encrypt_payload(payload, p256dh, auth, _as_key=None, _salt=None):
    """aes128gcm body for one subscription (single record)."""
    ua_raw = unb64u(p256dh) if isinstance(p256dh, str) else p256dh
    auth_secret = unb64u(auth) if isinstance(auth, str) else auth
    ua_pt = _decode_point(ua_raw)
    as_d, as_pt = _as_key or new_keypair()
    as_raw = _encode_point(as_pt)
    salt = _salt or secrets.token_bytes(16)
    ikm = _hmac(_hmac(auth_secret, ecdh(as_d, ua_pt)),
                b"WebPush: info\x00" + ua_raw + as_raw + b"\x01")
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b"Content-Encoding: aes128gcm\x00\x01")[:16]
    nonce = _hmac(prk, b"Content-Encoding: nonce\x00\x01")[:12]
    body = aes128gcm_encrypt(cek, nonce, payload + b"\x02")
    return salt + (4096).to_bytes(4, "big") + bytes([len(as_raw)]) + as_raw + body


def vapid_header(endpoint, d, pub_raw, sub):
    u = urllib.parse.urlsplit(endpoint)
    head = b64u(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode())
    claims = b64u(json.dumps({"aud": f"{u.scheme}://{u.netloc}",
                              "exp": int(time.time()) + 12 * 3600, "sub": sub},
                             separators=(",", ":")).encode())
    signing = f"{head}.{claims}".encode()
    jwt = f"{head}.{claims}.{b64u(es256_sign(d, signing))}"
    return f"vapid t={jwt}, k={b64u(pub_raw)}"


class Pusher:
    """Keys, subscriptions and the A+ "Take it" trigger for one desk."""

    def __init__(self, data_dir, contact=None, grades=None, cooldown_min=None, send=None):
        self.key_file = os.path.join(data_dir, "push_vapid.json")
        self.sub_file = os.path.join(data_dir, "push_subs.json")
        self.contact = contact or os.environ.get("DESK_PUSH_CONTACT",
                                                 "mailto:david.givondoh@gmail.com")
        g = grades or os.environ.get("DESK_PUSH_GRADES", "A+")
        self.grades = {x.strip() for x in g.split(",") if x.strip()}
        self.cooldown = 60 * float(cooldown_min if cooldown_min is not None
                                   else os.environ.get("DESK_PUSH_COOLDOWN_MIN", "120"))
        self._send = send or self._http_send
        self.lock = threading.Lock()
        self.was_take = {}     # sym -> direction while it is "Take it", else absent
        self.last_sent = {}    # (sym, direction) -> epoch
        self.log = []          # last alerts, newest first
        self.state_file = os.path.join(data_dir, "push_state.json")
        self._load_keys()
        self.subs = self._read(self.sub_file, [])
        # cool-down survives restarts and deploys, so a redeploy does not repeat an alert
        st = self._read(self.state_file, {})
        self.last_sent = {tuple(k.split("|", 1)): v for k, v in (st.get("last_sent") or {}).items()}
        self.log = st.get("log") or []

    # storage
    @staticmethod
    def _read(path, default):
        try:
            with open(path) as f:
                return json.load(f)
        except Exception:
            return default

    @staticmethod
    def _write(path, obj):
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(obj, f)
        os.replace(tmp, path)

    def _load_keys(self):
        k = self._read(self.key_file, None)
        if k and k.get("d"):
            self.d = int(k["d"], 16)
            self.pub = _mul(self.d, _G)
        else:
            self.d, self.pub = new_keypair()
            self._write(self.key_file, {"d": format(self.d, "064x"),
                                        "created": time.strftime("%Y-%m-%d %H:%M:%S")})
            try:
                os.chmod(self.key_file, 0o600)
            except OSError:
                pass
        self.pub_raw = _encode_point(self.pub)

    def public_key(self):
        return b64u(self.pub_raw)

    # subscriptions
    def subscribe(self, sub, label=""):
        ep = (sub or {}).get("endpoint", "")
        keys = (sub or {}).get("keys") or {}
        if not ep.startswith("https://") or not keys.get("p256dh") or not keys.get("auth"):
            raise ValueError("incomplete push subscription")
        _decode_point(unb64u(keys["p256dh"]))
        if len(unb64u(keys["auth"])) < 16:
            raise ValueError("bad auth secret")
        with self.lock:
            self.subs = [s for s in self.subs if s["endpoint"] != ep]
            self.subs.append({"endpoint": ep, "keys": {"p256dh": keys["p256dh"],
                                                       "auth": keys["auth"]},
                              "label": str(label)[:60],
                              "added": time.strftime("%Y-%m-%d %H:%M:%S")})
            self._write(self.sub_file, self.subs)
        return len(self.subs)

    def unsubscribe(self, endpoint):
        with self.lock:
            n = len(self.subs)
            self.subs = [s for s in self.subs if s["endpoint"] != endpoint]
            if len(self.subs) != n:
                self._write(self.sub_file, self.subs)
        return len(self.subs)

    def status(self, endpoint=None):
        with self.lock:
            return {"devices": len(self.subs),
                    "this_device": bool(endpoint) and any(s["endpoint"] == endpoint
                                                          for s in self.subs),
                    "grades": sorted(self.grades), "cooldown_min": self.cooldown / 60,
                    "recent": self.log[:10]}

    # sending
    def _http_send(self, endpoint, body, headers):
        req = urllib.request.Request(endpoint, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception:
            return 0

    def send_all(self, msg, only=None):
        payload = json.dumps(msg, separators=(",", ":")).encode()[:3000]
        with self.lock:
            subs = [s for s in self.subs if only is None or s["endpoint"] == only]
        sent, gone = 0, []
        for s in subs:
            try:
                body = encrypt_payload(payload, s["keys"]["p256dh"], s["keys"]["auth"])
                headers = {"TTL": "1800", "Urgency": "high",
                           "Content-Encoding": "aes128gcm",
                           "Content-Type": "application/octet-stream",
                           "Topic": (msg.get("tag") or "signal-desk")[:32].replace(" ", "-"),
                           "Authorization": vapid_header(s["endpoint"], self.d,
                                                         self.pub_raw, self.contact)}
                code = self._send(s["endpoint"], body, headers)
            except Exception:
                code = 0
            if code in (404, 410):
                gone.append(s["endpoint"])
            elif 200 <= code < 300:
                sent += 1
        for ep in gone:
            self.unsubscribe(ep)
        return sent

    def send_async(self, msg):
        threading.Thread(target=self.send_all, args=(msg,), daemon=True).start()

    def announce(self, msg):
        """Send one ready-made alert (trend trades) and keep it in the recent list."""
        self.log.insert(0, {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "title": msg["title"],
                            "body": msg["body"], "devices": len(self.subs)})
        del self.log[20:]
        if self.subs:
            self.send_async(msg)

    # trigger
    def is_take(self, sig):
        a = sig.get("desk_action") or {}
        return (sig.get("status") == "ok" and a.get("mode") in ("EXECUTE", "PAPER")
                and bool(sig.get("tradeable")) and sig.get("grade") in self.grades
                and sig.get("direction") in ("LONG", "SHORT"))

    def check(self, sym, sig, now=None):
        """Call after every poll of one instrument. Returns the alert if one was sent."""
        now = time.time() if now is None else now
        if not self.is_take(sig):
            self.was_take.pop(sym, None)
            return None
        direction = sig["direction"]
        if self.was_take.get(sym) == direction:
            return None
        self.was_take[sym] = direction
        last = self.last_sent.get((sym, direction))
        if last is not None and now - last < self.cooldown:
            return None
        self.last_sent[(sym, direction)] = now
        msg = build_alert(sym, sig)
        self.log.insert(0, {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "title": msg["title"],
                            "body": msg["body"], "devices": len(self.subs)})
        del self.log[20:]
        try:
            self._write(self.state_file, {"last_sent": {f"{k[0]}|{k[1]}": v for k, v in
                                                        self.last_sent.items()},
                                          "log": self.log})
        except OSError:
            pass
        if self.subs:
            self.send_async(msg)
        return msg


def test_alert():
    return {"title": "Signal Desk alerts are on",
            "body": "You will get one like this for each A+ setup and trend trade.",
            "tag": "test", "url": "/", "ts": int(time.time())}


def _fmt(v, dp):
    if v is None:
        return "-"
    return f"{v:,.{dp}f}"


def trend_alert(kind, sym, p, off, dp):
    side = "BUY" if p["dir"] == "LONG" else "SELL"
    if kind == "open":
        title = f"Paper only: {sym} {side} · trend trade"
        body = (f"Entry {_fmt(p['entry'] + off, dp)} · Stop {_fmt(p['stop'] + off, dp)} · "
                "no target, the stop follows price")
    else:
        title = f"Trend trade closed: {sym} {p['r']:+.1f}R"
        body = f"Out at {_fmt(p['exit'] + off, dp)} · paper trade"
    return {"title": title, "body": body, "tag": f"trend-{sym}", "url": f"/?sym={sym}",
            "sym": sym, "ts": int(time.time())}


def build_alert(sym, sig):
    dp = sig.get("dp") if sig.get("dp") is not None else 2
    lv = sig.get("levels") or {}
    side = "BUY" if sig["direction"] == "LONG" else "SELL"
    body = (f"Entry {_fmt(lv.get('entry'), dp)} · Stop {_fmt(lv.get('sl'), dp)} · "
            f"Target {_fmt(lv.get('tp2'), dp)}")
    try:
        risk = abs(lv["entry"] - lv["sl"])
        if risk:
            body += f" · 1:{abs(lv['tp2'] - lv['entry']) / risk:.1f}"
    except (KeyError, TypeError):
        pass
    paper = (sig.get("desk_action") or {}).get("mode") == "PAPER"
    body += f"\nNow {_fmt(sig.get('price'), dp)}"
    if paper:
        body += " · not proven yet, don't risk real money"
    return {"title": f"{'Paper only' if paper else 'Take it'}: {sym} {side} · {sig.get('grade')}",
            "body": body, "tag": f"take-{sym}", "url": f"/?sym={sym}",
            "sym": sym, "ts": int(time.time())}
