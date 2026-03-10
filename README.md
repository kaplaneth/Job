# Autonomous Job Application System

AI-powered multi-agent system that runs 24/7 to source, evaluate, and apply to relevant job opportunities automatically.

## Architecture

```
Scraper → Matcher → Tailoring → Applicant
    ↑                                 |
    └──── Orchestrator / Scheduler ───┘
                  |
              Dashboard
```

**6 agents**, each independently testable:

| Agent | Role |
|-------|------|
| **Scraper** | Crawls LinkedIn, Indeed, Glassdoor, Bayt, CryptoJobsList, Web3.career |
| **Matcher** | Scores listings against user profile (keyword + semantic + rules) |
| **Tailoring** | Generates cover letters & tailored resume highlights via Claude API |
| **Applicant** | Submits applications (email / form / API) |
| **Orchestrator** | Coordinates pipeline, scheduling, retries, logging |
| **Dashboard** | Real-time web UI for monitoring (Dash) |

## Quick Start

```bash
# 1. Clone and configure
cp .env.example .env
# Edit .env with your API keys

# 2. Install dependencies
pip install -r requirements.txt
playwright install chromium

# 3. Initialize database
python main.py init-db

# 4. Run individual agents
python main.py scrape     # Scrape all platforms
python main.py match      # Score new listings
python main.py tailor     # Generate cover letters
python main.py apply      # Submit applications
python main.py dashboard  # Start web dashboard

# 5. Run full pipeline (24/7)
python main.py run
```

## Docker

```bash
docker compose up -d
```

This starts both the pipeline (24/7) and the dashboard (port 8050).

## Configuration

All settings in `.env`:
- `FIT_SCORE_THRESHOLD` — minimum score to apply (default: 70)
- `SCRAPE_INTERVAL_MINUTES` — pipeline cycle interval (default: 30)
- `ANTHROPIC_API_KEY` — for cover letter generation
- `OPENAI_API_KEY` — for semantic embeddings
- Telegram / Email notification credentials

## Project Structure

```
├── agents/
│   ├── base.py          # Base agent interface
│   ├── scraper.py       # Platform adapters + scraper agent
│   ├── matcher.py       # Scoring engine
│   ├── tailoring.py     # Claude-powered cover letters
│   ├── applicant.py     # Application submission
│   └── orchestrator.py  # Pipeline coordinator
├── config/settings.py   # Environment-based configuration
├── models/
│   ├── database.py      # SQLAlchemy models
│   └── profile.py       # User profile schema
├── storage/repository.py # Data access layer
├── dashboard/app.py     # Dash web dashboard
├── notifications/notifier.py # Telegram + email alerts
├── data/profile.json    # User resume/profile data
├── tests/               # pytest test suite
├── main.py              # CLI entry point
├── Dockerfile
└── docker-compose.yml
```

## Tech Stack

- **Python 3.12** — core runtime
- **httpx + BeautifulSoup** — scraping
- **Claude API** — cover letter & resume tailoring
- **OpenAI Embeddings** — semantic matching
- **SQLAlchemy + SQLite** — storage & dedup
- **APScheduler** — 24/7 scheduling
- **Dash** — monitoring dashboard
- **Docker** — deployment
