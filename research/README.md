# Does the desk make money? Test of 29 December 2026

Run in this folder (needs `numpy` and `pandas`; the desk itself does not):

```
python fetch_bars.py && python features.py
python test_desk_rules.py && python test_entries.py && python holdout.py
```

**Method.** Two years of hourly candles, 15 markets. Entries fill at the next open, a candle that
touches both stop and target counts as a loss, 1.5x the estimated spread and overnight cost are
charged. March to December 2026 was kept back and looked at once, after the rule was chosen.

| Rule | Trades (choosing) | Average | Trades (unseen) | Average |
|---|---|---|---|---|
| Desk rules, rebuilt, all takeable grades | 6,910 | -0.05R | 4,010 | -0.02R |
| Trend rule, metals and crypto | 445 | +0.23R | 271 | +0.05R |
| Trend rule, FX, indices and oil | 662 | -0.01R | 313 | -0.20R |

**What it means**
- The desk grades have no edge after costs. The rebuilt rules match the real desk's direction 83 to
  98% of the time (checked on gold, bitcoin, EURUSD and Nasdaq), but use hourly instead of 15m data
  and leave out news.
- The trend rule stayed positive, but the unseen result is weak (weekly t about 0.2) and well within
  luck. Its worst unseen run was 37R with every market traded, 19R with one trade per group.
  That is why it is on paper trial and not marked proven.
- Seven entry ideas were compared, so some of the good result while choosing is luck.
  Do not pick another rule from the unseen period: it has now been used.
