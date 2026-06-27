"""Bot runner API - scanner, arbitrage, whale copy (dry-run)."""
import json
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

router = APIRouter()


class ScanRequest(BaseModel):
    tag_id: int | None = 102892
    limit: int = 10
    min_oi: float = 0.0


class ArbitrageRequest(BaseModel):
    threshold: float = 0.01
    limit: int = 20


class WhaleRequest(BaseModel):
    top: int = 3
    min_position: float = 10.0


@router.post("/scanner")
def run_scanner(req: ScanRequest):
    """Run market scanner."""
    try:
        from bots.polyclient.gamma import fetch_events
        from bots.polyclient import clob as clob_client
        from bots.polyclient import data_api as data_client

        events = fetch_events(tag_id=req.tag_id or None, limit=req.limit)
        results = []
        for ev in events:
            for m in ev.get("markets") or []:
                if not m.get("enableOrderBook"):
                    continue
                raw = m.get("clobTokenIds", "[]")
                tokens = json.loads(raw) if isinstance(raw, str) else raw
                if len(tokens) != 2:
                    continue
                cid = m.get("conditionId")
                if not cid:
                    continue
                mid_yes = clob_client.fetch_midpoint(tokens[0])
                mid_no = clob_client.fetch_midpoint(tokens[1])
                if mid_yes is None:
                    book = clob_client.fetch_book(tokens[0])
                    bb, ba = clob_client.best_bid(book), clob_client.best_ask(book)
                    mid_yes = ((bb or 0) + (ba or 0)) / 2 if (bb or ba) else 0
                if mid_no is None:
                    book = clob_client.fetch_book(tokens[1])
                    bb, ba = clob_client.best_bid(book), clob_client.best_ask(book)
                    mid_no = ((bb or 0) + (ba or 0)) / 2 if (bb or ba) else 0
                total = (mid_yes or 0) + (mid_no or 0)
                arb_dev = abs(1.0 - total)
                oi = data_client.fetch_open_interest(cid) or 0
                if oi >= req.min_oi:
                    results.append({
                        "label": (m.get("question") or ev.get("title", "?"))[:50],
                        "mid_yes": mid_yes or 0,
                        "mid_no": mid_no or 0,
                        "total": total,
                        "arb_deviation": arb_dev,
                        "oi": oi,
                    })

        results.sort(key=lambda r: r["arb_deviation"], reverse=True)
        return {"results": results[:20], "count": len(results)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/arbitrage")
def run_arbitrage(req: ArbitrageRequest):
    """Run arbitrage scanner."""
    try:
        from bots.arbitrage.run import scan_for_arb
        candidates = scan_for_arb(min_edge=req.threshold, limit=req.limit)
        return {"candidates": candidates, "count": len(candidates)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/whale-copy")
def run_whale_copy(req: WhaleRequest):
    """Fetch whale positions (dry-run)."""
    try:
        from bots.whale_copy.run import fetch_whale_positions
        positions = fetch_whale_positions(top_n=req.top, min_position_size=req.min_position)
        return {"positions": positions, "count": len(positions)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
