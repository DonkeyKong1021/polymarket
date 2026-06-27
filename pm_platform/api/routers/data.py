"""Data collection API — stats, collect, browse events & resolutions."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from pm_platform.db import get_db
from pm_platform.db.models import BacktestEvent, BacktestResolution, Job
from pm_platform.services.data_collector import collect_and_resolve

router = APIRouter()


# ── Schemas ───────────────────────────────────────────────────────────────────


class CollectRequest(BaseModel):
    assets: list[str] = ["BTC"]
    limit: int = 50


class MarketSnapshotRequest(BaseModel):
    limit: int = 20
    active: bool = True


class WhaleSnapshotRequest(BaseModel):
    category: str = "OVERALL"
    time_period: str = "WEEK"
    order_by: str = "PNL"
    limit: int = 10


class TradeHistoryRequest(BaseModel):
    condition_id: str
    limit: int = 50


class PriceHistoryRequest(BaseModel):
    token_id: str
    interval: str = "1d"
    fidelity: int = 60


# ── Stats ─────────────────────────────────────────────────────────────────────


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """Rich data statistics with per-asset breakdowns."""
    from sqlalchemy import func

    events_total = db.query(BacktestEvent).count()
    resolutions_total = db.query(BacktestResolution).count()

    # Per-asset breakdown
    by_asset = {}
    for row in (
        db.query(
            BacktestResolution.asset,
            func.count(BacktestResolution.id),
        )
        .group_by(BacktestResolution.asset)
        .all()
    ):
        by_asset[row[0]] = row[1]

    # Outcome distribution
    outcome_counts = {}
    for row in (
        db.query(
            BacktestResolution.outcome,
            func.count(BacktestResolution.id),
        )
        .group_by(BacktestResolution.outcome)
        .all()
    ):
        outcome_counts[row[0]] = row[1]

    # Assets list (unique)
    assets_list = sorted(by_asset.keys()) if by_asset else []

    # Latest collection timestamp
    latest = (
        db.query(BacktestResolution.created_at)
        .order_by(BacktestResolution.created_at.desc())
        .first()
    )
    last_collected = latest[0].isoformat() if latest and latest[0] else None

    return {
        "events_total": events_total,
        "resolutions_total": resolutions_total,
        "by_asset": by_asset,
        "outcome_counts": outcome_counts,
        "assets_list": assets_list,
        "last_collected": last_collected,
    }


# ── Browse Events ─────────────────────────────────────────────────────────────


@router.get("/events")
def list_events(
    asset: Optional[str] = Query(None, description="Filter by asset ticker"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Browse stored backtest events with optional asset filter."""
    q = db.query(BacktestEvent).order_by(BacktestEvent.created_at.desc())
    if asset:
        q = q.filter(BacktestEvent.asset == asset.upper())
    total = q.count()
    events = q.offset(offset).limit(limit).all()
    return {
        "events": [
            {
                "id": e.id,
                "slug": e.slug,
                "asset": e.asset,
                "window_start": e.window_start_utc,
                "window_end": e.window_end_utc,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# ── Browse Resolutions ───────────────────────────────────────────────────────


@router.get("/resolutions")
def list_resolutions(
    asset: Optional[str] = Query(None, description="Filter by asset ticker"),
    outcome: Optional[str] = Query(None, description="Filter by outcome (Up/Down)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Browse stored resolutions with optional filters."""
    q = db.query(BacktestResolution).order_by(BacktestResolution.created_at.desc())
    if asset:
        q = q.filter(BacktestResolution.asset == asset.upper())
    if outcome:
        q = q.filter(BacktestResolution.outcome == outcome.capitalize())
    total = q.count()
    resolutions = q.offset(offset).limit(limit).all()
    return {
        "resolutions": [
            {
                "id": r.id,
                "slug": r.slug,
                "asset": r.asset,
                "outcome": r.outcome,
                "price_start": r.price_start,
                "price_end": r.price_end,
                "pct_change": round(
                    ((r.price_end - r.price_start) / r.price_start) * 100, 3
                )
                if r.price_start
                else 0,
                "window_start": r.window_start_utc,
                "window_end": r.window_end_utc,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in resolutions
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# ── Delete Data ───────────────────────────────────────────────────────────────


@router.delete("/clear")
def clear_data(
    asset: Optional[str] = Query(None, description="Clear only a specific asset, or all if omitted"),
    db: Session = Depends(get_db),
):
    """Delete stored events and resolutions (optionally per-asset)."""
    if asset:
        a = asset.upper()
        ev_count = db.query(BacktestEvent).filter(BacktestEvent.asset == a).delete()
        res_count = db.query(BacktestResolution).filter(BacktestResolution.asset == a).delete()
    else:
        ev_count = db.query(BacktestEvent).delete()
        res_count = db.query(BacktestResolution).delete()
    db.commit()
    return {"events_deleted": ev_count, "resolutions_deleted": res_count}


# ── Market Snapshot ────────────────────────────────────────────────────────────

# Only enrich this many top markets with midpoint/OI; rest get volume-only (faster)
_MARKET_SNAPSHOT_ENRICH_LIMIT = 12
# Per-market timeout when enriching (seconds)
_MARKET_SNAPSHOT_ENRICH_TIMEOUT = 8


def _enrich_one_market(pending: dict) -> dict:
    """Fetch mid_yes, mid_no, OI for one market; used in thread pool."""
    from bots.polyclient import data_api, clob as clob_client

    mid_yes = mid_no = oi = None
    tokens = pending.get("_tokens") or []
    cid = pending.get("condition_id") or ""

    if len(tokens) >= 2:
        try:
            mid_yes = clob_client.fetch_midpoint(tokens[0])
        except Exception:
            pass
        try:
            mid_no = clob_client.fetch_midpoint(tokens[1])
        except Exception:
            pass
    if cid:
        try:
            oi = data_api.fetch_open_interest(cid)
        except Exception:
            pass

    out = {k: v for k, v in pending.items() if not k.startswith("_")}
    out["mid_yes"] = mid_yes
    out["mid_no"] = mid_no
    out["open_interest"] = oi
    out["total"] = (
        round((mid_yes or 0) + (mid_no or 0), 4) if (mid_yes is not None or mid_no is not None) else None
    )
    return out


@router.post("/snapshot/markets")
def snapshot_markets(req: MarketSnapshotRequest):
    """Fetch a snapshot of active markets with volume, OI, and pricing data.
    Enriches markets in parallel with a per-market timeout to avoid hanging."""
    try:
        import json

        from bots.polyclient.gamma import fetch_events

        events = fetch_events(active=req.active, closed=False, limit=req.limit)
        pending_list: list[dict] = []
        for ev in events:
            for m in ev.get("markets") or []:
                if not m.get("enableOrderBook"):
                    continue
                cid = m.get("conditionId") or ""
                raw_tokens = m.get("clobTokenIds", "[]")
                tokens = json.loads(raw_tokens) if isinstance(raw_tokens, str) else raw_tokens
                vol = float(m.get("volumeNum", 0) or m.get("volume", 0) or 0)
                pending_list.append({
                    "question": m.get("question") or ev.get("title", "?"),
                    "condition_id": cid,
                    "volume": vol,
                    "open_interest": None,
                    "mid_yes": None,
                    "mid_no": None,
                    "total": None,
                    "end_date": m.get("endDate") or ev.get("endDate") or "",
                    "category": ev.get("category") or "",
                    "_tokens": tokens,
                })

        # Sort by volume descending; only enrich top N for speed (rest get volume-only)
        pending_list.sort(key=lambda x: x["volume"], reverse=True)
        to_enrich = pending_list[:_MARKET_SNAPSHOT_ENRICH_LIMIT]
        volume_only = pending_list[_MARKET_SNAPSHOT_ENRICH_LIMIT:]

        results = []
        if to_enrich:
            max_workers = min(16, max(2, len(to_enrich)))
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                futures = {pool.submit(_enrich_one_market, p): p for p in to_enrich}
                for fut in futures:
                    try:
                        results.append(fut.result(timeout=_MARKET_SNAPSHOT_ENRICH_TIMEOUT))
                    except (FuturesTimeoutError, Exception):
                        p = futures[fut]
                        results.append({k: v for k, v in p.items() if not k.startswith("_")})
        for p in volume_only:
            results.append({k: v for k, v in p.items() if not k.startswith("_")})

        return {"markets": results[: req.limit], "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Whale Activity Snapshot ───────────────────────────────────────────────────


@router.post("/snapshot/whales")
def snapshot_whales(req: WhaleSnapshotRequest):
    """Fetch a snapshot of top whale positions and recent trades."""
    try:
        from bots.polyclient.data_api import (
            fetch_leaderboard,
            fetch_user_positions,
            fetch_trades,
        )

        leaders = fetch_leaderboard(
            category=req.category,
            time_period=req.time_period,
            order_by=req.order_by,
            limit=req.limit,
        )

        whales = []
        for entry in leaders:
            wallet = entry.get("proxyWallet") or ""
            name = entry.get("userName") or "Anonymous"
            pnl = entry.get("pnl")
            volume = entry.get("vol")

            # Fetch positions + trades per whale
            positions = []
            trades = []
            try:
                raw_pos = fetch_user_positions(user=wallet, limit=10)
                positions = [
                    {
                        "title": p.get("title", "?"),
                        "outcome": p.get("outcome", "?"),
                        "size": float(p.get("size", 0) or 0),
                        "avg_price": float(p.get("avgPrice", 0) or 0),
                        "pnl": float(p.get("cashPnl", 0) or 0),
                    }
                    for p in raw_pos
                    if float(p.get("size", 0) or 0) > 0
                ]
            except Exception:
                pass

            try:
                raw_trades = fetch_trades(user=wallet, limit=10)
                trades = [
                    {
                        "title": t.get("title") or t.get("market") or "?",
                        "side": t.get("side", "?"),
                        "price": float(t.get("price", 0) or 0),
                        "size": float(t.get("size", 0) or 0),
                    }
                    for t in raw_trades
                ]
            except Exception:
                pass

            whales.append({
                "name": name,
                "wallet": wallet,
                "pnl": pnl,
                "volume": volume,
                "positions_count": len(positions),
                "trades_count": len(trades),
                "positions": positions[:5],
                "recent_trades": trades[:5],
            })

        return {"whales": whales, "count": len(whales)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Trade History ─────────────────────────────────────────────────────────────


@router.post("/snapshot/trades")
def snapshot_trades(req: TradeHistoryRequest):
    """Fetch trade history for a specific market by condition ID."""
    try:
        from bots.polyclient.data_api import fetch_trades

        raw = fetch_trades(market=req.condition_id, limit=req.limit)
        trades = []
        for t in raw:
            trades.append({
                "title": t.get("title") or t.get("market") or "?",
                "outcome": t.get("outcome") or "?",
                "side": t.get("side") or "?",
                "price": float(t.get("price", 0) or 0),
                "size": float(t.get("size", 0) or 0),
                "trader": t.get("name") or t.get("pseudonym") or "anon",
                "timestamp": t.get("timestamp"),
            })

        buy_vol = sum(t["size"] for t in trades if t["side"].upper() == "BUY")
        sell_vol = sum(t["size"] for t in trades if t["side"].upper() != "BUY")
        return {
            "trades": trades,
            "count": len(trades),
            "buy_volume": buy_vol,
            "sell_volume": sell_vol,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Price History ─────────────────────────────────────────────────────────────


@router.post("/snapshot/prices")
def snapshot_prices(req: PriceHistoryRequest):
    """Fetch price history for a token ID."""
    try:
        from data_api import __path__ as _da_path  # noqa
        # Try to import from the data_api module
        from importlib import import_module
        mod = import_module("data_api.02_price_history")
        history = mod.fetch_price_history(
            token_id=req.token_id,
            interval=req.interval,
            fidelity=req.fidelity,
        )
        return {"prices": history, "count": len(history), "token_id": req.token_id}
    except ImportError:
        # Fallback: fetch from CLOB directly
        import requests
        url = f"https://clob.polymarket.com/prices-history"
        params = {"market": req.token_id, "interval": req.interval, "fidelity": req.fidelity}
        resp = requests.get(url, params=params, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            history = data.get("history") or data if isinstance(data, list) else []
            return {"prices": history, "count": len(history), "token_id": req.token_id}
        raise HTTPException(status_code=resp.status_code, detail="Price history fetch failed")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── 5-Min Crypto Collection ──────────────────────────────────────────────────


@router.post("/collect")
def collect_data(req: CollectRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Trigger data collection (runs in background)."""
    job = Job(job_type="collect_data", status="pending", params=req.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    job_id = job.id
    assets, limit = req.assets, req.limit

    def run():
        from pm_platform.db import SessionLocal
        db2 = SessionLocal()
        j = db2.query(Job).get(job_id)
        try:
            if j:
                j.status = "running"
                db2.commit()
            result = collect_and_resolve(assets=assets, limit=limit)
            if j:
                j.status = "done"
                j.result = result
                j.completed_at = datetime.utcnow()
                db2.commit()
        except Exception as e:
            if j:
                j.status = "failed"
                j.error = str(e)
                j.completed_at = datetime.utcnow()
                db2.commit()
        finally:
            db2.close()

    background_tasks.add_task(run)
    return {"job_id": job_id, "status": "pending"}


@router.post("/collect/sync")
def collect_data_sync(req: CollectRequest):
    """Collect data synchronously (use for small batches)."""
    try:
        result = collect_and_resolve(assets=req.assets, limit=req.limit)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
