"""Pluggable strategy: produces simulated orders from event + orderbooks."""
import math
from typing import List, Protocol

from .clob_client import best_ask, best_bid, fetch_midpoint
from .models import FiveMinEvent, PaperOrder


class Strategy(Protocol):
    """Strategy produces paper orders from event and orderbook data."""

    name: str

    def run(
        self,
        event: FiveMinEvent,
        book_up: dict,
        book_down: dict,
        timestamp: str,
    ) -> List[PaperOrder]:
        """Return list of simulated orders (not sent to PolyMarket)."""
        ...


# ── Helpers ──────────────────────────────────────────────────

def _mid_or_none(book: dict, token_id: str, base_url: str | None) -> float | None:
    """Midpoint if available, else (best_bid + best_ask)/2 from book."""
    mid = fetch_midpoint(token_id, base_url)
    if mid is not None:
        return mid
    bid = best_bid(book)
    ask = best_ask(book)
    if bid is not None and ask is not None:
        return (bid + ask) / 2
    return ask if ask is not None else bid


def _both_mids(
    event: FiveMinEvent,
    book_up: dict,
    book_down: dict,
    base_url: str | None,
) -> tuple[float | None, float | None]:
    """Return (mid_up, mid_down)."""
    return (
        _mid_or_none(book_up, event.up_token_id, base_url),
        _mid_or_none(book_down, event.down_token_id, base_url),
    )


# ── Strategies ───────────────────────────────────────────────

class MidStrategy:
    """Buy 1 share of the outcome with better implied odds at mid (higher mid = more likely)."""

    name = "mid"

    def __init__(self, size: float = 1.0, base_url: str | None = None):
        self.size = size
        self._base_url = base_url

    def run(
        self,
        event: FiveMinEvent,
        book_up: dict,
        book_down: dict,
        timestamp: str,
    ) -> List[PaperOrder]:
        mid_up, mid_down = _both_mids(event, book_up, book_down, self._base_url)
        if mid_up is None and mid_down is None:
            return []
        if mid_up is not None and (mid_down is None or mid_up >= mid_down):
            price, side, token_id = mid_up, "Up", event.up_token_id
        else:
            price, side, token_id = (mid_down or 0.0), "Down", event.down_token_id
        return [PaperOrder(
            event_slug=event.slug, token_id=token_id, side=side,
            price=price, size=self.size, timestamp=timestamp, asset=event.asset,
        )]


class BestAskStrategy:
    """Buy 1 share of Up at best ask (simple test strategy)."""

    name = "best_ask"

    def __init__(self, size: float = 1.0):
        self.size = size

    def run(
        self,
        event: FiveMinEvent,
        book_up: dict,
        book_down: dict,
        timestamp: str,
    ) -> List[PaperOrder]:
        ask = best_ask(book_up)
        if ask is None:
            return []
        return [PaperOrder(
            event_slug=event.slug, token_id=event.up_token_id, side="Up",
            price=ask, size=self.size, timestamp=timestamp, asset=event.asset,
        )]


class UndervaluedStrategy:
    """Buy the outcome whose mid is below a threshold (i.e. market undervalues it).

    If mid_up < threshold, buy Up (expecting the market is wrong).
    If mid_down < threshold, buy Down.
    If both are below threshold, buy the cheaper one (bigger edge).
    If neither is below threshold, skip.
    """

    name = "undervalued"

    def __init__(
        self,
        threshold: float = 0.48,
        size: float = 1.0,
        base_url: str | None = None,
    ):
        self.threshold = threshold
        self.size = size
        self._base_url = base_url

    def run(
        self,
        event: FiveMinEvent,
        book_up: dict,
        book_down: dict,
        timestamp: str,
    ) -> List[PaperOrder]:
        mid_up, mid_down = _both_mids(event, book_up, book_down, self._base_url)
        candidates: list[tuple[str, str, float]] = []
        if mid_up is not None and mid_up < self.threshold:
            candidates.append(("Up", event.up_token_id, mid_up))
        if mid_down is not None and mid_down < self.threshold:
            candidates.append(("Down", event.down_token_id, mid_down))
        if not candidates:
            return []
        # Pick the cheaper (bigger edge)
        candidates.sort(key=lambda c: c[2])
        side, token_id, price = candidates[0]
        return [PaperOrder(
            event_slug=event.slug, token_id=token_id, side=side,
            price=price, size=self.size, timestamp=timestamp, asset=event.asset,
        )]


class KellyStrategy:
    """Size based on Kelly criterion: bet = (bp - q) / b.

    Assumes each outcome is a coin-flip (true prob 0.5) unless the mid
    suggests otherwise.  Uses mid as the market-implied probability and
    calculates the edge relative to a fair 50/50.

    bankroll: total simulated bankroll ($).
    max_fraction: cap on Kelly fraction (e.g. 0.25 = quarter-Kelly).
    """

    name = "kelly"

    def __init__(
        self,
        bankroll: float = 100.0,
        max_fraction: float = 0.25,
        base_url: str | None = None,
    ):
        self.bankroll = bankroll
        self.max_fraction = max_fraction
        self._base_url = base_url

    def run(
        self,
        event: FiveMinEvent,
        book_up: dict,
        book_down: dict,
        timestamp: str,
    ) -> List[PaperOrder]:
        mid_up, mid_down = _both_mids(event, book_up, book_down, self._base_url)
        best_side: str | None = None
        best_price: float = 0.0
        best_kelly: float = 0.0
        best_token: str = ""

        for side_name, token_id, mid in [
            ("Up", event.up_token_id, mid_up),
            ("Down", event.down_token_id, mid_down),
        ]:
            if mid is None or mid <= 0 or mid >= 1:
                continue
            # b = payout-to-1 if correct = (1 - price) / price
            b = (1 - mid) / mid
            if b <= 0:
                continue
            # True probability assumed 0.5 (fair coin for 5-min up/down)
            p = 0.5
            q = 1 - p
            kelly = (b * p - q) / b
            if kelly > best_kelly:
                best_kelly = kelly
                best_side = side_name
                best_price = mid
                best_token = token_id

        if best_side is None or best_kelly <= 0:
            return []

        fraction = min(best_kelly, self.max_fraction)
        size = max(1.0, math.floor((self.bankroll * fraction) / best_price))
        return [PaperOrder(
            event_slug=event.slug, token_id=best_token, side=best_side,
            price=best_price, size=size, timestamp=timestamp, asset=event.asset,
        )]


# ── Registry ─────────────────────────────────────────────────

STRATEGIES: dict[str, type] = {
    "mid": MidStrategy,
    "best_ask": BestAskStrategy,
    "undervalued": UndervaluedStrategy,
    "kelly": KellyStrategy,
}


def get_strategy(name: str, **kwargs) -> Strategy:
    """Factory: instantiate a strategy by name.

    Only passes kwargs that the strategy's __init__ actually accepts.
    """
    import inspect
    cls = STRATEGIES.get(name)
    if cls is None:
        raise ValueError(f"Unknown strategy: {name!r}. Choose from {list(STRATEGIES)}")
    sig = inspect.signature(cls.__init__)
    valid = {p for p in sig.parameters if p != "self"}
    filtered = {k: v for k, v in kwargs.items() if k in valid}
    return cls(**filtered)
