import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
DB = ROOT / "warehouse" / "CreditRiskDW_prototype.sqlite"

st.set_page_config(page_title="Credit Risk Portfolio Monitor", page_icon="📊", layout="wide")

@st.cache_data(ttl=300)
def load_data():
    con = sqlite3.connect(DB)
    monthly = pd.read_sql("""
        SELECT d.YearMonth, d.FullDate, SUM(f.BillAmount) Balance,
               SUM(f.PaymentAmount) Payments,
               AVG(f.IsDelinquent * 1.0) DelinquencyRate,
               SUM(f.BillAmount) * 1.0 / SUM(f.CreditLimitAmount) UtilisationRate
        FROM FactMonthlyStatement f
        JOIN DimDate d ON d.DateKey = f.DateKey
        GROUP BY d.YearMonth, d.FullDate
        ORDER BY d.FullDate
    """, con)

    heatmap = pd.read_sql("""
        SELECT c.Education, c.AgeBand,
               AVG(f.IsDelinquent * 1.0) DelinquencyRate,
               COUNT(*) Accounts,
               SUM(CASE WHEN f.IsDelinquent = 1 THEN f.BillAmount ELSE 0 END) BalanceAtRisk
        FROM FactMonthlyStatement f
        JOIN DimCustomer c ON c.CustomerKey = f.CustomerKey
        WHERE f.DateKey = 20050930
          AND c.Education <> 'Unknown'
        GROUP BY c.Education, c.AgeBand
    """, con)

    outcomes = pd.read_sql("""
        SELECT c.CustomerID, o.DefaultFlag, o.LatestBillAmount,
               o.CreditLimitAmount, o.MaxMonthsPastDue6M,
               c.Gender, c.Education, c.MaritalStatus, c.CreditLimitBand,
               c.AgeBand, rs.StatusGroup
        FROM FactCreditOutcome o
        JOIN DimCustomer c ON c.CustomerKey = o.CustomerKey
        JOIN FactMonthlyStatement f ON f.CustomerKey = o.CustomerKey
                                   AND f.DateKey = 20050930
        JOIN DimRepaymentStatus rs ON rs.RepaymentStatusKey = f.RepaymentStatusKey
    """, con)

    customers = pd.read_sql("""
        SELECT f.CustomerKey, c.CustomerID, d.YearMonth, d.FullDate,
               c.Gender, c.Education, c.AgeBand, c.CreditLimitBand,
               rs.StatusGroup, rs.StatusDescription,
               f.BillAmount, f.PaymentAmount, f.MonthsPastDue, f.IsDelinquent
        FROM FactMonthlyStatement f
        JOIN DimCustomer c ON c.CustomerKey = f.CustomerKey
        JOIN DimDate d ON d.DateKey = f.DateKey
        JOIN DimRepaymentStatus rs ON rs.RepaymentStatusKey = f.RepaymentStatusKey
    """, con)
    con.close()
    outcomes["Utilisation"] = outcomes["LatestBillAmount"] / outcomes["CreditLimitAmount"].replace(0, pd.NA)
    outcomes["UtilisationBand"] = pd.cut(
        outcomes["Utilisation"].astype(float), [-1e9, 0.1, 0.5, 0.8, 1.0, 1e9], right=False,
        labels=["1. < 10%", "2. 10-49%", "3. 50-79%", "4. 80-100%", "5. Over limit"]
    )
    return monthly, heatmap, outcomes, customers

monthly, heatmap, outcomes, customers = load_data()

st.markdown("# Credit Card Portfolio Risk Monitor")
st.caption("Interactive analysis of the 30,000-customer portfolio | SQLite warehouse prototype")

with st.sidebar:
    st.header("Portfolio Filters")
    genders = ["All"] + sorted(outcomes["Gender"].dropna().unique().tolist())
    gender = st.selectbox("Gender", genders)
    limit_bands = ["All"] + sorted(outcomes["CreditLimitBand"].dropna().unique().tolist())
    limit_band = st.selectbox("Credit limit band", limit_bands)
    month_options = monthly["YearMonth"].tolist()
    month_range = st.select_slider("Statement month range", options=month_options,
                                   value=(month_options[0], month_options[-1]))
    st.divider()
    st.markdown("**Dashboard meaning**")
    st.markdown("Red indicates elevated portfolio risk; blue indicates lower risk.")

filtered_outcomes = outcomes.copy()
if gender != "All":
    filtered_outcomes = filtered_outcomes[filtered_outcomes["Gender"] == gender]
if limit_band != "All":
    filtered_outcomes = filtered_outcomes[filtered_outcomes["CreditLimitBand"] == limit_band]

start_idx = monthly[monthly["YearMonth"] == month_range[0]].index[0]
end_idx = monthly[monthly["YearMonth"] == month_range[1]].index[0]
filtered_monthly = monthly.iloc[start_idx:end_idx + 1]

latest = filtered_monthly.iloc[-1]
previous = filtered_monthly.iloc[-2] if len(filtered_monthly) > 1 else latest
portfolio_default = filtered_outcomes["DefaultFlag"].mean()

k1, k2, k3, k4 = st.columns(4)
k1.metric("Outstanding balance", f"NT$ {latest['Balance']/1e9:.2f}B",
          f"{latest['Balance']/previous['Balance']-1:+.1%}")
k2.metric("Payments", f"NT$ {latest['Payments']/1e6:.0f}M",
          f"{latest['Payments']/previous['Payments']-1:+.1%}")
k3.metric("Delinquency rate", f"{latest['DelinquencyRate']:.1%}",
          f"{(latest['DelinquencyRate']-previous['DelinquencyRate'])*100:+.1f} pts")
k4.metric("Default rate", f"{portfolio_default:.1%}",
          f"{int(filtered_outcomes['DefaultFlag'].sum())} defaulters")

left, right = st.columns([1.7, 1])
with left:
    st.subheader("Portfolio trend")
    metric = st.radio("Metric", ["Delinquency Rate", "Utilisation Rate", "Outstanding Balance", "Payments"], horizontal=True)
    field = {"Delinquency Rate": "DelinquencyRate", "Utilisation Rate": "UtilisationRate",
             "Outstanding Balance": "Balance", "Payments": "Payments"}[metric]
    chart = px.line(filtered_monthly, x="YearMonth", y=field, markers=True)
    chart.update_traces(line_color="#c0392b" if "Rate" in metric else "#1f4e79", line_width=3)
    chart.update_layout(height=360, margin=dict(l=20, r=20, t=20, b=20), hovermode="x unified",
                        yaxis_title="NT$" if field in ["Balance", "Payments"] else "Rate")
    if "Rate" in metric:
        chart.update_yaxes(tickformat=".0%")
    else:
        chart.update_yaxes(tickformat="~s")
    st.plotly_chart(chart, use_container_width=True)

with right:
    st.subheader("September delinquency heatmap")
    pivot = heatmap.pivot(index="Education", columns="AgeBand", values="DelinquencyRate")
    heat = px.imshow(pivot * 100, aspect="auto", color_continuous_scale="Reds",
                     labels={"color": "Delinquency %"}, text_auto=".0f")
    heat.update_layout(height=360, margin=dict(l=20, r=20, t=20, b=20), coloraxis_showscale=False)
    st.plotly_chart(heat, use_container_width=True)

col1, col2 = st.columns(2)
with col1:
    st.subheader("Default rate by September repayment status")
    status = filtered_outcomes.groupby("StatusGroup", as_index=False).agg(
        Customers=("DefaultFlag", "size"), DefaultRate=("DefaultFlag", "mean"))
    status = status.sort_values("DefaultRate")
    bar = px.bar(status, x="DefaultRate", y="StatusGroup", orientation="h", text="DefaultRate",
                 color="DefaultRate", color_continuous_scale=["#1f4e79", "#c0392b"])
    bar.update_traces(texttemplate="%{text:.1%}", textposition="outside")
    bar.add_vline(x=portfolio_default, line_dash="dash", line_color="#7f8c8d",
                  annotation_text="Portfolio average", annotation_position="top")
    bar.update_layout(height=360, xaxis_tickformat=".0%", coloraxis_showscale=False,
                      margin=dict(l=20, r=20, t=20, b=20))
    st.plotly_chart(bar, use_container_width=True)

with col2:
    st.subheader("Default rate by customer segment")
    segment = st.selectbox("Segment", ["CreditLimitBand", "Education", "AgeBand", "Gender", "UtilisationBand"], key="segment")
    segment_df = filtered_outcomes.groupby(segment, observed=True, as_index=False).agg(
        Customers=("DefaultFlag", "size"), DefaultRate=("DefaultFlag", "mean"))
    seg_chart = px.bar(segment_df, x=segment, y="DefaultRate", text="DefaultRate",
                       color="DefaultRate", color_continuous_scale=["#1f4e79", "#c0392b"])
    seg_chart.update_traces(texttemplate="%{text:.1%}")
    seg_chart.add_hline(y=portfolio_default, line_dash="dash", line_color="#7f8c8d")
    seg_chart.update_layout(height=360, yaxis_tickformat=".0%", coloraxis_showscale=False,
                            margin=dict(l=20, r=20, t=20, b=20), xaxis_title=None)
    st.plotly_chart(seg_chart, use_container_width=True)

st.subheader("Customer drill-down")
search = st.text_input("Search Customer ID")
detail = customers.copy()
if search:
    detail = detail[detail["CustomerID"].astype(str).str.contains(search, case=False, na=False)]
if gender != "All":
    detail = detail[detail["Gender"] == gender]
if limit_band != "All":
    detail = detail[detail["CreditLimitBand"] == limit_band]
detail = detail.sort_values(["CustomerID", "FullDate"])
st.dataframe(detail[["CustomerID", "YearMonth", "Gender", "Education", "CreditLimitBand",
                     "StatusDescription", "BillAmount", "PaymentAmount", "MonthsPastDue"]],
             use_container_width=True, hide_index=True, height=300)

st.caption(
    "Demo only: uses the public UCI Default of Credit Card Clients dataset (CC BY 4.0); "
    "not real or current customer data. September delinquency includes a documented "
    "repayment-status coding change in the source."
)
