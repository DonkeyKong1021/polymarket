"""Backtest mode: replay closed events, run strategy, resolve with historical prices."""
import logging
import time

from .gamma_client import fetch_events
from .clob_client import fetch_book
from .ledger import PaperLedger
from .price_feed import PriceFeed
from .resolver import now_utc_iso, resolve_outcome
from .strategy import Strategy

logger = logging.getLogger(__name__)


def _synthetic_book(price: float = 0.50) -> dict:
    """Create a synthetic orderbook at the given price (for closed markets)."""
    return {
        "bids": [{"price": str(price - 0.01), "size": "100"}],
        "asks": [{"price": str(price + 0.01), "size": "100"}],
        "min_order_size": 0,
        "tick_size": 0.01,
    }


def run_backtest(
    strategy: Strategy,
    price_feed: PriceFeed,
    ledger: PaperLedger,
    assets: list[str] | None = None,
    limit: int = 100,
    base_url: str | None = None,
    clob_base_url: str | None = None,
) -> None:
    """Fetch closed events, simulate strategy, resolve all, print summary."""
    assets = assets or ["BTC"]
    events = fetch_events(assets=assets, closed=True, limit=limit, base_url=base_url)
    if not events:
        logger.info("No closed events found for backtest.")
        return
    logger.info("Backtesting %d closed events for %s", len(events), ",".join(assets))
    now = now_utc_iso()
    resolved_count = 0
    for i, event in enumerate(events):
        if ledger.is_resolved(event.slug):
            continue

        # Closed markets have no CLOB books, use synthetic 50/50
        book_up = _synthetic_book(0.50)
        book_down = _synthetic_book(0.50)

        orders = strategy.run(event, book_up, book_down, now)
        if orders:
            ledger.add_orders(orders)

        # Resolve with price feed (small delay to avoid rate limits)
        if i > 0 and i % 5 == 0:
            time.sleep(0.5)

        outcome, price_start, price_end = resolve_outcome(
            price_feed, event.window_start_utc, event.window_end_utc, asset=event.asset,
        )
        if outcome is None:
            logger.warning("Could not resolve %s (price fetch failed)", event.slug)
            continue
        rec = ledger.mark_resolved(
            event.slug, outcome, price_start or 0.0, price_end or 0.0, now, asset=event.asset,
        )
        resolved_count += 1
        logger.info(
            "[%d/%d] %s [%s]: %s (%s %.2f -> %.2f) P&L=%+.2f",
            resolved_count, len(events),
            event.slug, event.asset, outcome,
            event.asset, price_start or 0, price_end or 0, rec.pnl,
        )

    # Summary
    stats = ledger.stats()
    logger.info("── Backtest Summary ──")
    logger.info("Events: %d | Wins: %d | Losses: %d | Win Rate: %.1f%%",
                stats["total_events"], stats["wins"], stats["losses"], stats["win_rate"] * 100)
    logger.info("Total P&L: $%+.2f | Avg P&L: $%+.4f | Best: $%+.4f | Worst: $%+.4f",
                stats["total_pnl"], stats["avg_pnl"], stats["best_pnl"], stats["worst_pnl"])
    for asset_name, a_stats in stats.get("by_asset", {}).items():
        logger.info("  %s: %d events, %.1f%% win, P&L=$%+.2f",
                     asset_name, a_stats["events"], a_stats["win_rate"] * 100, a_stats["pnl"])
