"""Market Intelligence API — accumulation, divergence, sentiment shift per market."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import APIRouter, HTTPException, Query

from pm_platform.services.intelligence import compute_market_intelligence

router = APIRouter()

# Max trades to fetch per market for intelligence (24h can be many)
TRADES_LIMIT = 500


@router.get("/market/{market_id}")
def get_market_intelligence(
    market_id: str,
    window_hours: float = Query(24, ge=1, le=168, description="Rolling window in hours"),
):
    """
    Market intelligence: whale accumulation, divergence, and sentiment shift.

    - **whale_accumulation_score** (0–100): structured bullish accumulation by whales.
    - **whale_divergence_score** (0–100): two-sided whale battle.
    - **sentiment_shift_24h** (−100 to +100): recent change in whale flow direction.
    """
    try:
        from bots.polyclient.data_api import fetch_trades

        raw_trades = fetch_trades(market=market_id, limit=TRADES_LIMIT)
        if not raw_trades:
            return _empty_response(market_id, window_hours)

        result = compute_market_intelligence(
            trades=raw_trades,
            market_id=market_id,
            window_hours=window_hours,
            wallet_rank=None,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def _empty_response(market_id: str, window_hours: float) -> dict:
    """Response when no trades in window."""
    return {
        "market_id": market_id,
        "window_hours": window_hours,
        "whale_accumulation_score": 0,
        "whale_divergence_score": 0,
        "sentiment_shift_24h": 0,
        "net_flow_24h": 0,
        "buy_volume_24h": 0,
        "sell_volume_24h": 0,
        "unique_whales_active": 0,
        "buy_whale_count": 0,
        "sell_whale_count": 0,
        "high_impact_trades": 0,
        "medium_impact_trades": 0,
        "low_impact_trades": 0,
        "top_whale_share": 0.0,
        "cluster_signal": False,
        "cluster_strength": 0,
        "notes": ["No trades in window."],
    }
