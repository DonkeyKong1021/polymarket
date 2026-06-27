"""Resolve 5-min market outcome (Up/Down) from price at window start/end."""
from datetime import datetime, timezone
from typing import Literal

from .price_feed import PriceFeed


def resolve_outcome(
    price_feed: PriceFeed,
    window_start_utc: str,
    window_end_utc: str,
    asset: str = "BTC",
) -> tuple[Literal["Up", "Down"] | None, float | None, float | None]:
    """Resolve to Up if price_end >= price_start, else Down.

    Returns (outcome, price_start, price_end). outcome is None if fetch fails.
    """
    price_start = price_feed.get_price_at(asset, window_start_utc)
    price_end = price_feed.get_price_at(asset, window_end_utc)
    if price_start is None or price_end is None:
        return None, price_start, price_end
    outcome: Literal["Up", "Down"] = "Up" if price_end >= price_start else "Down"
    return outcome, price_start, price_end


def now_utc_iso() -> str:
    """Current time in UTC ISO format."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
