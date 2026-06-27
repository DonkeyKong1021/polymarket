# Polymarket Bots Platform

Scalable FastAPI backend for backtesting, data collection, and bot management. Replaces the Streamlit app for distribution and production use.

## Architecture

```
pm_platform/
├── api/           # FastAPI app + routers
├── db/            # SQLAlchemy models, SQLite (Postgres-ready)
├── services/      # Business logic (data collector, backtest)
├── web/           # Static dashboard (HTML + vanilla JS)
└── data/          # SQLite DB, created on first run
```

**Why it scales:**
- **Stateless API** – No session state; horizontal scaling
- **Database-backed** – SQLite by default; set `DATABASE_URL` for Postgres
- **Background tasks** – Long jobs don't block requests
- **API-first** – Frontend can be React, mobile, or headless
- **No re-run loop** – Unlike Streamlit, each request is independent

## Quick Start

```bash
cd /path/to/PolyMarket
source .venv/bin/activate
pip install -r pm_platform/requirements.txt

# Run from project root (bots/ must be importable)
# Use run_platform.py to avoid stdlib 'platform' name conflict
python run_platform.py
# Or: uvicorn pm_platform.api.main:app --reload (requires PYTHONPATH=.)
```

Open http://localhost:8000 for the dashboard, or http://localhost:8000/docs for the API.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/data/stats` | Data counts |
| POST | `/api/data/collect` | Collect data (background) |
| POST | `/api/data/collect/sync` | Collect data (sync) |
| POST | `/api/backtest/run` | Run backtest |
| GET | `/api/backtest/runs` | List backtest runs |
| GET | `/api/jobs/{id}` | Job status |
| POST | `/api/bots/scanner` | Market scanner |
| POST | `/api/bots/arbitrage` | Arbitrage scan |
| POST | `/api/bots/whale-copy` | Whale positions |

## Deployment

### Docker (optional)

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY . .
RUN pip install -r pm_platform/requirements.txt
ENV PYTHONPATH=/app
CMD ["uvicorn", "pm_platform.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### PostgreSQL

```bash
export DATABASE_URL="postgresql://user:pass@host/dbname"
uvicorn pm_platform.api.main:app --host 0.0.0.0
```

### Production

- Use **gunicorn + uvicorn workers** for multiple processes
- Put a **reverse proxy** (nginx, Caddy) in front
- Use **Redis** or **Celery** for heavy background jobs (future)
- **Read replicas** for Postgres at scale
