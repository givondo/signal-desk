"""Adds local desktop mode to Northcharts: no sign-in for requests from this computer.

Turned on only when NORTHCHART_LOCAL=1. The server then listens on 127.0.0.1 only,
so nothing on the network can reach it, and every request is treated as the desk owner.
"""
import io

p = "xauusd_trader.py"
s = io.open(p, encoding="utf-8").read()

old_bind = 'srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)'
new_bind = ('srv = ThreadingHTTPServer(("127.0.0.1" if os.environ.get("NORTHCHART_LOCAL") == "1" else "0.0.0.0", PORT), Handler)')
assert s.count(old_bind) == 1, "bind line not found"
s = s.replace(old_bind, new_bind)

old_id = '''    def _identify(self):
        acc = accounts_service()
'''
new_id = '''    def _identify(self):
        acc = accounts_service()
        if os.environ.get("NORTHCHART_LOCAL") == "1":          # local desktop mode: no sign-in
            own = acc.owner()
            if own:
                return own, "basic"
            return {"uid": "owner", "email": "", "name": "", "role": "owner", "verified": True}, "open"
'''
assert s.count(old_id) == 1, "_identify not found"
s = s.replace(old_id, new_id)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("local mode added")
