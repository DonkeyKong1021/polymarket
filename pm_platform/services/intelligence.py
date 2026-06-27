"""
Market Intelligence Layer — aggregation, weighting, and scoring.

Implements:
- Whale Accumulation Score (0–100)
- Whale Divergence Score (0–100)
- Sentiment Shift (−100 to +100)
- Optional Phase 2: Whale Clustering

Spec: Market Intelligence Layer — Complete Unified Product + Technical Specification.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


# ── Constants (tunable) ─────────────────────────────────────────────────────

# Impact notional tiers (USD): >= 25k HIGH, 10k–25k MED, < 10k LOW
IMPACT_HIGH_THRESHOLD = 25_000
IMPACT_MED_THRESHOLD = 10_000

# Accumulation
TARGET_WHALES = 12
TARGET_HIGH_IMPACT = 5

# Divergence
TARGET_VOLUME = 250_000  # weighted (buy + sell) target
TARGET_SIDE_WHALES = 5

# Sentiment shift: recent = last 6h, prior = previous 18h (for 24h window)
SENTIMENT_RECENT_HOURS = 6


# ── Impact & whale weights ─────────────────────────────────────────────────

def impact_weight(impact: str) -> float:
    """Impact weight: HIGH 1.0, MED 0.6, LOW 0.3."""
    u = (impact or "").upper()
    if u == "HIGH":
        return 1.0
    if u in ("MED", "MEDIUM"):
        return 0.6
    return 0.3


def impact_from_notional(notional_usd: float) -> str:
    """Derive impact tier from notional (spec: >=25k HIGH, 10k–25k MED, <10k LOW)."""
    if notional_usd >= IMPACT_HIGH_THRESHOLD:
        return "HIGH"
    if notional_usd >= IMPACT_MED_THRESHOLD:
        return "MED"
    return "LOW"


def whale_quality_weight(rank: int | None) -> float:
    """Whale quality: rank 1–10 → 1.0, 11–50 → 0.7, 51–200 → 0.4, else 0.2."""
    if rank is None:
        return 0.5  # unknown
    if rank <= 10:
        return 1.0
    if rank <= 50:
        return 0.7
    if rank <= 200:
        return 0.4
    return 0.2


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


# ── Normalized trade (from API row) ────────────────────────────────────────


def normalize_trade(
    raw: dict[str, Any],
    market_id: str,
    wallet_rank: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    """Produce a single normalized trade: market_id, wallet, side, notional_usd, timestamp, impact."""
    side = (raw.get("side") or "").upper()
    if side not in ("BUY", "SELL"):
        return None
    price = float(raw.get("price") or 0)
    size = float(raw.get("size") or 0)
    notional_usd = price * size
    if notional_usd <= 0:
        return None
    ts = raw.get("timestamp")
    if ts is None:
        return None
    # Support Unix seconds, milliseconds, and ISO strings
    if isinstance(ts, (int, float)):
        timestamp = float(ts)
        if timestamp > 1e12:
            timestamp /= 1000
    elif isinstance(ts, str) and ts.isdigit():
        timestamp = float(ts)
        if timestamp > 1e12:
            timestamp /= 1000
    else:
        try:
            timestamp = time.mktime(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
        except Exception:
            return None
    wallet = (
        raw.get("proxyWallet")
        or raw.get("user")
        or raw.get("wallet")
        or raw.get("maker")
        or (raw.get("pseudonym") or raw.get("name") or "anon")
    )
    if not isinstance(wallet, str):
        wallet = str(wallet) if wallet is not None else "anon"
    impact = raw.get("impact") or impact_from_notional(notional_usd)
    rank = wallet_rank.get(wallet) if wallet_rank else None
    return {
        "market_id": market_id,
        "wallet": wallet,
        "side": side,
        "notional_usd": notional_usd,
        "timestamp": timestamp,
        "impact": impact,
        "whale_rank": rank,
    }


# ── Aggregation ─────────────────────────────────────────────────────────────


@dataclass
class Aggregated:
    """Result of aggregating trades in a window."""

    buy_weighted: float = 0.0
    sell_weighted: float = 0.0
    net_flow: float = 0.0
    total_flow: float = 0.0
    whale_net: dict[str, float] = field(default_factory=dict)
    buy_whales: set[str] = field(default_factory=set)
    sell_whales: set[str] = field(default_factory=set)
    unique_whales_active: int = 0
    buy_whale_count: int = 0
    sell_whale_count: int = 0
    high_impact_trades: int = 0
    medium_impact_trades: int = 0
    low_impact_trades: int = 0
    buy_notional_raw: float = 0.0
    sell_notional_raw: float = 0.0


def aggregate(
    trades: list[dict[str, Any]],
    market_id: str,
    wallet_rank: dict[str, int] | None = None,
) -> Aggregated:
    """Aggregate normalized trades: weighted buy/sell, whale nets, counts."""
    agg = Aggregated()
    whale_net: dict[str, float] = {}
    buy_whales: set[str] = set()
    sell_whales: set[str] = set()

    for raw in trades:
        t = normalize_trade(raw, market_id, wallet_rank)
        if t is None:
            continue
        imp = t["impact"]
        rank = t.get("whale_rank")
        w = impact_weight(imp) * whale_quality_weight(rank)
        value = t["notional_usd"] * w
        wallet = t["wallet"]

        if t["side"] == "BUY":
            agg.buy_weighted += value
            agg.buy_notional_raw += t["notional_usd"]
            whale_net[wallet] = whale_net.get(wallet, 0) + value
            buy_whales.add(wallet)
        else:
            agg.sell_weighted += value
            agg.sell_notional_raw += t["notional_usd"]
            whale_net[wallet] = whale_net.get(wallet, 0) - value
            sell_whales.add(wallet)

        if imp == "HIGH":
            agg.high_impact_trades += 1
        elif imp in ("MED", "MEDIUM"):
            agg.medium_impact_trades += 1
        else:
            agg.low_impact_trades += 1

    agg.whale_net = whale_net
    agg.buy_whales = buy_whales
    agg.sell_whales = sell_whales
    agg.unique_whales_active = len(buy_whales | sell_whales)
    agg.buy_whale_count = len(buy_whales)
    agg.sell_whale_count = len(sell_whales)
    agg.net_flow = agg.buy_weighted - agg.sell_weighted
    agg.total_flow = agg.buy_weighted + agg.sell_weighted
    return agg


# ── Whale Accumulation Score (0–100) ────────────────────────────────────────


def compute_accumulation(agg: Aggregated) -> float:
    """
    Accumulation = 0.50 * bullish_flow + 0.20 * participation + 0.15 * concentration + 0.15 * impact_score.
    """
    total = agg.total_flow
    if total <= 0:
        return 0.0

    net_ratio = agg.net_flow / total
    bullish_flow = clamp((net_ratio + 1) / 2, 0.0, 1.0)

    participation = clamp(agg.unique_whales_active / TARGET_WHALES, 0.0, 1.0)

    # Concentration: top 3 abs(net) / sum(all abs(net)); score = 1 - |share - 0.55| / 0.55
    abs_nets = sorted((abs(v) for v in agg.whale_net.values()), reverse=True)
    sum_abs = sum(abs_nets)
    top3 = sum(abs_nets[:3]) if abs_nets else 0
    top_whale_share = top3 / sum_abs if sum_abs > 0 else 0
    concentration_score = clamp(1.0 - abs(top_whale_share - 0.55) / 0.55, 0.0, 1.0)

    impact_score = clamp(agg.high_impact_trades / TARGET_HIGH_IMPACT, 0.0, 1.0)

    acc = 100.0 * (
        0.50 * bullish_flow
        + 0.20 * participation
        + 0.15 * concentration_score
        + 0.15 * impact_score
    )
    return clamp(acc, 0.0, 100.0)


def get_top_whale_share(agg: Aggregated) -> float:
    """Top 3 whales' share of absolute net flow."""
    abs_nets = sorted((abs(v) for v in agg.whale_net.values()), reverse=True)
    sum_abs = sum(abs_nets)
    top3 = sum(abs_nets[:3]) if abs_nets else 0
    return top3 / sum_abs if sum_abs > 0 else 0.0


# ── Whale Divergence Score (0–100) ─────────────────────────────────────────


def compute_divergence(agg: Aggregated) -> float:
    """
    Divergence = 0.45 * balance + 0.35 * volume_score + 0.20 * two_sided.
    """
    total = agg.total_flow
    if total <= 0:
        return 0.0

    balance = 1.0 - abs(agg.buy_weighted - agg.sell_weighted) / total
    balance = clamp(balance, 0.0, 1.0)

    volume_score = clamp(total / TARGET_VOLUME, 0.0, 1.0)

    two_sided = clamp(
        min(agg.buy_whale_count, agg.sell_whale_count) / TARGET_SIDE_WHALES,
        0.0,
        1.0,
    )

    div = 100.0 * (0.45 * balance + 0.35 * volume_score + 0.20 * two_sided)
    return clamp(div, 0.0, 100.0)


# ── Sentiment Shift (−100 to +100) ──────────────────────────────────────────


def compute_sentiment_shift(
    trades: list[dict[str, Any]],
    market_id: str,
    window_hours: float,
    wallet_rank: dict[str, int] | None = None,
) -> float:
    """
    Recent = last 6h, Prior = previous (window - 6)h. shift = (net_ratio_recent - net_ratio_prior) * 100.
    """
    if window_hours < 7:
        return 0.0
    now = time.time()
    window_sec = window_hours * 3600
    recent_sec = SENTIMENT_RECENT_HOURS * 3600
    prior_end = now - recent_sec
    prior_start = now - window_sec

    recent_trades = []
    prior_trades = []
    for raw in trades:
        t = normalize_trade(raw, market_id, wallet_rank)
        if t is None:
            continue
        ts = t["timestamp"]
        if ts >= now - recent_sec:
            recent_trades.append(t)
        elif prior_start <= ts < prior_end:
            prior_trades.append(t)
    agg_recent = aggregate(recent_trades, market_id, wallet_rank)
    agg_prior = aggregate(prior_trades, market_id, wallet_rank)

    total_recent = agg_recent.total_flow
    total_prior = agg_prior.total_flow
    net_ratio_recent = (agg_recent.net_flow / total_recent) if total_recent > 0 else 0.0
    net_ratio_prior = (agg_prior.net_flow / total_prior) if total_prior > 0 else 0.0

    shift = (net_ratio_recent - net_ratio_prior) * 100.0
    return clamp(shift, -100.0, 100.0)


# ── Full pipeline ───────────────────────────────────────────────────────────


def compute_market_intelligence(
    trades: list[dict[str, Any]],
    market_id: str,
    window_hours: float = 24.0,
    wallet_rank: dict[str, int] | None = None,
) -> dict[str, Any]:
    """
    Filter trades by window, aggregate, compute all scores. Returns API-shaped dict.
    """
    now = time.time()
    window_sec = window_hours * 3600
    cutoff = now - window_sec
    in_window = [r for r in trades if _ts(r) is not None and _ts(r) >= cutoff]
    agg = aggregate(in_window, market_id, wallet_rank)

    acc_score = compute_accumulation(agg)
    div_score = compute_divergence(agg)
    shift = compute_sentiment_shift(trades, market_id, window_hours, wallet_rank)
    top_share = get_top_whale_share(agg)

    notes = []
    if agg.total_flow == 0:
        notes.append("No trade volume in window.")
    if agg.unique_whales_active == 0:
        notes.append("No unique whales in window.")

    return {
        "market_id": market_id,
        "window_hours": window_hours,
        "whale_accumulation_score": round(acc_score, 1),
        "whale_divergence_score": round(div_score, 1),
        "sentiment_shift_24h": round(shift, 1),
        "net_flow_24h": round(agg.net_flow, 2),
        "buy_volume_24h": round(agg.buy_weighted, 2),
        "sell_volume_24h": round(agg.sell_weighted, 2),
        "unique_whales_active": agg.unique_whales_active,
        "buy_whale_count": agg.buy_whale_count,
        "sell_whale_count": agg.sell_whale_count,
        "high_impact_trades": agg.high_impact_trades,
        "medium_impact_trades": agg.medium_impact_trades,
        "low_impact_trades": agg.low_impact_trades,
        "top_whale_share": round(top_share, 4),
        "cluster_signal": False,
        "cluster_strength": 0,
        "notes": notes,
    }


def _ts(raw: dict[str, Any]) -> float | None:
    """Parse timestamp from raw trade (Unix seconds)."""
    ts = raw.get("timestamp")
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        t = float(ts)
        return t / 1000 if t > 1e12 else t
    if isinstance(ts, str) and ts.isdigit():
        t = float(ts)
        return t / 1000 if t > 1e12 else t
    try:
        return time.mktime(time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        return None
