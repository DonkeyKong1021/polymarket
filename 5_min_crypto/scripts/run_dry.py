#!/usr/bin/env python3
"""PolyMarket 5-min crypto dry-run bot.

Modes:
  live    – poll for new events, simulate orders, resolve when windows end.
  backtest – replay closed events with historical prices.
  report  – print stats / export CSV from an existing ledger file.

Examples:
  python scripts/run_dry.py live
  python scripts/run_dry.py live --assets BTC ETH --strategy kelly
  python scripts/run_dry.py backtest --assets BTC --strategy undervalued
  python scripts/run_dry.py report --csv results.csv
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

# Add project root for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from src.backtest import run_backtest
from src.clob_client import fetch_book
from src.gamma_client import fetch_events, is_window_tradeable
from src.ledger import PaperLedger
from src.models import FiveMinEvent
from src.price_feed import get_price_feed
from src.resolver import now_utc_iso, resolve_outcome
from src.strategy import STRATEGIES, get_strategy

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

DEFAULT_LEDGER = "data/ledger.json"
POLL_INTERVAL_SEC = 90
RESOLVE_INTERVAL_SEC = 300


# ── Live mode ────────────────────────────────────────────────

def run_once(ledger: PaperLedger, strategy, assets: list[str], live: bool = False, max_size: float | None = None) -> None:
    """Discover events, run strategy for new ones, append paper orders (or place live)."""
    from src.live_trader import place_orders
    events = fetch_events(assets=assets, closed=False, limit=100, base_url=config.GAMMA_BASE_URL)
    now = now_utc_iso()
    seen = ledger.event_slugs_with_orders()
    for event in events:
        if event.slug in seen:
            continue
        if not is_window_tradeable(event):
            continue
        try:
            book_up = fetch_book(event.up_token_id, base_url=config.CLOB_BASE_URL)
            book_down = fetch_book(event.down_token_id, base_url=config.CLOB_BASE_URL)
        except Exception as e:
            logger.warning("CLOB fetch failed for %s: %s", event.slug, e)
            continue
        orders = strategy.run(event, book_up, book_down, now)
        if orders:
            if live:
                placed = place_orders(orders, max_size=max_size)
                if placed > 0:
                    ledger.add_orders(orders)
                    seen.add(event.slug)
            else:
                ledger.add_orders(orders)
                seen.add(event.slug)
                for o in orders:
                    logger.info(
                        "Paper order: %s [%s] %s @ %.4f x %.1f",
                        event.slug, o.asset, o.side, o.price, o.size,
                    )


def resolve_pending(ledger: PaperLedger, assets: list[str]) -> None:
    """Resolve events whose window has ended."""
    from datetime import datetime, timezone

    events_open = fetch_events(assets=assets, closed=False, limit=100, base_url=config.GAMMA_BASE_URL)
    events_closed = fetch_events(assets=assets, closed=True, limit=100, base_url=config.GAMMA_BASE_URL)
    all_events: dict[str, FiveMinEvent] = {e.slug: e for e in events_open}
    for e in events_closed:
        all_events.setdefault(e.slug, e)

    now = now_utc_iso()
    feed = get_price_feed(config.PRICE_SOURCE, config.CHAINLINK_API_KEY)
    for slug in list(ledger.event_slugs_with_orders()):
        if ledger.is_resolved(slug):
            continue
        event = all_events.get(slug)
        if not event:
            continue
        try:
            end_dt = datetime.fromisoformat(event.window_end_utc.replace("Z", "+00:00"))
            if end_dt.tzinfo is None:
                end_dt = end_dt.replace(tzinfo=timezone.utc)
            if end_dt.timestamp() > datetime.now(timezone.utc).timestamp():
                continue
        except Exception:
            continue
        outcome, price_start, price_end = resolve_outcome(
            feed, event.window_start_utc, event.window_end_utc, asset=event.asset,
        )
        if outcome is None:
            logger.warning("Could not resolve %s (price fetch failed)", slug)
            continue
        rec = ledger.mark_resolved(
            slug, outcome, price_start or 0.0, price_end or 0.0, now, asset=event.asset,
        )
        logger.info(
            "Resolved %s [%s]: %s (%s %.2f -> %.2f) P&L=%.2f",
            slug, event.asset, outcome, event.asset, price_start or 0, price_end or 0, rec.pnl,
        )


def cmd_live(args: argparse.Namespace) -> None:
    ledger = PaperLedger(persist_path=args.ledger)
    strategy = get_strategy(args.strategy, base_url=config.CLOB_BASE_URL)
    assets = args.assets
    live = getattr(args, "live", False)
    max_size = getattr(args, "max_size", None)
    mode = "LIVE" if live else "dry-run"
    logger.info("%s: assets=%s strategy=%s ledger=%s", mode, assets, args.strategy, args.ledger)
    if live:
        import os
        if not os.environ.get("POLYMARKET_PRIVATE_KEY") or not os.environ.get("POLYMARKET_FUNDER"):
            logger.error("LIVE mode requires POLYMARKET_PRIVATE_KEY and POLYMARKET_FUNDER")
            return
    last_resolve = 0.0
    while True:
        try:
            run_once(ledger, strategy, assets, live=live, max_size=max_size)
            t = time.time()
            if t - last_resolve >= RESOLVE_INTERVAL_SEC:
                resolve_pending(ledger, assets)
                last_resolve = t
                s = ledger.stats()
                logger.info(
                    "P&L=%.2f | events=%d wins=%d wr=%.0f%%",
                    s["total_pnl"], s["total_events"], s["wins"], s["win_rate"] * 100,
                )
        except KeyboardInterrupt:
            s = ledger.stats()
            logger.info("Stopping. P&L=%.2f wins=%d/%d", s["total_pnl"], s["wins"], s["total_events"])
            break
        except Exception as e:
            logger.exception("Loop error: %s", e)
        time.sleep(POLL_INTERVAL_SEC)


# ── Backtest mode ────────────────────────────────────────────

def cmd_backtest(args: argparse.Namespace) -> None:
    ledger = PaperLedger(persist_path=args.ledger)
    strategy = get_strategy(args.strategy, base_url=config.CLOB_BASE_URL)
    feed = get_price_feed(config.PRICE_SOURCE, config.CHAINLINK_API_KEY)
    logger.info("Backtest: assets=%s strategy=%s", args.assets, args.strategy)
    run_backtest(
        strategy=strategy,
        price_feed=feed,
        ledger=ledger,
        assets=args.assets,
        limit=args.limit,
        base_url=config.GAMMA_BASE_URL,
        clob_base_url=config.CLOB_BASE_URL,
    )
    if args.csv:
        ledger.export_csv(args.csv)


# ── Report mode ──────────────────────────────────────────────

def cmd_report(args: argparse.Namespace) -> None:
    ledger = PaperLedger(persist_path=args.ledger)
    s = ledger.stats()
    if s["total_events"] == 0:
        logger.info("No resolved events in ledger.")
        return
    print("\n── Summary ─────────────────────────────")
    print(f"  Total events : {s['total_events']}")
    print(f"  Wins / Losses: {s['wins']} / {s['losses']}")
    print(f"  Win rate     : {s['win_rate']:.1%}")
    print(f"  Total P&L    : ${s['total_pnl']:+.2f}")
    print(f"  Avg P&L      : ${s['avg_pnl']:+.4f}")
    print(f"  Best / Worst : ${s['best_pnl']:+.4f} / ${s['worst_pnl']:+.4f}")
    if s["by_asset"]:
        print("\n── By Asset ────────────────────────────")
        for asset, a in s["by_asset"].items():
            print(f"  {asset:>4}: {a['events']:>4} events  {a['win_rate']:.0%} win  P&L=${a['pnl']:+.2f}")
    daily = ledger.daily_pnl()
    if daily:
        print("\n── Daily P&L ───────────────────────────")
        for day, pnl in daily.items():
            print(f"  {day}: ${pnl:+.2f}")
    print()
    if args.csv:
        ledger.export_csv(args.csv)
        print(f"Exported to {args.csv}")


# ── CLI ──────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="PolyMarket 5-min crypto dry-run bot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--ledger", default=DEFAULT_LEDGER,
        help="Path to ledger JSON file (default: %(default)s)",
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    # live
    p_live = sub.add_parser("live", help="Poll for new events and simulate (or place) orders")
    p_live.add_argument("--assets", nargs="+", default=["BTC"], choices=["BTC", "ETH", "XRP"],
                        help="Assets to trade (default: BTC)")
    p_live.add_argument("--strategy", default="mid", choices=list(STRATEGIES),
                        help="Strategy name (default: mid)")
    p_live.add_argument("--live", action="store_true",
                        help="Place real orders (default: paper only)")
    p_live.add_argument("--max-size", type=float, default=None,
                        help="Max shares per order in live mode")
    p_live.set_defaults(func=cmd_live)

    # backtest
    p_bt = sub.add_parser("backtest", help="Replay closed events with historical prices")
    p_bt.add_argument("--assets", nargs="+", default=["BTC"], choices=["BTC", "ETH", "XRP"],
                       help="Assets to backtest (default: BTC)")
    p_bt.add_argument("--strategy", default="mid", choices=list(STRATEGIES),
                       help="Strategy name (default: mid)")
    p_bt.add_argument("--limit", type=int, default=100, help="Max events to fetch (default: 100)")
    p_bt.add_argument("--csv", default="", help="Export results to CSV")
    p_bt.set_defaults(func=cmd_backtest)

    # report
    p_rpt = sub.add_parser("report", help="Print stats from existing ledger")
    p_rpt.add_argument("--csv", default="", help="Export results to CSV")
    p_rpt.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
