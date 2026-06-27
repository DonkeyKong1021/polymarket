#!/usr/bin/env python3
"""
Polymarket Bots – Test UI
==========================
Streamlit app to collect backtest data, run backtests, and test bots.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(
    page_title="Polymarket Bots",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("Polymarket Bots")
st.markdown("Collect backtest data, run strategies, and test bots.")

st.divider()

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Data", "Collect closed events & resolutions", "Build dataset")
with col2:
    st.metric("Backtest", "Run strategies on stored data", "5-min crypto")
with col3:
    st.metric("Bots", "Test scanners & monitors", "Read-only")

st.divider()
st.markdown("""
**Use the sidebar** to navigate:
- **Dashboard** – Overview of stored data and quick stats
- **Collect Data** – Fetch closed 5-min events and resolve with Binance prices
- **Backtest** – Run strategies (mid, undervalued, kelly) on stored data
- **Bot Tester** – Run market scanner, whale monitor, arbitrage scanner
""")
