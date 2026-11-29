# Northcharts UI and UX audit, 28 November 2026

Method: every page captured with live data at 1440 px desktop and 390 px phone (headless Chrome on the owner's laptop, local desk at localhost:8899), plus a read of the front-end code. Phone layouts were re-checked at a true 390 px on Linux, because Chrome on Windows clips narrow captures. Judged against Nielsen's heuristics, WCAG 2.2 AA, and how professional terminals (TradingView, Bloomberg, Interactive Brokers) handle the same jobs.

## Verdict

The engine is strong and the dark visual language is clean, but the interface reads as a set of good tools placed side by side rather than one product. The trader's real question each session (can I trade, what, how big, and am I safe on every account) is answered across four pages, and the most important page on the phone puts the decision below the chart.

## Findings, worst first

| # | Where | Finding | Severity |
|---|---|---|---|
| 1 | Every page, phone | The top menu does not fit at 390 px and cuts off the last items (Agents, or Journal and Agents), and Playbook cards did not shrink below 250 px. Correction after the remake: the clipped stat strips and tables in the first phone captures were partly an artefact of headless Chrome on Windows, which will not draw a window narrower than about 500 px; a true 390 px render shows them stacking correctly | High |
| 2 | Desk, phone | The verdict (Trade plan: Wait) sits below the chart and the 7-row timeframe table; on a phone the decision is never on the first screen | Critical |
| 3 | Account | In local no-login mode the page hangs on "Loading..." with an empty name, and offers Sign out, which does nothing locally | High (bug) |
| 4 | Journal | All 11 trades say "Needs stop", so every statistic shows a dash. The page's real state is one blocker, shown as a 13-column spreadsheet with a paragraph explaining the colour code. Notes are cut off at 1440 px | High |
| 5 | Desk and Playbook | The desk sizes trades for a single $10,000 account; the five prop accounts, the drawdown ladder and the gold regime live only on the Playbook. The desk can say "Long" while the Playbook says halve size and favour shorts | High |
| 6 | Desk | The verdict competes with itself: "Wait", a "-" button, Confidence 7%, Quality 0/100, Reward:risk 3:1, Win chance "-". Four numbers, no single reason | Medium |
| 7 | Desk | Market closed (weekend) still looks live: watchlist shows Long and Short calls and the chart reads as current | Medium |
| 8 | Desk | The chart legend and volume legend fall back to a serif font (the chart library default), the only serif on the site | Medium |
| 9 | Global | No way to reach Account from the bar except the URL; no search or command palette; no visible keyboard shortcuts for a trading tool | Medium |
| 10 | Pricing | "Most traders pick this" is a claim with nothing behind it; remove or back it with numbers | Medium (trust) |
| 11 | Visual system | The desk uses 47 distinct hex colours and 26 font sizes; the journal uses 8 sizes. Tokens exist but are not the only source | Medium |
| 12 | Accessibility | Gains and losses are red and green only; 11 to 11.5 px grey labels on near-black are below comfortable contrast; status pills carry meaning by colour | Medium |
| 13 | Screener | 40 rows of equal weight; score bar and score number say the same thing; "Why" text is truncated; header does not stay in view | Low |
| 14 | Performance | Vue is loaded from a CDN at run time, so the desktop app breaks offline; the desk runs six polling timers | Low |
| 15 | Copy | Explanatory paragraphs under tables (Journal, Playbook) do the work the interface should do | Low |

## What works and must stay

* The dark palette, gold accent and DM Sans plus monospace numbers.
* The own chart engine and drawing tools.
* The desk's honesty: "Wait" with reasons, rule-based not advice.
* Journal automation and the "your entry always wins" rule.
* Playbook's risk room and pass odds.

## Direction for the remake

1. **One shell.** A left rail on desktop and a bottom tab bar on phone, with account, theme and a command palette (Ctrl+K) in the shell, not per page.
2. **Decision first.** A Today screen that answers, in order: can I trade (session, regime, rule stops), on which accounts and at what size (risk room ladder), and what (the desk's best setup). Chart second.
3. **One design system.** A single tokens file (colour, type scale of 6 sizes, spacing, radius, motion) that every page imports; no page-level hex colours.
4. **Phone as a first-class layout.** Cards stack, tables become lists, nothing wider than the screen.
5. **Guided journal.** A review queue that takes one trade at a time; the table is the archive, not the front door.
6. **Accessible by default.** Arrows and signs with colour, 12 px minimum, 4.5:1 contrast for text.
7. **Offline-safe.** Vendor Vue beside the chart library.
