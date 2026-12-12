"""Alpha DCF Workspace: a modern, dark, interactive DCF dashboard.

Run:  streamlit run app.py

Value a listed company by ticker (Yahoo Finance) or an unlisted company from a CSV,
then move the sliders to see value per share, the EV bridge, sensitivities and
bear/base/bull scenarios update live.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from dcf.data_sources import from_csv, from_yfinance  # noqa: E402
from dcf.engine import analyse, load_company  # noqa: E402

ACCENT, UP, DOWN, MUTED = "#3B82F6", "#22C55E", "#EF4444", "#64748B"
st.set_page_config(page_title="Alpha DCF Workspace", page_icon="📈", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.4rem; max-width: 1400px;}
.kpi {background: #121826; border: 1px solid #1F2937; border-radius: 14px; padding: 16px 18px;}
.kpi .label {color: #94A3B8; font-size: 0.78rem; letter-spacing: .06em; text-transform: uppercase;}
.kpi .value {color: #F8FAFC; font-size: 1.7rem; font-weight: 650; margin-top: 4px;}
.kpi .sub {font-size: 0.85rem; margin-top: 2px;}
.brand {font-size: 1.35rem; font-weight: 700; letter-spacing: .02em;}
.brand span {color: #3B82F6;}
.tag {display:inline-block; padding:2px 10px; border-radius:999px; background:#1E293B; color:#93C5FD; font-size:.75rem; margin-left:8px;}
</style>""", unsafe_allow_html=True)

EXAMPLES = {
    "Unlisted sample (hypothetical)": ROOT / "examples/unlisted_sample/assumptions.json",
    "Listed NSE (ticker)": ROOT / "examples/listed_nse/assumptions.json",
}


def kpi(col, label, value, sub="", colour=MUTED):
    col.markdown(f'<div class="kpi"><div class="label">{label}</div><div class="value">{value}</div>'
                 f'<div class="sub" style="color:{colour}">{sub}</div></div>', unsafe_allow_html=True)


def style(fig, h=360):
    fig.update_layout(template="plotly_dark", height=h, margin=dict(l=10, r=10, t=40, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Inter, sans-serif", size=12), legend=dict(orientation="h"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#1F2937")
    return fig


@st.cache_data(show_spinner="Fetching financials…")
def fetch_listed(ticker: str):
    return from_yfinance(ticker)


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown('<div class="brand">Alpha <span>DCF</span> Workspace</div>', unsafe_allow_html=True)
    preset = st.selectbox("Start from", list(EXAMPLES))
    cfg_path = EXAMPLES[preset]
    base_cfg = json.loads(cfg_path.read_text())
    ctype = st.radio("Company type", ["listed", "unlisted"], horizontal=True,
                     index=0 if base_cfg["company"]["type"] == "listed" else 1)
    ticker, upload = None, None
    if ctype == "listed":
        ticker = st.text_input("Ticker (NSE .NS, BSE .BO)",
                               base_cfg["company"].get("ticker") or "HINDUNILVR.NS").strip().upper()
    upload = st.file_uploader("Financials CSV (optional override)", type="csv")
    st.caption("CSV columns: fiscal_year, revenue, ebitda, depreciation, capex, change_in_nwc, tax_rate (INR crore)")

cfg = copy.deepcopy(base_cfg)
cfg["company"]["type"] = ctype

# ------------------------------------------------------------------ load data
try:
    if upload is not None:
        hist_raw = from_csv(upload)
        cfg["company"]["data_file"] = None
        hist = hist_raw
        co = dict(cfg["company"], name=cfg["company"].get("name") or "Uploaded company")
        co["base_year"] = hist.fiscal_year.iloc[-1]
        co.setdefault("currency", "INR crore")
    elif ctype == "listed":
        cfg["company"]["data_file"] = None
        hist, co = load_company(cfg, cfg_path, ticker=ticker, fetch=fetch_listed)
    else:
        hist, co = load_company(cfg, cfg_path)
except SystemExit as e:
    st.error(str(e))
    st.stop()
except Exception as e:  # network or data issues
    st.error(f"Could not load data: {e}. Upload a CSV instead, or check the ticker.")
    st.stop()

# ------------------------------------------------------------------ assumption controls
with st.sidebar:
    st.divider()
    st.subheader("Company")
    co["shares_outstanding_cr"] = st.number_input("Shares outstanding (crore)", 0.0001,
                                                  value=float(co.get("shares_outstanding_cr") or 1.0), format="%.4f")
    co["net_debt"] = st.number_input("Net debt (INR cr, negative = net cash)", value=float(co.get("net_debt") or 0.0))
    price = st.number_input("Market price (INR, 0 = none)", 0.0, value=float(co.get("current_share_price") or 0.0))
    co["current_share_price"] = price or None

    f, w, t = cfg["forecast"], cfg["wacc"], cfg["terminal"]
    st.subheader("Operating drivers")
    g_shift = st.slider("Revenue growth shift (pp)", -5.0, 5.0, 0.0, 0.5) / 100
    m_shift = st.slider("EBITDA margin shift (pp)", -5.0, 5.0, 0.0, 0.5) / 100
    f["revenue_growth"] = [x + g_shift for x in f["revenue_growth"]]
    f["ebitda_margin"] = [x + m_shift for x in f["ebitda_margin"]]
    f["capex_pct_revenue"] = st.slider("Capex % revenue", 0.0, 20.0, f["capex_pct_revenue"] * 100, 0.1) / 100
    f["da_pct_revenue"] = st.slider("D&A % revenue", 0.0, 15.0, f["da_pct_revenue"] * 100, 0.1) / 100
    f["nwc_pct_incremental_revenue"] = st.slider("NWC % of incremental revenue", -10.0, 40.0,
                                                 f["nwc_pct_incremental_revenue"] * 100, 0.5) / 100
    f["tax_rate"] = st.slider("Tax rate %", 0.0, 40.0, f["tax_rate"] * 100, 0.1) / 100

    st.subheader("Discount rate")
    w["risk_free_rate"] = st.slider("Risk-free rate %", 3.0, 10.0, w["risk_free_rate"] * 100, 0.05) / 100
    w["equity_risk_premium"] = st.slider("Equity risk premium %", 3.0, 12.0, w["equity_risk_premium"] * 100, 0.1) / 100
    beta_in = st.number_input("Beta (0 = auto: market or comparables)", 0.0, 3.0, float(w.get("beta") or 0.0), 0.05)
    w["beta"] = beta_in or None
    w["pre_tax_cost_of_debt"] = st.slider("Pre-tax cost of debt %", 4.0, 18.0, w["pre_tax_cost_of_debt"] * 100, 0.1) / 100
    w["target_debt_weight"] = st.slider("Debt weight %", 0.0, 80.0, w["target_debt_weight"] * 100, 1.0) / 100
    if ctype == "unlisted":
        w["size_premium"] = st.slider("Size premium %", 0.0, 8.0, w.get("size_premium", 0.0) * 100, 0.25) / 100
        w["specific_risk_premium"] = st.slider("Company-specific premium %", 0.0, 8.0,
                                               w.get("specific_risk_premium", 0.0) * 100, 0.25) / 100
        cfg.setdefault("private", {})["dlom"] = st.slider("DLOM %", 0.0, 40.0,
                                                          cfg.get("private", {}).get("dlom", 0.0) * 100, 1.0) / 100

    st.subheader("Terminal value")
    t["perpetual_growth"] = st.slider("Terminal growth %", 0.0, 9.0, t["perpetual_growth"] * 100, 0.25) / 100
    t["exit_ev_ebitda_multiple"] = st.slider("Exit EV/EBITDA (x)", 2.0, 60.0, float(t["exit_ev_ebitda_multiple"]), 0.5)
    cfg["settings"]["gordon_weight"] = st.slider("Weight on Gordon method %", 0, 100, 50, 5) / 100
    cfg["settings"]["mid_year_convention"] = st.toggle("Mid-year convention", cfg["settings"]["mid_year_convention"])

try:
    res = analyse(cfg, hist, co)
except ValueError as e:
    st.error(str(e))
    st.stop()

# ------------------------------------------------------------------ header + KPIs
g, m, c = res["gordon"], res["multiple"], res["coc"]
st.markdown(f'<div class="brand">{co["name"]}<span class="tag">{co["type"].upper()}</span>'
            f'<span class="tag">{co.get("ticker") or "private"}</span>'
            f'<span class="tag">Base {co["base_year"]}</span></div>', unsafe_allow_html=True)
st.caption("All amounts in INR crore except per-share values. Every input is an assumption you can change on the left.")

scen = st.segmented_control("Scenario", ["bear", "base", "bull"], default="base")
sc_row = res["scenarios"].loc[scen or "base"]
vps = sc_row["value_per_share"]
k1, k2, k3, k4, k5 = st.columns(5)
if res["price"]:
    up = vps / res["price"] - 1
    kpi(k1, "Value per share", f"₹{vps:,.0f}", f"{up:+.1%} vs ₹{res['price']:,.0f}", UP if up >= 0 else DOWN)
else:
    kpi(k1, "Value per share", f"₹{vps:,.0f}", f"after {res['dlom']:.0%} DLOM" if res["dlom"] else "")
kpi(k2, "Enterprise value", f"₹{sc_row['enterprise_value']:,.0f} cr", f"{scen or 'base'} case")
kpi(k3, "WACC", f"{sc_row['wacc']:.2%}", f"Ke {c['ke']:.1%} · Kd(1-t) {c['kd_after']:.1%}")
kpi(k4, "Terminal growth", f"{sc_row['terminal_growth']:.2%}", f"implied exit {g.implied_metric:.1f}x")
kpi(k5, "TV share of EV", f"{g.tv_share_of_ev:.0%}", "Gordon method", DOWN if g.tv_share_of_ev > 0.8 else MUTED)
st.write("")

tab1, tab2, tab3, tab4 = st.tabs(["Overview", "Sensitivity", "Cost of capital", "Data"])

with tab1:
    a, b = st.columns([1.25, 1])
    h, fc = res["hist"], res["fc"]
    fig = go.Figure()
    fig.add_bar(x=h.fiscal_year, y=h.fcff, name="Historical FCFF", marker_color=MUTED)
    fig.add_bar(x=fc.fiscal_year, y=fc.fcff, name="Forecast FCFF", marker_color=ACCENT)
    fig.add_scatter(x=list(h.fiscal_year) + list(fc.fiscal_year),
                    y=list(h.ebitda_margin) + list(fc.ebitda_margin), name="EBITDA margin",
                    yaxis="y2", line=dict(color="#F59E0B", width=2))
    fig.update_layout(title="Free cash flow to firm", yaxis2=dict(overlaying="y", side="right",
                      tickformat=".0%", showgrid=False))
    a.plotly_chart(style(fig), width="stretch")

    wf = go.Figure(go.Waterfall(
        measure=["relative", "relative", "total", "relative", "total"],
        x=["PV of FCFF", "PV of terminal value", "Enterprise value", "Net debt", "Equity value"],
        y=[g.pv_fcff, g.pv_terminal_value, 0, -co["net_debt"], 0],
        increasing=dict(marker_color=UP), decreasing=dict(marker_color=DOWN),
        totals=dict(marker_color=ACCENT), connector=dict(line=dict(color="#334155"))))
    wf.update_layout(title="Enterprise value to equity (Gordon)")
    b.plotly_chart(style(wf), width="stretch")

    sc = res["scenarios"].reset_index()
    bar = go.Figure(go.Bar(x=sc.scenario, y=sc.value_per_share,
                           marker_color=[DOWN, ACCENT, UP], text=[f"₹{v:,.0f}" for v in sc.value_per_share],
                           textposition="outside"))
    if res["price"]:
        bar.add_hline(y=res["price"], line_dash="dot", line_color="#F8FAFC",
                      annotation_text=f"Market ₹{res['price']:,.0f}")
    bar.update_layout(title="Bear / base / bull value per share")
    st.plotly_chart(style(bar, 320), width="stretch")

with tab2:
    a, b = st.columns(2)
    for col, df, title, xl in ((a, res["sens_g"], "WACC vs terminal growth", "Terminal growth"),
                               (b, res["sens_m"], "WACC vs exit EV/EBITDA", "Exit multiple")):
        hm = go.Figure(go.Heatmap(z=df.values, x=df.columns, y=df.index, colorscale="RdYlGn",
                                  text=[[f"{v:,.0f}" if pd.notna(v) else "" for v in r] for r in df.values],
                                  texttemplate="%{text}", showscale=False))
        hm.update_layout(title=f"Value per share: {title}", xaxis_title=xl, yaxis_title="WACC")
        col.plotly_chart(style(hm, 380), width="stretch")

with tab3:
    st.dataframe(pd.DataFrame({
        "Parameter": ["Risk-free rate", "Equity risk premium", "Beta", "Cost of equity (CAPM)",
                      "Size + specific premium", "Cost of equity used", "Pre-tax cost of debt",
                      "After-tax cost of debt", "Equity weight", "Debt weight", "WACC"],
        "Value": [f"{c['rf']:.2%}", f"{c['erp']:.2%}", f"{c['beta']:.2f} ({c['beta_source']})",
                  f"{c['ke_capm']:.2%}", f"{c['size_premium'] + c['specific_premium']:.2%}",
                  f"{c['ke']:.2%}", f"{c['kd_pre']:.2%}", f"{c['kd_after']:.2%}",
                  f"{c['we']:.0%}", f"{c['wd']:.0%}", f"{res['r']:.2%}"]}),
        hide_index=True, width="stretch")
    st.markdown(f"**Cross-check:** Gordon implies **{g.implied_metric:.1f}x** EV/EBITDA; "
                f"the exit multiple implies **{m.implied_metric:.1%}** growth forever.")

with tab4:
    st.markdown("**Forecast**")
    st.dataframe(res["fc"].round(2), hide_index=True, width="stretch")
    st.markdown("**History**")
    st.dataframe(res["hist"].round(3), hide_index=True, width="stretch")
    st.download_button("Download forecast CSV", res["fc"].to_csv(index=False), "forecast.csv")

st.caption("Educational project. Not investment advice. Market data for listed companies comes from Yahoo Finance.")
