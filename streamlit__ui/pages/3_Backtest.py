"""Backtest – run strategies on stored data."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
import pandas as pd

st.set_page_config(page_title="Backtest | Polymarket Bots", page_icon="📈", layout="wide")
st.title("Backtest")
st.markdown("Run 5-min crypto strategies on stored resolution data.")

from ui.utils.data_collector import get_data_stats

stats = get_data_stats()
if stats["resolved"] == 0:
    st.warning("No resolved data. Go to **Collect Data** first.")
    st.stop()

with st.form("backtest_form"):
    strategy = st.selectbox(
        "Strategy",
        ["mid", "best_ask", "undervalued", "kelly"],
        help="mid = pick higher implied prob; undervalued = buy if mid < threshold; kelly = size by Kelly",
    )
    assets = st.multiselect("Assets", ["BTC", "ETH", "XRP"], default=["BTC"])
    size = st.number_input("Order size (shares)", min_value=0.1, value=1.0, step=0.1)
    run_btn = st.form_submit_button("Run Backtest")

if run_btn:
    if not assets:
        st.error("Select at least one asset.")
    else:
        with st.spinner("Running backtest..."):
            from ui.utils.backtest_runner import run_backtest
            try:
                result = run_backtest(strategy_name=strategy, assets=assets, size=size)
                st.success("Done")

                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Events", result["events"])
                with col2:
                    st.metric("Wins", result["wins"])
                with col3:
                    st.metric("Win Rate", f"{result['win_rate']:.1%}")
                with col4:
                    st.metric("Total P&L", f"${result['total_pnl']:+.2f}")

                if result["by_asset"]:
                    st.subheader("By Asset")
                    df = pd.DataFrame([
                        {"Asset": k, "Events": v["events"], "Wins": v["wins"],
                         "Win Rate": f"{v['win_rate']:.1%}", "P&L": f"${v['pnl']:+.2f}"}
                        for k, v in result["by_asset"].items()
                    ])
                    st.dataframe(df, use_container_width=True, hide_index=True)

                with st.expander("Trade log (last 20)"):
                    trades_df = pd.DataFrame(result["trades"][-20:])
                    if not trades_df.empty:
                        st.dataframe(trades_df, use_container_width=True, hide_index=True)

            except Exception as e:
                st.error(f"Error: {e}")
                st.exception(e)
