"""SQLAlchemy models for backtest data and jobs."""
from datetime import datetime
from sqlalchemy import Column, DateTime, Float, Integer, String, Text, JSON
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class BacktestEvent(Base):
    """Closed 5-min event from Gamma."""
    __tablename__ = "backtest_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    asset = Column(String(10), nullable=False, index=True)
    up_token_id = Column(String(128), nullable=False)
    down_token_id = Column(String(128), nullable=False)
    window_start_utc = Column(String(64), nullable=False)
    window_end_utc = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class BacktestResolution(Base):
    """Resolved outcome for an event."""
    __tablename__ = "backtest_resolutions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(255), unique=True, nullable=False, index=True)
    asset = Column(String(10), nullable=False, index=True)
    outcome = Column(String(10), nullable=False)  # Up or Down
    price_start = Column(Float, nullable=False)
    price_end = Column(Float, nullable=False)
    window_start_utc = Column(String(64), nullable=False)
    window_end_utc = Column(String(64), nullable=False)
    up_token_id = Column(String(128), nullable=False)
    down_token_id = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class BacktestRun(Base):
    """Record of a backtest execution."""
    __tablename__ = "backtest_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy = Column(String(50), nullable=False, index=True)
    assets = Column(String(100), nullable=False)  # JSON array as string
    size = Column(Float, default=1.0)
    total_pnl = Column(Float, nullable=False)
    win_rate = Column(Float, nullable=False)
    events_count = Column(Integer, nullable=False)
    wins = Column(Integer, nullable=False)
    losses = Column(Integer, nullable=False)
    trades = Column(JSON, nullable=True)  # Full trade log
    created_at = Column(DateTime, default=datetime.utcnow)


class Job(Base):
    """Background job tracking."""
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_type = Column(String(50), nullable=False, index=True)  # collect_data, backtest, scan
    status = Column(String(20), nullable=False, default="pending")  # pending, running, done, failed
    params = Column(JSON, nullable=True)  # Input params
    result = Column(JSON, nullable=True)  # Output
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class XPost(Base):
    """Scraped X/Twitter posts from @Polymarket (Playwright)."""
    __tablename__ = "x_posts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    tweet_id = Column(String(32), unique=True, nullable=False, index=True)  # from URL /status/{id}
    text = Column(Text, nullable=False)
    url = Column(String(512), nullable=False)
    created_at = Column(String(64), nullable=True)  # ISO from X
    scraped_at = Column(DateTime, default=datetime.utcnow)
