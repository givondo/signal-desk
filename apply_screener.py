"""Wires the Screener into Northcharts: route, API, nav link and app shortcut. Safe to run twice."""
import io


def edit(path, old, new):
    s = io.open(path, encoding="utf-8").read()
    if new.strip() in s:
        return print(path, "already done")
    assert s.count(old) == 1, (path, old[:50])
    io.open(path, "w", encoding="utf-8", newline="").write(s.replace(old, new))
    print(path, "updated")


a = '        elif parsed.path in ("/journal", "/journal/"):\n'
edit("xauusd_trader.py", a, '''        elif parsed.path in ("/screener", "/screener/"):
            import northchart_screener
            import northchart_ui
            self._send(northchart_ui.inject(northchart_screener.PAGE.encode("utf-8"), "screener"),
                       "text/html; charset=utf-8")
        elif parsed.path == "/api/screener":
            import northchart_screener
            self._send(json.dumps(northchart_screener.cached_screen()).encode(), "application/json")
''' + a)
a = '    "journal": ("Journal", "Every trade you take, journalled automatically"),\n'
edit("northchart_ui.py", a, a + '    "screener": ("Screener", "Trend, momentum and risk ranking with position sizing"),\n')
edit("northchart_ui.py", '("/journal", "Journal", "journal"), ("/#agents", "Agents", "agents"),',
     '("/journal", "Journal", "journal"), ("/screener", "Screener", "screener"),\n             ("/#agents", "Agents", "agents"),')
edit("northchart_pwa.py", '{"name": "Journal", "url": "/journal"},',
     '{"name": "Journal", "url": "/journal"},\n            {"name": "Screener", "url": "/screener"},')
