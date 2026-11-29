# Playbook: what the best funds do about risk

`/playbook` in the app bar. Built 28 November 2026 from a review of the most influential hedge funds, quants and traders, asking one question of each: what do they do that a five-account gold prop trader can copy, and how would software enforce it?

The individual traders (Williams, Unger, Davey, Raschke, Crabel, the Turtles, Paul Tudor Jones) were already in `trading_os/14_Trader_Research`. This pass adds the fund layer, which is mostly about **risk and sizing**, not entries.

## What each fund teaches, and the rule it became

| Who | What they do | Northcharts rule | Where |
|---|---|---|---|
| Millennium (pod model) | A manager's capital is halved after a 5% loss; at about 7.5% the book is usually closed | Drawdown ladder per prop account: half size at 25% of the firm's maximum loss used, quarter size at 50%, stop at 75%; pre-buy the replacement at 50% | Risk room |
| Citadel, Millennium, Point72 | A central risk desk sees every book's exposure together and ignores the thesis | The five accounts take the same trades, so the room adds their risk as one position and shows how many losses reach the first breach | Risk room |
| Renaissance Technologies | Medallion was reportedly right on only about 50.75% of trades; small edges, repeated | Judge an edge by statistics: expectancy with a 95% band, t-statistic, bootstrap chance it is real, SQN; 100 trades before buying evaluations | Edge lab |
| Soros and Druckenmiller | "It's not whether you're right or wrong, it's how much you make when you're right and how much you lose when you're wrong" | Payoff and expectancy sit beside win rate; the desk's second target is 3R | Edge lab |
| Edward Thorp | Kelly maximises growth but bets big; fractional Kelly cuts drawdowns | Kelly and quarter Kelly shown; risk never exceeds the plan's 0.25% | Edge lab |
| AQR (Moskowitz, Ooi, Pedersen 2012) | Past 12-month return predicts the next; trend lasts about a year | 1, 3, 6 and 12-month returns vote the favoured side for gold; against every horizon needs A+ and half size | Gold regime |
| Man AHL | Volatility targeting; risk-reward is worse after a high-volatility month | Half size when 20-day volatility is in the top fifth of the year | Gold regime |
| Bridgewater (Dalio) | Pain plus reflection equals progress; write principles down | Written review for every breach before a replacement; weekly review | Journal |

## Odds of passing

A Monte Carlo of each firm's phase 1 (5 firms x 3 risk levels). Trades are drawn from the trader's own closed trades once there are 20, from the desk's paper record before that, or from the plan's assumptions (45% wins, 2R winners) when neither exists. Each simulated day stops at the plan's 0.5% daily stop, as the rules say.

What it shows on the plan's assumptions: at 0.25% risk, FundingPips phase 1 passes in almost every run but takes a median of about 60 trades (about 10 weeks); at 1% risk it takes about 11 trades but about one run in eight breaches. The assumptions (0.35R a trade) are a strong edge, so treat these odds as the ceiling until the journal replaces them.

## What was deliberately not copied

* **Concentration.** Soros and Druckenmiller's big bets do not survive a 3% daily limit. Their sizing lesson transfers; their position sizes do not.
* **Leverage.** Medallion's reported leverage and contest-style returns are not targets.
* **Own-model hardware.** The quant lesson is statistical discipline, not running a model; Claude-only stays (decision D-C).

## Sources

* Millennium drawdown limits: eFinancialCareers, citing the Wall Street Journal; Hedgeweek; Bloomberg (Aug 2024).
* Fund rankings: LCH Investments via Hedge Fund Alpha and Institutional Investor (2025 results).
* Renaissance: Institutional Investor on Bradford Cornell's paper; The Man Who Solved the Market (Zuckerman).
* Time-series momentum: Moskowitz, Ooi and Pedersen, Journal of Financial Economics 104(2), 2012; AQR data page.
* Volatility targeting: Harvey, Hoyle, Korgaonkar, Rattray, Sargaison and Van Hemert, "The Impact of Volatility Targeting" (2018); Man Institute, "Active Risk Management in Practice".
* Druckenmiller on sizing: Morgan Stanley "Hard Lessons" interview; The New Market Wizards (Schwager).
* Kelly: MacLean, Thorp and Ziemba, "Good and bad properties of the Kelly criterion".
* Dalio: principles.com.
