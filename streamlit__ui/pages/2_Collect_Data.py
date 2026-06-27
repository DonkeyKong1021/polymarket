"""Collect Data – fetch closed events and resolve with Binance prices."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="Collect Data | Polymarket Bots", page_icon="📥", layout="wide")
st.title("Collect Backtest Data")
st.markdown("Fetch closed 5-min crypto events from Gamma and resolve outcomes using Binance historical prices.")

with st.form("collect_form"):
    assets = st.multiselect(
        "Assets",
        ["BTC", "ETH", "XRP"],
        default=["BTC"],
        help="Which assets to collect events for",
    )
    limit = st.slider("Max events to fetch", 10, 200, 50)
    submitted = st.form_submit_button("Collect Data")

if submitted:
    if not assets:
        st.error("Select at least one asset.")
    else:
        progress = st.progress(0)
        status = st.empty()

        def cb(current, total, msg):
            if total > 0:
                progress.progress(current / total)
            status.text(msg)

        with st.spinner("Collecting..."):
            from ui.utils.data_collector import collect_and_resolve
            try:
                result = collect_and_resolve(assets=assets, limit=limit, progress_cb=cb)
                progress.empty()
                status.empty()
                st.success(f"Collected {result['resolutions']} resolved events (total stored: {result['events']})")
            except Exception as e:
                progress.empty()
                status.empty()
                st.error(f"Error: {e}")
                st.exception(e)

st.divider()
st.markdown("Data is saved to `ui/data/backtest_events.json` and `backtest_resolutions.json`.")
