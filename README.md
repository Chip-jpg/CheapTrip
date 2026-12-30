# CheapTrip

[![CI](https://github.com/Chip-jpg/CheapTrip/actions/workflows/ci.yml/badge.svg)](https://github.com/Chip-jpg/CheapTrip/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/Chip-jpg/CheapTrip)](https://github.com/Chip-jpg/CheapTrip/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

**A travel-deal radar for Windows.** CheapTrip searches flights from your home airports around the clock, learns what each route usually costs, and tells you, with a Windows notification or on Telegram, when a fare is genuinely cheap.

**Status: finished.** [v1.0.0](https://github.com/Chip-jpg/CheapTrip/releases/latest) is the final release: complete and tested end to end.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/deals-dark.png">
  <img alt="The Deals screen: today's unusually cheap fares, each with how far below its usual price it is" src="docs/images/deals-light.png">
</picture>

## What it does

<img align="right" width="300" alt="A deal's details: why it's here, how it compares with similar fares, and its price over time" src="docs/images/deal-details.png">

- **Searches by itself:** Ryanair's fare API, Google Flights and Travelpayouts every 90 minutes, from the tray, within each source's limits.
- **Knows what's cheap:** every fare is compared with similar fares (same route and trip length, departing within 30 days either side) seen over the last month. Fares far below the usual price, new lows and possible error fares stand out; everything else waits for the daily digest.
- **Explains each deal:** why it's here, a chart of how it compares, the fare's price over time, and a hotel priced for exactly its dates.
- **Tells you once:** a Windows notification with **Book**, **Details** and **Mute** buttons, and Telegram if you like, within one hourly limit. A deal alerts again only if its price drops further.
- **Yours to steer:** priority destinations always alert, muted ones never do, from the app or from Telegram (`/deals`, `/mute KRK`, `/priority JFK`, `/pause`).
- **Also headless:** the same engine runs as a service in Docker, with Telegram only.

## Built with

- **Engine:** Python 3.11, asyncio, httpx and aiohttp, SQLite (aiosqlite), APScheduler, pydantic.
- **App:** React 19 and TypeScript (Vite, Tailwind CSS), in an Edge WebView2 window (pywebview), with a tray icon and Windows notifications, served by a local token-protected API.
- **AI, where it helps:** Claude Haiku reads Italian deal-site posts into fares, each checked against the post's own text. Prices are never computed by AI.
- **Delivery:** a PyInstaller + Inno Setup installer. Merging a version bump publishes a release, and the app checks for updates.
- **Tested:** 700+ Python tests, UI unit tests (vitest), and Playwright end-to-end tests that press every control on every screen. CI also drives the app's real window on Windows, and builds, installs and checks the installer on every change.

---

## How it works

```
Preferences (YAML + Telegram overrides)
        │
        ▼
Search planner ── budgets per source, rotation over dates and destinations,
        │         priority destinations first, hub searches for repositioning
        ▼
Sources (concurrent)
  ├── Ryanair fare API ............ round trips "to anywhere" from each home airport
  ├── Google Flights .............. exact route + date searches (rate-limit aware)
  ├── Travelpayouts ............... cached prices "to anywhere" (needs a free token)
  ├── PiratinViaggio .............. Italian deal posts read by Claude (needs an Anthropic key)
  └── Google Hotels ............... then a hotel price for the stay of each of the best fares
        │
        ▼
Normalize ── EUR prices, confidence per fare, unknown currencies dropped
        │
        ▼
Build trips ── flight-only (with the cheapest hotel for its dates), packages, hotel-only, repositioned (via a hub)
        │       stay length, trip profile, feasibility, category
        ▼
Price history ── each fare is compared with the same route / length / month
        │         in earlier cycles only (never with itself)
        ▼
Merge near-duplicates ── same cities, kind and length, ±2 days → the cheapest
        │
        ▼
Alert policy ── INSTANT or DIGEST, with the reasons
        │
        ▼
Dedup ── a known deal alerts again only after a ≥5% price drop
        │
        ▼
Notify ── Windows notifications and/or Telegram: instant alerts (5/hour, best discount first)
          + a daily digest at 08:00
```

### When is a deal instant?

A deal goes to the **instant** queue when at least one of these holds, and it is feasible (travel time fits the trip length) with at least MEDIUM booking confidence:

| Reason | Meaning |
|---|---|
| Priority destination | You listed it in `priority_destinations` (or `/priority` in Telegram) |
| Unusually cheap | At least `PRICE_ANOMALY_MIN_DROP_PCT` (35%) below the usual price for that route and trip length, among fares departing within 30 days either side, or a new low. Needs at least 6 different fares there (each flight and date pair counts once, at its latest price) seen over 2 earlier cycles. |
| Possible error fare | Flagged by the source, or at most 35% of a usual price built from 20+ different fares over at least 3 days, and at least €100 under it |
| Backstop price | A dated round trip at or under €25 (Europe) / €250 (long-haul) |

Everything else goes to the **digest**. On a fresh start there is no price history, so for roughly the first day almost everything goes to the digest; a fare seen then still alerts once when history later shows it is unusually cheap.

### Deal types

| Type | What it is |
|---|---|
| ✈️ Flight | A round trip from a home airport, with the cheapest Google Hotels price for exactly its dates ("Hotels in Krakow from €63 a night"), or a Booking.com search for them when none was priced. The hotel is shown, not added to the deal's price |
| 📦 Package | Flight + hotel sold together, from a PiratinViaggio post (price per person) |
| 🏨 Hotel | A hotel stay from a PiratinViaggio hotel post |
| 🔀 Repositioned | Home → hub on one ticket, hub → destination on another, when it beats flying direct |

---

## Prerequisites

| Credential | Needed | Where to get it |
|---|---|---|
| Telegram bot token + chat ID | For the headless service; optional in the Windows app | [@BotFather](https://t.me/BotFather); see [Telegram setup](docs/telegram_setup.md) |
| Anthropic API key | Recommended | [console.anthropic.com](https://console.anthropic.com): reads PiratinViaggio posts (Claude Haiku) and polishes alert wording. Prices are never computed by AI. |
| Travelpayouts token | Optional | [travelpayouts.com](https://www.travelpayouts.com): a second "search everywhere" flight source |
| ExchangeRate API key | Optional | Live currency rates (static fallback rates are built in) |

Ryanair and Google Flights need no key. The Windows app works with none of these: it notifies you on your PC.

---

## Installation

### Windows — one installer

1. Download `CheapTrip-Setup-<version>.exe` from the [latest release](https://github.com/Chip-jpg/CheapTrip/releases/latest) and run it. No administrator rights are needed. If SmartScreen says *"Windows protected your PC"*, click **More info → Run anyway**: the installer isn't code-signed.
2. Leave **Open CheapTrip and set it up** ticked. The app opens on its setup wizard, which asks for:
   - your home airports and the trips you like;
   - how to tell you: Windows notifications, and Telegram if you like ([how to get a bot](docs/telegram_setup.md));
   - the optional Anthropic and Travelpayouts keys.

   It checks everything at the end. Anything can be changed later in Settings.
3. CheapTrip then runs in the tray and starts when you sign in; Settings → App turns that off.

The Start menu also has **Check setup (console)**, for when the app won't start, and **Open data folder**. Settings, preferences, the database and logs live in `%APPDATA%\CheapTrip`, and upgrades and uninstalling keep them. More in the [deployment guide](docs/deployment.md#windows).

### The desktop app

On Windows, CheapTrip is a desktop app (from v0.8.0), designed in light and dark:
- **The top bar** says what the engine is doing ("Running · next search in 42 min", "Searching… 2 of 4 sources"). It has **Search now**, **Pause alerts** and a quick jump to any destination (Ctrl+K).
- **Deals:**
  - today's unusually cheap fares as cards: how far below the usual price each is, where it sits among similar fares, and why it's here;
  - then the best of the rest, with filters;
  - each deal opens a panel with **How this fare compares**, **This fare over time**, the flights and **Book**.
- **Destinations:** priority (always notify), muted (never notify), and every destination seen with its 30-day trend. **Add destination** has a search box.
- **Activity:** the engine, what each source found (each can be switched on or off), the notifications sent and every search.
- **Notifications & tray:** CheapTrip's notifications as Windows will show them, with today's deals. Each can be sent to your PC.
- **Settings:** trips, deal rules, notifications, keys (with Check buttons), sources and the app. Changes save as you make them.
- **Text size:** Settings → App, or Ctrl + and Ctrl − anywhere: standard, large or largest, and everything grows with it.
- **Setup wizard:** opens at the first launch and stays in the sidebar until it's finished; after that, Settings › App runs it again.
- **Windows notifications:**
  - each deal comes with a picture of its price and fare range, and **Book**, **Details** and **Mute Berlin** buttons;
  - Telegram too, when a bot is set up;
  - one hourly limit covers both.
- **The tray icon** shows whether CheapTrip is running, searching, paused or needs attention. Its menu has **Search now**, **Pause alerts**, **Settings** and **Quit**. Closing the window keeps CheapTrip searching; Settings → App changes that.
- **One at a time:** only one CheapTrip runs. Opening it again, or a `cheaptrip://deal/<id>` link, brings the running one forward.

![The Destinations screen: priority destinations with their usual price and 30-day trend](docs/images/destinations.png)

The window uses Microsoft Edge WebView2, which Windows 10 and 11 already have. Without it, the screens open in your web browser. The same screens run anywhere with `python main.py ui`.

### Option A — Python 3.11+

Tested on 3.11 to 3.14; CI runs 3.11 and 3.13, and the Windows installer ships 3.11.

```bash
git clone https://github.com/Chip-jpg/CheapTrip.git
cd CheapTrip
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                                   # fill in your credentials
cp config/user_preferences.yaml.example config/user_preferences.yaml   # edit your airports
python main.py doctor                                  # checks keys, Telegram, preferences, sources
python main.py cycle                                   # one search cycle
python main.py run                                     # run 24/7 (Ctrl+C to stop)
```

### First run with your keys

1. `python main.py doctor`: every line ✅ or ⚠️. It checks that the bot token works, that the bot can write to your chat (press Start in the bot first), that no webhook blocks commands, and that the Anthropic key and `AI_MODEL` work (a model lookup, no tokens spent).
2. `python main.py test-alert`: a "🧪 Test message" with the current top deals arrives in your chat.
3. `python main.py read-feed`: with `ANTHROPIC_API_KEY` set, shows what Claude extracts from the 5 newest PiratinViaggio flight/package posts and the 5 newest hotel posts, and why any were rejected. Nothing is saved, so the engine still reads them later. It costs a few cents of Claude Haiku.
4. `python main.py run`, then send `/status` in Telegram: the bot answers.

On Linux, `lxml` may need `sudo apt-get install gcc libxml2-dev libxslt-dev python3-dev`.

### Option B — Docker Compose

```bash
cp .env.example .env    # fill in your credentials
docker-compose up -d
docker-compose exec engine python main.py doctor
docker-compose logs -f
```

The container runs as a non-root user (uid 1000); `data/`, `logs/` and `config/` are mounted from the host. See the [deployment guide](docs/deployment.md).

### The preferences that matter most

```yaml
home_airports: [MXP, LIN, BGY]   # expanded to the whole city (Milan), any airport works
preferred_trip_lengths: [weekend, short, medium]
priority_destinations: [JFK, NRT]   # always alert, whatever the price
max_trip_budget: null               # e.g. 400
adults: 1                           # prices are always shown per person
```

All preferences: [configuration reference](docs/configuration.md).

---

## Commands

### CLI

```bash
python main.py run            # 24/7: cycle every 90 min, digest at 08:00, Telegram commands
python main.py cycle          # one cycle, then exit
python main.py digest         # send the digest now
python main.py doctor         # configuration check (exit 1 on blocking problems)
python main.py test-alert     # send a test message with the current top deals to Telegram
python main.py read-feed      # show what Claude reads from the newest PiratinViaggio posts (saves nothing)
python main.py ui             # the engine plus the app's screens in your browser (local, token-protected)
python main.py app            # the desktop app: window, tray, notifications (Windows; elsewhere the browser)
python main.py health         # per-source health (OK / DEGRADED / FAILING / DISABLED and why)
python main.py healthcheck    # exit 1 if no cycle completed recently (Docker healthcheck)
python main.py status         # database statistics
python main.py search --dest NRT --days 30 --nights 7   # one route, from your first home airport
```

### Telegram (while `main.py run` is running)

| Command | Effect |
|---|---|
| `/deals` | Top 10 deals of the last 24h, one per route |
| `/status` | Last cycle, alerts today, pause, muted / priority / budget |
| `/health` | Source health |
| `/mute KRK` · `/unmute KRK` | Never / again alert a destination |
| `/priority KRK` · `/unpriority KRK` | Always alert a destination |
| `/budget 300` · `/budget off` | Skip trips above a price |
| `/pause [hours]` · `/resume` | Hold alerts (default 24h); searching continues |

Only the chat in `TELEGRAM_CHAT_ID` is answered.

---

## Tuning alerts

- **Too many instant alerts:** raise `PRICE_ANOMALY_MIN_DROP_PCT` (e.g. 45), or lower `INSTANT_ALERTS_PER_HOUR`.
- **Too few:** lower `PRICE_ANOMALY_MIN_DROP_PCT` (e.g. 25) and wait for history to build (a few cycles).
- **A destination you never want:** `/mute XXX` or `excluded_destinations`.
- **A destination you always want:** `/priority XXX` or `priority_destinations`.
- If your `.env` came from an older `.env.example`, remove `EUROPE_TRIP_MAX_EUR=120` / `LONGHAUL_TRIP_MAX_EUR=450`: those old defaults made almost every fare instant (`doctor` warns about this).

---

## Project structure

```
main.py                     CLI (app, ui, run, cycle, digest, doctor, test-alert, read-feed, health, healthcheck, status, search)
config.py                   Settings (.env) and constants
preferences.py              Preferences YAML + Telegram overrides
config/user_preferences.yaml(.example)

desktop/                    The Windows app: window (WebView2), tray, single instance, cheaptrip:// links
api/                        The local API the screens use (aiohttp, token-protected, 127.0.0.1 only)
ui/                         The screens: React + TypeScript (Vite, Tailwind); ui/e2e: Playwright tests

scheduler/
  planner.py                Search tasks per source: budgets, rotation, priorities, hubs
  runner.py                 The pipeline cycle, digest, scheduler, graceful shutdown
scrapers/
  aggregator.py             Runs sources concurrently, records health
  ryanair.py, google_flights.py, travelpayouts.py
  piratinviaggio.py         Deal posts (flights, packages, hotels) read by Claude
  google_hotels.py          Hotel prices for the best fares' stays (the stay is encoded in ts=)
  booking_com.py, secret_flying.py, going.py, holiday_pirates.py (off by default)
  health_monitor.py         Per-source outcomes, FAILING / recovered notices
normalizers/                EUR conversion, confidence, grouping
trip_builder/               Trip assembly, feasibility, categories, repositioning
filters/                    Alert policy, hard filters, time decay, fuzzy dedup
storage/                    Models, SQLite, price history and baselines
ai_layer/                   Alert formatting (+ optional polish), post extraction
notifier/                   Windows notifications, Telegram delivery, rate limiter, commands
utils/                      Airport registry, markets, links, doctor, time
packaging/                  The Windows installer (PyInstaller, Inno Setup) and release notes
scripts/                    demo_data.py (a month of demo searches, no network), bench.py (benchmark)
tests/                      Python tests; no network, temporary databases
docs/                       Architecture, configuration, deployment, Telegram, roadmap
```

---

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
pytest -q
```

The app's screens (in `ui/`):

```bash
npm ci
npm test                          # components
npm run build && npm run e2e      # every screen and control on the real engine (npx playwright install chromium first)
```

The end-to-end tests run on `scripts/demo_data.py`: a month of demo searches from Milan, with no network. The same data makes the screenshots above (`README_SCREENSHOTS=1 npx playwright test readme-screenshots`), and you can open the app on it:

```bash
python scripts/demo_data.py --folder demo
DEMO="$PWD/demo"   # absolute paths: the app reads its files from CHEAPTRIP_HOME
CHEAPTRIP_HOME="$DEMO" DATABASE_URL="sqlite+aiosqlite:///$DEMO/demo.db" CHEAPTRIP_PREFS_PATH="$DEMO/prefs.yaml" \
  SETUP_DONE=true SEARCH_ON_START=false python main.py ui
```

Tests use temporary databases and mocked HTTP (respx); scrapers are tested on trimmed pages recorded from the live sites. CI runs the same on every push and pull request to `main`, and on Windows it also drives the app's real window (`ui/e2e/window-smoke.mjs`).

---

## Source reliability

Ryanair's fare API is the backbone. Google Flights throttles datacenter IPs, so its budget is small and it cools down for a few hours after a block. Google Hotels prices a hotel for the stays of the best few fares after each search, within the same limits: a block on either pauses both. Booking.com (bot wall), Secret Flying (Cloudflare), Going (JavaScript) and the UK HolidayPirates site are off by default; `python main.py health` and `doctor` show why each source is off.

## Docs

- [Architecture](docs/architecture.md)
- [Configuration reference](docs/configuration.md)
- [Deployment (Docker / systemd)](docs/deployment.md)
- [Telegram setup and commands](docs/telegram_setup.md)
- [Changelog](CHANGELOG.md)
- [Development history: the original review and every card](docs/ROADMAP.md)

## License

[MIT](LICENSE) © 2026 Samuele Carne
