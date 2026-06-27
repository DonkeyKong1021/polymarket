"""Dashboard – overview of backtest data."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

st.set_page_config(page_title="Dashboard | Polymarket Bots", page_icon="📊", layout="wide")
st.title("Dashboard")
st.markdown("Overview of your backtest data and quick stats.")

from ui.utils.data_collector import get_data_stats

stats = get_data_stats()

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total Events", stats["total_events"], "stored")
with col2:
    st.metric("Resolved", stats["resolved"], "with outcomes")
with col3:
    st.metric("By Asset", str(stats["by_asset"]), "BTC/ETH/XRP")

if stats["total_events"] == 0:
    st.info("No backtest data yet. Go to **Collect Data** to fetch closed events and resolutions.")

else:
    st.subheader("By Asset")
    import pandas as pd
    df = pd.DataFrame([
        {"Asset": k, "Events": v} for k, v in stats["by_asset"].items()
    ])
    st.dataframe(df, use_container_width=True, hide_index=True)
