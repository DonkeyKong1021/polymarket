"""Paper ledger: simulated orders and resolution with P&L. Persists to JSON."""
import csv
import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from .models import PaperOrder

logger = logging.getLogger(__name__)


@dataclass
class ResolvedEvent:
    """Result of resolving one event: outcome and P&L."""
    event_slug: str
    outcome: Literal["Up", "Down"]
    price_start: float
    price_end: float
    orders: list[PaperOrder]
    pnl: float
    resolved_at: str
    asset: str = "BTC"


class PaperLedger:
    """In-memory + persistent store of paper orders and resolutions."""

    def __init__(self, persist_path: str | None = None):
        self._orders: list[PaperOrder] = []
        self._resolved: list[ResolvedEvent] = []
        self._resolved_slugs: set[str] = set()
        self._persist_path = Path(persist_path) if persist_path else None
        if self._persist_path and self._persist_path.exists():
            self._load()

    # ── Persistence ──────────────────────────────────────────────

    def _load(self) -> None:
        """Load ledger state from JSON file."""
        try:
            data = json.loads(self._persist_path.read_text())
            for o in data.get("orders", []):
                self._orders.append(PaperOrder(**o))
            for r in data.get("resolved", []):
                orders = [PaperOrder(**o) for o in r.pop("orders", [])]
                rec = ResolvedEvent(**r, orders=orders)
                self._resolved.append(rec)
                self._resolved_slugs.add(rec.event_slug)
            logger.info(
                "Loaded ledger: %d orders, %d resolved from %s",
                len(self._orders), len(self._resolved), self._persist_path,
            )
        except Exception as e:
            logger.warning("Failed to load ledger from %s: %s", self._persist_path, e)

    def save(self) -> None:
        """Persist ledger state to JSON file."""
        if not self._persist_path:
            return
        data = {
            "orders": [asdict(o) for o in self._orders],
            "resolved": [
                {**asdict(r), "orders": [asdict(o) for o in r.orders]}
                for r in self._resolved
            ],
        }
        self._persist_path.parent.mkdir(parents=True, exist_ok=True)
        self._persist_path.write_text(json.dumps(data, indent=2))
        logger.debug("Saved ledger to %s", self._persist_path)

    # ── Orders ───────────────────────────────────────────────────

    def add_orders(self, orders: list[PaperOrder]) -> None:
        """Append simulated orders (not sent to PolyMarket)."""
        self._orders.extend(orders)
        self.save()

    def orders_for_slug(self, event_slug: str) -> list[PaperOrder]:
        """Return all paper orders for an event."""
        return [o for o in self._orders if o.event_slug == event_slug]

    def event_slugs_with_orders(self) -> set[str]:
        """Set of event slugs that have at least one order."""
        return {o.event_slug for o in self._orders}

    # ── Resolution ───────────────────────────────────────────────

    def is_resolved(self, event_slug: str) -> bool:
        """True if this event has already been resolved."""
        return event_slug in self._resolved_slugs

    def mark_resolved(
        self,
        event_slug: str,
        outcome: Literal["Up", "Down"],
        price_start: float,
        price_end: float,
        resolved_at: str,
        asset: str = "BTC",
    ) -> ResolvedEvent:
        """Compute P&L for event's orders and store resolution. Idempotent per slug."""
        if event_slug in self._resolved_slugs:
            existing = next((r for r in self._resolved if r.event_slug == event_slug), None)
            if existing:
                return existing
        orders = self.orders_for_slug(event_slug)
        # 1 share pays $1 if correct, $0 if wrong; cost = price * size
        pnl = 0.0
        for o in orders:
            cost = o.price * o.size
            payout = o.size * (1.0 if o.side == outcome else 0.0)
            pnl += payout - cost
        rec = ResolvedEvent(
            event_slug=event_slug,
            outcome=outcome,
            price_start=price_start,
            price_end=price_end,
            orders=orders,
            pnl=pnl,
            resolved_at=resolved_at,
            asset=asset,
        )
        self._resolved.append(rec)
        self._resolved_slugs.add(event_slug)
        self.save()
        return rec

    # ── Queries ──────────────────────────────────────────────────

    def resolved_events(self) -> list[ResolvedEvent]:
        """All resolved events."""
        return list(self._resolved)

    def total_pnl(self) -> float:
        """Sum of P&L across all resolved events."""
        return sum(r.pnl for r in self._resolved)

    # ── Reporting ────────────────────────────────────────────────

    def stats(self) -> dict:
        """Compute summary statistics across all resolved events."""
        resolved = self._resolved
        if not resolved:
            return {
                "total_events": 0, "wins": 0, "losses": 0,
                "win_rate": 0.0, "total_pnl": 0.0, "avg_pnl": 0.0,
                "best_pnl": 0.0, "worst_pnl": 0.0,
                "by_asset": {},
            }
        wins = [r for r in resolved if r.pnl > 0]
        losses = [r for r in resolved if r.pnl <= 0]
        pnls = [r.pnl for r in resolved]
        # Per-asset breakdown
        by_asset: dict[str, dict] = {}
        for r in resolved:
            a = r.asset
            if a not in by_asset:
                by_asset[a] = {"events": 0, "wins": 0, "pnl": 0.0}
            by_asset[a]["events"] += 1
            by_asset[a]["pnl"] += r.pnl
            if r.pnl > 0:
                by_asset[a]["wins"] += 1
        for v in by_asset.values():
            v["win_rate"] = v["wins"] / v["events"] if v["events"] else 0.0
        return {
            "total_events": len(resolved),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": len(wins) / len(resolved),
            "total_pnl": sum(pnls),
            "avg_pnl": sum(pnls) / len(pnls),
            "best_pnl": max(pnls),
            "worst_pnl": min(pnls),
            "by_asset": by_asset,
        }

    def daily_pnl(self) -> dict[str, float]:
        """P&L grouped by day (YYYY-MM-DD)."""
        out: dict[str, float] = {}
        for r in self._resolved:
            try:
                day = r.resolved_at[:10]
            except Exception:
                day = "unknown"
            out[day] = out.get(day, 0.0) + r.pnl
        return dict(sorted(out.items()))

    def export_csv(self, path: str) -> None:
        """Export all resolved events to CSV."""
        dest = Path(path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "event_slug", "asset", "outcome", "price_start", "price_end",
                "order_side", "order_price", "order_size", "pnl", "resolved_at",
            ])
            for r in self._resolved:
                for o in r.orders:
                    writer.writerow([
                        r.event_slug, r.asset, r.outcome,
                        f"{r.price_start:.2f}", f"{r.price_end:.2f}",
                        o.side, f"{o.price:.4f}", f"{o.size:.2f}",
                        f"{r.pnl:.4f}", r.resolved_at,
                    ])
        logger.info("Exported %d resolved events to %s", len(self._resolved), dest)
