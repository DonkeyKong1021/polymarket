"""Backtest service - runs strategies against stored resolutions."""
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _synthetic_book(price: float = 0.50) -> dict:
    return {
        "bids": [{"price": str(price - 0.01), "size": "100"}],
        "asks": [{"price": str(price + 0.01), "size": "100"}],
        "min_order_size": 0,
        "tick_size": 0.01,
    }


def run_backtest(strategy_name: str, assets: list[str], size: float = 1.0, db_session=None) -> dict:
    """Run backtest using resolutions from DB."""
    from pm_platform.db import SessionLocal
    from pm_platform.db.models import BacktestResolution

    five_min_path = ROOT / "5_min_crypto"
    if str(five_min_path) not in sys.path:
        sys.path.insert(0, str(five_min_path))
    from src.models import FiveMinEvent
    from src.strategy import get_strategy

    db = db_session or SessionLocal()
    try:
        resolutions = db.query(BacktestResolution).filter(
            BacktestResolution.asset.in_(assets)
        ).all()
    finally:
        if not db_session:
            db.close()

    if not resolutions:
        return {"events": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "total_pnl": 0.0,
                "by_asset": {}, "trades": []}

    book_up = _synthetic_book(0.50)
    book_down = _synthetic_book(0.50)
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    strategy = get_strategy(strategy_name, size=size)

    trades = []
    by_asset = {}

    for res in resolutions:
        ev = FiveMinEvent(
            event_id=res.slug,
            slug=res.slug,
            market_id="",
            up_token_id=res.up_token_id,
            down_token_id=res.down_token_id,
            window_start_utc=res.window_start_utc,
            window_end_utc=res.window_end_utc,
            asset=res.asset,
        )
        orders = strategy.run(ev, book_up, book_down, now)
        if not orders:
            continue

        outcome = res.outcome
        for o in orders:
            cost = o.price * o.size
            payout = o.size * (1.0 if o.side == outcome else 0.0)
            pnl = payout - cost

            trades.append({
                "slug": ev.slug,
                "asset": ev.asset,
                "side": o.side,
                "outcome": outcome,
                "price": o.price,
                "size": o.size,
                "pnl": pnl,
                "won": pnl > 0,
            })

            a = ev.asset
            if a not in by_asset:
                by_asset[a] = {"events": 0, "wins": 0, "pnl": 0.0}
            by_asset[a]["events"] += 1
            by_asset[a]["pnl"] += pnl
            if pnl > 0:
                by_asset[a]["wins"] += 1

    wins = sum(1 for t in trades if t["won"])
    losses = len(trades) - wins
    total_pnl = sum(t["pnl"] for t in trades)
    for v in by_asset.values():
        v["win_rate"] = v["wins"] / v["events"] if v["events"] else 0.0

    return {
        "events": len(trades),
        "wins": wins,
        "losses": losses,
        "win_rate": wins / len(trades) if trades else 0.0,
        "total_pnl": total_pnl,
        "by_asset": by_asset,
        "trades": trades,
    }
