# Northcharts go-live audit (29 November 2026)

Scope: every page and API route, checked as the owner, as a new member who signed up on their own, and signed out.
Target: open sign-up as a free beta on desktrading-today.precifarm.com.

## Fixed in this release

| Area | Finding | Fix |
|---|---|---|
| Home | Today was the first item and the logo went to Today | The Desk (chart) is first in the side menu, the phone tabs and search; the logo goes to the Desk |
| Sign-in | Return address accepted `/\host` paths, which some browsers read as another site | One `safe_next` check on the server and in the page: only same-site paths, no backslashes or control characters. Sign-in, sign-up and Google sign-in return you to the page you opened |
| Privacy | A new member's Playbook showed the owner's five prop accounts | Members start with no accounts; they add and remove their own (firm, size, name). The owner keeps the five-account plan |
| Advisor | It ran only on the owner's PC | A cloud Advisor for every user, on every plan: routines, watches and proposals run on the server for each person, each in their own folder. It installs from the site as its own app on a computer or phone (`/advisor/app`). One official Northcharts Telegram bot, linked with one tap. The PC service stays available on the owner's own desk |
| Security | The sign-in lockout trusted `X-Forwarded-For` from anyone, so it could be dodged | Forwarding headers are believed only from a proxy on the same machine (Cloudflare tunnel, nginx) or with `NORTHCHART_TRUST_PROXY=1` |
| Security | No HSTS and no frame or plugin policy | `Strict-Transport-Security` on HTTPS; `Content-Security-Policy: frame-ancestors 'self'; object-src 'none'; base-uri 'self'` |
| Security | The Advisor installer could be triggered on the server | Installing only works on a desk running on your own computer |
| Copy | "Size it for my five accounts", "all five take the same trade", "Phase 0" | Counts come from each person's own accounts |
| Errors | The Desk showed raw network errors ("urlopen error Tunnel connection failed: 403") | A plain message: market data is catching up and retries every 15 seconds; the detail stays in the tooltip |
| Pricing | With payments off, Plus and Pro buttons led to a checkout that cannot charge | A "Free during the beta" note; every plan button says it is included |
| Today | New members saw empty account cards | A clear empty state that sends them to the Playbook |

## Checked and fine

- Per-member data: journal, broker connections, Trading tracker and router, sync tokens and the MCP connector are already kept per user under `DATA_DIR/users/<id>/`.
- Passwords (scrypt), session cookies (HttpOnly, SameSite=Lax, Secure on HTTPS), CSRF check on every cookie POST, five-try lockout.
- Owner-only routes: router, TradingView login, agent revoke, invites and billing admin.
- Legal pages (terms, privacy, risk notice), 404 page, sign-in, sign-up, forgot password and account pages on phone and desktop.

## Needs you before launch

1. **Email.** Confirmation and password-reset emails only go out when `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS` and `SMTP_FROM` are set on the server. Without them they are written to a log file and new users cannot reset a password.
2. **Contact address.** The privacy notice lists a personal Gmail address. A support address on your own domain is better for a public site.
3. **Server settings.** Set `NORTHCHART_SIGNUP=open`, keep `NORTHCHART_BILLING=off` for the beta, and set `NORTHCHART_PUBLIC_URL=https://desktrading-today.precifarm.com`.
4. **Google sign-in secret.** It was pasted into a chat on 22 November; rotate it in Google Cloud before opening sign-up.
5. **Claude for the agent desk.** Without `ANTHROPIC_API_KEY` on the server the agent desk uses the rules engine. Free accounts get 3 questions a day, so the cost stays small if you add a key.

## The Advisor on the server

| Setting | What it does |
|---|---|
| `NORTHCHART_TELEGRAM_TOKEN` | The token of the official Northcharts bot from @BotFather. Without it the Telegram card says "coming soon" |
| `NORTHCHART_TELEGRAM_BOT` | The bot's username, for example `NorthchartsAdvisorBot`; used for the one-tap Connect link |
| `NORTHCHART_PUBLIC_URL` | `https://desktrading-today.precifarm.com`, used in the link sent to phones |
| `ANTHROPIC_API_KEY` | Optional. With it, Claude writes the briefs and replies; without it, the desk team and rules engine do |
| `NORTHCHART_ADVISOR_CLOUD=0` | Switches the cloud Advisor off |

The scheduler runs every 30 seconds for users who have opened the Advisor at least once.

## Later

- Paid plans: switch `NORTHCHART_BILLING` to `test`, run one M-Pesa and one card payment, then `live`.
- The Advisor for members: it runs on each person's computer today, so it needs a per-member desk connection before it can open to everyone.
