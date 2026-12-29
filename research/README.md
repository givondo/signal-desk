# Does the desk make money? Test of 29 December 2026

Run in this folder (needs `numpy` and `pandas`; the desk itself does not):

```
python fetch_bars.py && python features.py
python test_desk_rules.py && python test_entries.py && python test_daily.py && python holdout.py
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
- One Ethereum trade (17 August 2026, +25R) made the whole unseen gain. Without it the unseen months lose
  19R with one trade per group, 11R with every market traded.
- Nine entry ideas were compared (seven hourly in `test_entries.py`, two daily in `test_daily.py`), so
  some of the good result while choosing is luck. The unseen period has now been used: the chosen rule and
  the two runners-up were all looked at there. Do not pick another rule from it.
- Yahoo's futures candles are wrong on 22 June and 6 July 2026 (the high and low stop resetting). Leaving
  those hours out moves the metals result on unseen data from -0.01R to -0.04R a trade; the overall
  +0.05R does not change.
- The online desk's own record agrees. Of 2,971 trades booked since 5 October 2026 (+2,261R), 1,800 can be
  judged on 5-minute candles. They were booked at +1,314R and really made -354R: A+ 237 trades 0.00R,
  A 988 trades -0.29R, B 575 trades -0.12R. Since 13 November: 290 trades, +0.03R.
- Costs, not direction, sink the desk rules: about +0.05R a trade before costs, 0.09R paid.
