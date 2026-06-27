"""Bot Tester – run market scanner, arbitrage, whale copy (dry-run)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="Bot Tester | Polymarket Bots", page_icon="🤖", layout="wide")
st.title("Bot Tester")
st.markdown("Run bots in dry-run / scan mode. No live orders are placed.")

bot = st.selectbox(
    "Bot",
    ["Market Scanner", "Arbitrage Scanner", "Whale Copy (dry-run)"],
    help="Select a bot to run",
)

if bot == "Market Scanner":
    with st.form("scanner_form"):
        tag = st.number_input("Gamma tag_id (102892 = 5M crypto)", value=102892, step=1)
        limit = st.slider("Max events to scan", 5, 50, 10)
        min_oi = st.number_input("Min open interest ($)", value=0.0, step=100.0)
        run = st.form_submit_button("Run Scanner")

    if run:
        with st.spinner("Scanning markets..."):
            from bots.polyclient.gamma import fetch_events
            from bots.polyclient import clob as clob_client
            from bots.polyclient import data_api as data_client
            import json

            events = fetch_events(tag_id=tag if tag else None, limit=limit)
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
                    if oi >= min_oi:
                        results.append({
                            "label": (m.get("question") or ev.get("title", "?"))[:50],
                            "mid_yes": mid_yes or 0,
                            "mid_no": mid_no or 0,
                            "total": total,
                            "arb_dev": arb_dev,
                            "oi": oi,
                        })

            results.sort(key=lambda r: r["arb_dev"], reverse=True)
            if results:
                import pandas as pd
                df = pd.DataFrame(results[:15])
                st.dataframe(df, use_container_width=True, hide_index=True)
                st.success(f"Found {len(results)} markets")
            else:
                st.info("No markets found.")

elif bot == "Arbitrage Scanner":
    with st.form("arb_form"):
        threshold = st.number_input("Min edge (e.g. 0.01 = 1%)", value=0.01, format="%.3f", step=0.005)
        limit = st.slider("Max events", 5, 50, 20)
        run = st.form_submit_button("Run Arbitrage Scan")

    if run:
        with st.spinner("Scanning for arb opportunities..."):
            from bots.arbitrage.run import scan_for_arb
            candidates = scan_for_arb(min_edge=threshold, limit=limit)
            if not candidates:
                st.info("No arbitrage opportunities found.")
            else:
                import pandas as pd
                df = pd.DataFrame(candidates)
                st.dataframe(
                    df[["label", "mid_yes", "mid_no", "total", "edge"]],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "label": "Market",
                        "mid_yes": st.column_config.NumberColumn("YES", format="%.3f"),
                        "mid_no": st.column_config.NumberColumn("NO", format="%.3f"),
                        "total": st.column_config.NumberColumn("Sum", format="%.3f"),
                        "edge": st.column_config.NumberColumn("Edge", format="%.2%%"),
                    },
                )
                st.success(f"Found {len(candidates)} opportunities")

elif bot == "Whale Copy (dry-run)":
    with st.form("whale_form"):
        top = st.slider("Top N whales", 1, 10, 3)
        scale = st.slider("Scale (0.1 = 10%)", 0.01, 0.5, 0.1, step=0.01)
        run = st.form_submit_button("Fetch Whale Positions")

    if run:
        with st.spinner("Fetching leaderboard and positions..."):
            from bots.whale_copy.run import fetch_whale_positions
            positions = fetch_whale_positions(top_n=top)
            if not positions:
                st.info("No positions found from top whales.")
            else:
                import pandas as pd
                df = pd.DataFrame(positions)
                st.dataframe(
                    df[["title", "outcome", "size", "trader"]],
                    use_container_width=True,
                    hide_index=True,
                    column_config={
                        "title": "Market",
                        "outcome": "Outcome",
                        "size": st.column_config.NumberColumn("Size", format="%.1f"),
                        "trader": "Whale",
                    },
                )
                scaled = [min(p["size"] * scale, 50) for p in positions]
                st.info(f"Would copy {len(positions)} positions (scale {scale*100:.0f}%, max 50/order)")
