"""Shared data models for the dry-run bot."""
from dataclasses import dataclass, field
from typing import Literal


@dataclass
class FiveMinEvent:
    """Normalized 5-minute Up/Down event from Gamma."""
    event_id: str
    slug: str
    market_id: str
    up_token_id: str
    down_token_id: str
    window_start_utc: str  # ISO datetime
    window_end_utc: str    # ISO datetime
    asset: str = "BTC"     # BTC, ETH, XRP, etc.


@dataclass
class PaperOrder:
    """Simulated order (not sent to PolyMarket)."""
    event_slug: str
    token_id: str
    side: Literal["Up", "Down"]
    price: float
    size: float
    timestamp: str  # ISO datetime
    asset: str = "BTC"
