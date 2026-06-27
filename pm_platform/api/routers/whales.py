"""Whale tracking API — leaderboard, positions, trades, market analysis."""
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import time

from fastapi import APIRouter, HTTPException, Query

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

router = APIRouter()

# Feed cache: { "data": {...}, "ts": unix }
_feed_cache: dict | None = None
_FEED_CACHE_TTL = 60  # seconds

# Impact buckets (notional USD): high > 5000, medium 500-5000, low < 500
_IMPACT_HIGH = 5000
_IMPACT_MEDIUM = 500


# ── Leaderboard ──────────────────────────────────────────────────────────────


@router.get("/leaderboard")
def get_leaderboard(
    category: str = Query("OVERALL", description="OVERALL, POLITICS, SPORTS, CRYPTO, POP_CULTURE, BUSINESS, SCIENCE"),
    time_period: str = Query("WEEK", description="DAY, WEEK, MONTH, ALL"),
    order_by: str = Query("PNL", description="PNL or VOL"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Fetch top traders from the Polymarket leaderboard."""
    try:
        from bots.polyclient.data_api import fetch_leaderboard
        leaders = fetch_leaderboard(
            category=category,
            time_period=time_period,
            order_by=order_by,
            limit=limit,
            offset=offset,
        )
        # Normalize for the frontend
        results = []
        for entry in leaders:
            results.append({
                "rank": entry.get("rank"),
                "username": entry.get("userName") or "Anonymous",
                "wallet": entry.get("proxyWallet") or "",
                "pnl": entry.get("pnl"),
                "volume": entry.get("vol"),
                "markets_traded": entry.get("numMarkets"),
                "profile_image": entry.get("profileImage") or "",
                "x_username": entry.get("xUsername") or "",
            })
        return {"traders": results, "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Recent Whale Trades Feed (Dashboard) ──────────────────────────────────────


def _impact_from_notional(notional: float) -> str:
    if notional >= _IMPACT_HIGH:
        return "high"
    if notional >= _IMPACT_MEDIUM:
        return "medium"
    return "low"


@router.get("/feed/recent-trades")
def get_recent_whale_trades(
    category: str = Query("OVERALL", description="Leaderboard category"),
    time_period: str = Query("WEEK", description="DAY, WEEK, MONTH, ALL"),
    top_whales: int = Query(15, ge=1, le=25, description="Number of top whales to fetch trades from"),
    trades_per_whale: int = Query(5, ge=1, le=15),
    limit: int = Query(60, ge=10, le=100, description="Max merged trades to return"),
):
    """Aggregated recent trades from top leaderboard whales. Used for Dashboard feed and impact stats."""
    global _feed_cache
    cache_key = (category, time_period, top_whales, trades_per_whale, limit)
    now = time()
    if _feed_cache is not None:
        cached = _feed_cache.get("data")
        ts = _feed_cache.get("ts", 0)
        if cached and (now - ts) < _FEED_CACHE_TTL and cached.get("_key") == cache_key:
            out = {k: v for k, v in cached.items() if k != "_key"}
            return out

    try:
        from bots.polyclient.data_api import fetch_leaderboard, fetch_trades

        leaders = fetch_leaderboard(
            category=category,
            time_period=time_period,
            order_by="PNL",
            limit=top_whales,
            offset=0,
        )
        wallet_to_name = {
            (e.get("proxyWallet") or ""): (e.get("userName") or "Anonymous")
            for e in leaders
        }
        wallets = [e.get("proxyWallet") or "" for e in leaders if e.get("proxyWallet")]

        def fetch_for_wallet(w: str) -> list[dict]:
            try:
                raw = fetch_trades(user=w, limit=trades_per_whale)
                return raw or []
            except Exception:
                return []

        merged: list[dict] = []
        with ThreadPoolExecutor(max_workers=min(10, len(wallets) or 1)) as pool:
            futures = {pool.submit(fetch_for_wallet, w): w for w in wallets}
            for fut in as_completed(futures):
                wallet = futures[fut]
                try:
                    for t in fut.result():
                        price = float(t.get("price", 0) or 0)
                        size = float(t.get("size", 0) or 0)
                        notional = price * size
                        merged.append({
                            "title": t.get("title") or t.get("market") or "?",
                            "outcome": t.get("outcome") or "?",
                            "side": (t.get("side") or "?").upper(),
                            "price": price,
                            "size": size,
                            "notional": round(notional, 2),
                            "timestamp": t.get("timestamp"),
                            "wallet": wallet,
                            "username": wallet_to_name.get(wallet, "Anonymous"),
                            "impact": _impact_from_notional(notional),
                        })
                except Exception:
                    pass

        merged.sort(key=lambda x: (x.get("timestamp") or ""), reverse=True)
        merged = merged[:limit]

        buy_count = sum(1 for t in merged if (t.get("side") or "").upper() == "BUY")
        sell_count = sum(1 for t in merged if (t.get("side") or "").upper() == "SELL")
        total_notional = sum(t.get("notional", 0) or 0 for t in merged)
        n = len(merged)
        avg_trade_size = round(total_notional / n, 2) if n else 0
        high_count = sum(1 for t in merged if t.get("impact") == "high")
        medium_count = sum(1 for t in merged if t.get("impact") == "medium")
        low_count = sum(1 for t in merged if t.get("impact") == "low")

        result = {
            "trades": merged,
            "count": len(merged),
            "total_volume": round(total_notional, 2),
            "buy_orders": buy_count,
            "sell_orders": sell_count,
            "avg_trade_size": avg_trade_size,
            "impact_high": high_count,
            "impact_medium": medium_count,
            "impact_low": low_count,
        }
        _feed_cache = {"data": {**result, "_key": cache_key}, "ts": now}
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Whale Positions ──────────────────────────────────────────────────────────


@router.get("/{wallet}/positions")
def get_whale_positions(
    wallet: str,
    limit: int = Query(50, ge=1, le=200),
):
    """Fetch all current positions for a specific whale wallet."""
    try:
        from bots.polyclient.data_api import fetch_user_positions
        raw_positions = fetch_user_positions(user=wallet, limit=limit)
        positions = []
        for p in raw_positions:
            size = float(p.get("size", 0) or 0)
            if size <= 0:
                continue
            positions.append({
                "title": p.get("title") or "Unknown Market",
                "outcome": p.get("outcome") or "?",
                "size": size,
                "avg_price": float(p.get("avgPrice", 0) or 0),
                "current_value": float(p.get("currentValue", 0) or 0),
                "pnl": float(p.get("cashPnl", 0) or 0),
                "pnl_pct": float(p.get("percentPnl", 0) or 0),
                "asset": p.get("asset") or "",
                "condition_id": p.get("conditionId") or "",
                "event_slug": p.get("eventSlug") or "",
            })
        # Sort by position size descending
        positions.sort(key=lambda x: x["size"], reverse=True)
        return {"positions": positions, "count": len(positions), "wallet": wallet}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Whale Trades ─────────────────────────────────────────────────────────────


@router.get("/{wallet}/trades")
def get_whale_trades(
    wallet: str,
    limit: int = Query(50, ge=1, le=200),
):
    """Fetch recent trades for a specific whale wallet."""
    try:
        from bots.polyclient.data_api import fetch_trades
        raw_trades = fetch_trades(user=wallet, limit=limit)
        trades = []
        for t in raw_trades:
            trades.append({
                "title": t.get("title") or t.get("market") or "?",
                "outcome": t.get("outcome") or "?",
                "side": t.get("side") or "?",
                "price": float(t.get("price", 0) or 0),
                "size": float(t.get("size", 0) or 0),
                "timestamp": t.get("timestamp"),
                "transaction_hash": t.get("transactionHash") or "",
            })
        return {"trades": trades, "count": len(trades), "wallet": wallet}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Market Explorer ──────────────────────────────────────────────────────────


@router.get("/markets/active")
def get_active_markets(
    limit: int = Query(20, ge=1, le=50),
):
    """Fetch active markets across all categories."""
    try:
        from bots.polyclient.gamma import fetch_events
        events = fetch_events(active=True, closed=False, limit=limit)
        markets = []
        for ev in events:
            for m in ev.get("markets") or []:
                if not m.get("enableOrderBook"):
                    continue
                vol = float(m.get("volumeNum", 0) or m.get("volume", 0) or 0)
                markets.append({
                    "question": m.get("question") or ev.get("title", "?"),
                    "condition_id": m.get("conditionId") or "",
                    "volume": vol,
                    "clob_token_ids": m.get("clobTokenIds") or "[]",
                    "event_slug": ev.get("slug") or "",
                    "end_date": m.get("endDate") or ev.get("endDate") or "",
                })
        # Sort by volume descending
        markets.sort(key=lambda x: x["volume"], reverse=True)
        return {"markets": markets[:limit], "count": len(markets)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Market Deep Dive ─────────────────────────────────────────────────────────


@router.get("/markets/{condition_id}/analysis")
def get_market_analysis(condition_id: str):
    """Full analysis: OI, top holders, recent trades for a market."""
    try:
        from bots.polyclient.data_api import (
            fetch_open_interest,
            fetch_top_holders,
            fetch_trades,
        )

        oi = fetch_open_interest(condition_id)
        holders = fetch_top_holders(condition_id)
        trades = fetch_trades(market=condition_id, limit=15)

        top_holders = []
        for h in (holders or [])[:10]:
            top_holders.append({
                "name": h.get("name") or h.get("pseudonym") or (h.get("proxyWallet") or "?")[:14] + "...",
                "wallet": h.get("proxyWallet") or "",
                "size": float(h.get("size", 0) or 0),
                "outcome": h.get("outcome") or "?",
            })

        recent_trades = []
        for t in (trades or [])[:15]:
            recent_trades.append({
                "side": t.get("side") or "?",
                "outcome": t.get("outcome") or "?",
                "price": float(t.get("price", 0) or 0),
                "size": float(t.get("size", 0) or 0),
                "timestamp": t.get("timestamp"),
                "trader": t.get("name") or t.get("pseudonym") or "anon",
            })

        return {
            "condition_id": condition_id,
            "open_interest": oi,
            "top_holders": top_holders,
            "recent_trades": recent_trades,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
