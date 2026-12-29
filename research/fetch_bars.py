"""Download the price history the tests use (Yahoo: 5m 60 days, 1h 2 years, 1d 5 years)."""
import gzip
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

SYMS = {"XAUUSD": "GC=F", "XAGUSD": "SI=F", "BTCUSD": "BTC-USD", "ETHUSD": "ETH-USD",
        "SOLUSD": "SOL-USD", "XRPUSD": "XRP-USD", "EURUSD": "EURUSD=X", "GBPUSD": "GBPUSD=X",
        "AUDUSD": "AUDUSD=X", "NZDUSD": "NZDUSD=X", "USDJPY": "USDJPY=X", "USDCAD": "USDCAD=X",
        "US30": "YM=F", "NAS100": "NQ=F", "USOIL": "CL=F", "DXY": "DX-Y.NYB"}
out = {}
for k, y in SYMS.items():
    for iv, rg in (("5m", "60d"), ("1h", "730d"), ("1d", "5y")):
        u = ("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(y)
             + f"?interval={iv}&range={rg}")
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
        r = json.load(urllib.request.urlopen(req, timeout=40))["chart"]["result"][0]
        q = r["indicators"]["quote"][0]
        rows = zip(r["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"])
        out[f"{k}|{iv}"] = [list(x) for x in rows if None not in x[1:5]]
        print(k, iv, len(out[f"{k}|{iv}"]))
        time.sleep(0.4)
with gzip.open(os.path.join(HERE, "bars.json.gz"), "wt") as f:
    json.dump(out, f)
