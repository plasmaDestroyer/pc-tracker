"""Optional interactive dashboard (Streamlit + Plotly). NOT on the core path.

    pip install pc-tracker[dash]
    streamlit run dashboard/app.py

Reads the same prices.db the stdlib pipeline writes. If you only want the zero-dependency
view, use `python3 -m pctracker report` instead — this file is purely additive."""
import json
import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DB = Path(__file__).resolve().parent.parent / "prices.db"


@st.cache_data(ttl=300)
def _load():
    con = sqlite3.connect(DB)
    pp = pd.read_sql_query(
        "SELECT p.name, p.category, substr(pp.ts,1,10) AS day, min(pp.price) AS price "
        "FROM price_points pp JOIN products p ON p.id=pp.product_id "
        "WHERE pp.in_stock=1 AND pp.price>0 GROUP BY p.name, day ORDER BY day", con)
    builds = pd.read_sql_query(
        "SELECT build, ts, total, target, status FROM build_snapshot ORDER BY ts", con)
    con.close()
    return pp, builds


def main():
    st.set_page_config(page_title="pc-tracker", layout="wide")
    st.title("pc-tracker")
    if not DB.exists():
        st.warning("No prices.db yet — run `python3 -m pctracker collect && catalog`.")
        return
    pp, builds = _load()

    st.header("Build cost over time")
    if not builds.empty:
        fig = go.Figure()
        for name, g in builds.groupby("build"):
            fig.add_scatter(x=g["ts"], y=g["total"], mode="lines+markers", name=name)
            tgt = g["target"].dropna()
            if not tgt.empty:
                fig.add_hline(y=tgt.iloc[-1], line_dash="dot",
                              annotation_text=f"{name} target")
        st.plotly_chart(fig, use_container_width=True)

    st.header("Product price history")
    if not pp.empty:
        pick = st.selectbox("product", sorted(pp["name"].unique()))
        g = pp[pp["name"] == pick]
        fig = go.Figure(go.Scatter(x=g["day"], y=g["price"], mode="lines+markers"))
        fig.add_hline(y=g["price"].min(), line_dash="dot", annotation_text="all-time low")
        st.plotly_chart(fig, use_container_width=True)


if __name__ == "__main__":
    main()
