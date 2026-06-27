"""FastAPI application - scalable API backend."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from pm_platform.db import init_db
from pm_platform.api.routers import data, backtest, jobs, bots, whales, news, intelligence


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Polymarket Bots Platform",
    description="Whale intelligence, market analysis, backtesting, and bot management for Polymarket",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(data.router, prefix="/api/data", tags=["data"])
app.include_router(backtest.router, prefix="/api/backtest", tags=["backtest"])
app.include_router(jobs.router, prefix="/api/jobs", tags=["jobs"])
app.include_router(bots.router, prefix="/api/bots", tags=["bots"])
app.include_router(whales.router, prefix="/api/whales", tags=["whales"])
app.include_router(news.router, prefix="/api/news", tags=["news"])
app.include_router(intelligence.router, prefix="/api/intelligence", tags=["intelligence"])

# Serve web UI (static HTML)
web_dir = Path(__file__).parent.parent / "web"


@app.get("/")
async def index():
    """Serve dashboard."""
    index_path = web_dir / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"message": "Polymarket Bots API", "docs": "/docs"}


@app.get("/health")
async def health():
    return {"status": "ok"}
