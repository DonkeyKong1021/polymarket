"""Backtest API."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from pm_platform.db import get_db
from pm_platform.db.models import BacktestRun
from pm_platform.services.backtest import run_backtest

router = APIRouter()


class BacktestRequest(BaseModel):
    strategy: str = "mid"
    assets: list[str] = ["BTC"]
    size: float = 1.0


@router.post("/run")
def run(req: BacktestRequest, db: Session = Depends(get_db)):
    """Run backtest and optionally persist result."""
    try:
        result = run_backtest(
            strategy_name=req.strategy,
            assets=req.assets,
            size=req.size,
            db_session=db,
        )
        # Persist run
        db.add(BacktestRun(
            strategy=req.strategy,
            assets=str(req.assets),
            size=req.size,
            total_pnl=result["total_pnl"],
            win_rate=result["win_rate"],
            events_count=result["events"],
            wins=result["wins"],
            losses=result["losses"],
            trades=result.get("trades"),
        ))
        db.commit()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/runs")
def list_runs(limit: int = 20, db: Session = Depends(get_db)):
    """List recent backtest runs."""
    runs = db.query(BacktestRun).order_by(BacktestRun.created_at.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "strategy": r.strategy,
            "assets": r.assets,
            "total_pnl": r.total_pnl,
            "win_rate": r.win_rate,
            "events": r.events_count,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in runs
    ]
