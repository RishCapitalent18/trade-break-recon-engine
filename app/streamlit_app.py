"""Trade-Break Reconciliation - Operations exception dashboard.

Run:  streamlit run app/streamlit_app.py
"""
import os
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

# make the package importable when run from repo root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trade_recon import generate_data
from trade_recon.pipeline import run

st.set_page_config(page_title="Trade-Break Recon", layout="wide")

SEV_COLORS = {"CRITICAL": "#c0392b", "HIGH": "#e67e22", "MEDIUM": "#f1c40f", "LOW": "#7f8c8d"}


@st.cache_data
def load_pipeline():
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(base)
    if not (os.path.exists("data/internal_ledger.csv") and os.path.exists("data/custodian_confirms.csv")):
        os.makedirs("data", exist_ok=True)
        internal, cust = generate_data.generate()
        internal.to_csv("data/internal_ledger.csv", index=False)
        cust.to_csv("data/custodian_confirms.csv", index=False)
    return run()


res = load_pipeline()
breaks, rejects, summary = res["breaks"], res["rejects"], res["summary"]
recon = summary["reconciliation"]

st.title("Trade-Break Reconciliation & Exception Engine")
st.caption(
    "End-of-day reconciliation of the internal trade ledger vs. custodian confirmations. "
    f"Report date **{summary['report_date']}** | run in **{summary['runtime_seconds']}s**"
)

# ---- KPI row ----
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Match rate", f"{recon['match_rate']}%", help="Clean, fully-matched trades / internal trades")
c2.metric("Open breaks", f"{recon['total_breaks']}")
c3.metric("Critical", f"{summary['critical_breaks']}")
c4.metric("Notional at risk", f"${summary['notional_at_risk']/1e6:,.1f}M")
c5.metric("DQ rejects at load", f"{summary['data_quality']['total_rejected']}")

st.divider()

# ---- Charts ----
left, right = st.columns(2)
with left:
    st.subheader("Breaks by type")
    bt = breaks["break_type"].value_counts().reset_index()
    bt.columns = ["break_type", "count"]
    fig = px.bar(bt, x="count", y="break_type", orientation="h", text="count")
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, height=340, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)
with right:
    st.subheader("Breaks by severity")
    bs = breaks["severity"].value_counts().reindex(["CRITICAL", "HIGH", "MEDIUM", "LOW"]).fillna(0).reset_index()
    bs.columns = ["severity", "count"]
    fig2 = px.bar(bs, x="severity", y="count", color="severity", text="count",
                  color_discrete_map=SEV_COLORS)
    fig2.update_layout(height=340, showlegend=False, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig2, use_container_width=True)

st.divider()

# ---- Filters + exception blotter ----
st.subheader("Exception blotter")
f1, f2, f3 = st.columns(3)
sev_sel = f1.multiselect("Severity", ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                         default=["CRITICAL", "HIGH"])
type_sel = f2.multiselect("Break type", sorted(breaks["break_type"].unique()),
                          default=sorted(breaks["break_type"].unique()))
queue_sel = f3.multiselect("Resolution queue", sorted(breaks["resolution_queue"].unique()),
                           default=sorted(breaks["resolution_queue"].unique()))

view = breaks[
    breaks["severity"].isin(sev_sel)
    & breaks["break_type"].isin(type_sel)
    & breaks["resolution_queue"].isin(queue_sel)
].copy()

st.write(f"**{len(view)}** exceptions shown | "
         f"${view['notional'].abs().sum()/1e6:,.1f}M notional")

show_cols = ["trade_id", "severity", "severity_score", "break_type", "detail",
             "notional", "aging_days", "ticker", "counterparty", "book",
             "root_cause", "resolution_queue"]
st.dataframe(
    view[show_cols].style.format({"notional": "${:,.0f}", "severity_score": "{:.1f}"}),
    use_container_width=True, height=430,
)

st.download_button("Download exception report (CSV)",
                   view[show_cols].to_csv(index=False), "breaks_report.csv", "text/csv")

with st.expander(f"Data-quality rejects at load ({len(rejects)})"):
    st.caption("Malformed records rejected before reconciliation so the recon never stalls on bad inputs.")
    st.dataframe(rejects, use_container_width=True)

with st.expander("Run summary / audit log (JSON)"):
    st.json(summary)
