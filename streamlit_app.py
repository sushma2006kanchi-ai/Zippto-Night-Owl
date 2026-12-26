import json
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="🌙",
    layout="wide"
)

st.title("Zippto Night Owl")
st.subheader("Night-Time Business Performance & Experiment Dashboard")
st.caption("India AI Open | Round 2 | Data Analyst")

def load_csv(name):
    path = OUT / name
    if not path.exists():
        st.error(f"Required file missing: {name}")
        st.stop()
    return pd.read_csv(path)

def load_json(name):
    path = OUT / name
    if not path.exists():
        st.error(f"Required file missing: {name}")
        st.stop()
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def money(value):
    return f"₹{value:,.2f}"

# ==========================================
# 1. LOAD AGGREGATED DATA
# ==========================================

df = load_csv("dashboard_daily_aggregates.csv")

required = [
    "city", "order_date", "day_type", "order_count",
    "gmv_sum", "net_gmv_sum", "valid_delivery_count",
    "on_time_order_count"
]

missing = [c for c in required if c not in df.columns]
if missing:
    st.error(f"Missing aggregate columns: {missing}")
    st.stop()

df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
df = df.dropna(subset=["order_date", "city"])

# ==========================================
# 2. DASHBOARD FILTERS
# ==========================================

st.sidebar.title("Dashboard Filters")

cities = sorted(df["city"].unique().tolist())
selected_cities = st.sidebar.multiselect(
    "Select cities",
    cities,
    default=cities
)

min_date = df["order_date"].min().date()
max_date = df["order_date"].max().date()

date_range = st.sidebar.date_input(
    "Select date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

if not selected_cities:
    st.warning("Please select at least one city.")
    st.stop()

if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
    st.info("Please select both a start date and an end date.")
    st.stop()

start_date, end_date = date_range

if start_date > end_date:
    st.error("Start date cannot be after end date.")
    st.stop()

filtered = df[
    df["city"].isin(selected_cities)
    & (df["order_date"].dt.date >= start_date)
    & (df["order_date"].dt.date <= end_date)
].copy()

if filtered.empty:
    st.warning("No data available for the selected filters.")
    st.stop()

# ==========================================
# 3. BUSINESS OVERVIEW
# ==========================================

st.markdown("---")
st.header("Business Overview")

total_orders = int(filtered["order_count"].sum())
night_orders = int(
    filtered.loc[filtered["day_type"] == "Night", "order_count"].sum()
)

night_share = night_orders / total_orders * 100 if total_orders else 0

total_gmv = filtered["gmv_sum"].sum()
average_order_value = total_gmv / total_orders if total_orders else 0

valid_deliveries = int(filtered["valid_delivery_count"].sum())
on_time_orders = int(filtered["on_time_order_count"].sum())
on_time_rate = (
    on_time_orders / valid_deliveries * 100
    if valid_deliveries else 0
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Delivered Orders", f"{total_orders:,}")
k2.metric("Night Orders", f"{night_orders:,}")
k3.metric("Night Order Share", f"{night_share:.2f}%")
k4.metric("Average Order Value", money(average_order_value))

st.metric("Overall On-Time Delivery", f"{on_time_rate:.2f}%")

# ==========================================
# 4. CITY-WISE PERFORMANCE
# ==========================================

st.markdown("---")
st.header("City-Wise Performance")

city_summary = (
    filtered.groupby("city", as_index=False)
    .agg(
        delivered_orders=("order_count", "sum"),
        net_gmv=("net_gmv_sum", "sum"),
        total_gmv=("gmv_sum", "sum")
    )
)

city_summary["average_order_value"] = (
    city_summary["total_gmv"] / city_summary["delivered_orders"]
)

left, right = st.columns(2)

with left:
    fig = px.bar(
        city_summary,
        x="city",
        y="net_gmv",
        title="Net GMV by City",
        text_auto=".2s"
    )
    st.plotly_chart(fig, use_container_width=True)

with right:
    fig = px.bar(
        city_summary,
        x="city",
        y="delivered_orders",
        title="Delivered Orders by City",
        text_auto=True
    )
    st.plotly_chart(fig, use_container_width=True)

st.dataframe(city_summary, use_container_width=True, hide_index=True)

# ==========================================
# 5. DAY VS NIGHT
# ==========================================

st.markdown("---")
st.header("Day vs Night Performance")

day_night = (
    filtered.groupby("day_type", as_index=False)
    .agg(
        orders=("order_count", "sum"),
        total_gmv=("gmv_sum", "sum"),
        net_gmv=("net_gmv_sum", "sum")
    )
)

day_night["average_order_value"] = (
    day_night["total_gmv"] / day_night["orders"]
)

left, right = st.columns(2)

with left:
    fig = px.pie(
        day_night,
        names="day_type",
        values="orders",
        title="Day vs Night Order Share",
        hole=0.4
    )
    st.plotly_chart(fig, use_container_width=True)

with right:
    fig = px.bar(
        day_night,
        x="day_type",
        y="average_order_value",
        title="Average Order Value",
        text_auto=".2f"
    )
    st.plotly_chart(fig, use_container_width=True)

st.dataframe(day_night, use_container_width=True, hide_index=True)

# ==========================================
# 6. ON-TIME DELIVERY
# ==========================================

st.markdown("---")
st.header("On-Time Delivery Performance")

ontime = (
    filtered.groupby("day_type", as_index=False)
    .agg(
        valid_deliveries=("valid_delivery_count", "sum"),
        on_time_orders=("on_time_order_count", "sum")
    )
)

ontime["on_time_percentage"] = (
    ontime["on_time_orders"]
    / ontime["valid_deliveries"].replace(0, float("nan"))
    * 100
)

fig = px.bar(
    ontime,
    x="day_type",
    y="on_time_percentage",
    title="On-Time Delivery Rate by Day Type",
    text_auto=".2f"
)
st.plotly_chart(fig, use_container_width=True)
st.dataframe(ontime, use_container_width=True, hide_index=True)

# ==========================================
# 7. CONTRIBUTION MARGIN
# ==========================================

st.markdown("---")
st.header("Contribution Margin Analysis")

cm_day = load_csv("contribution_margin_day_night.csv")
cm_city = load_csv("contribution_margin_by_city.csv")

cm_city_filtered = cm_city[
    cm_city["city"].isin(selected_cities)
].copy()

st.subheader("City-Level Contribution Margin")
st.dataframe(cm_city_filtered, use_container_width=True, hide_index=True)

st.subheader("Overall Day vs Night Contribution Margin")
st.dataframe(cm_day, use_container_width=True, hide_index=True)

st.info(
    "Contribution margin and financial results use precomputed full-period "
    "analysis. The city filter applies to city-level contribution results; "
    "the date filter does not recalculate these figures."
)

# ==========================================
# 8. REFUND ANALYSIS
# ==========================================

st.markdown("---")
st.header("Refund Analysis")

refunds = load_csv("refund_rate_by_day_type.csv")

if "Unnamed: 0" in refunds.columns and "day_type" not in refunds.columns:
    refunds = refunds.rename(columns={"Unnamed: 0": "day_type"})

if {"day_type", "refund_rate_percentage"}.issubset(refunds.columns):
    fig = px.bar(
        refunds,
        x="day_type",
        y="refund_rate_percentage",
        title="Day vs Night Refund Rate",
        text_auto=".2f"
    )
    st.plotly_chart(fig, use_container_width=True)

st.dataframe(refunds, use_container_width=True, hide_index=True)
st.caption("Refund rates are precomputed full-period estimates.")

# ==========================================
# 9. FREE DELIVERY EXPERIMENT
# ==========================================

st.markdown("---")
st.header("Free-Delivery Experiment")

experiment = load_csv("experiment_summary.csv")
weekly = load_csv("adjusted_weekly_experiment_effects.csv")
experiment_json = load_json("adjusted_experiment_results.json")

st.subheader("Control vs Free Delivery")
st.dataframe(experiment, use_container_width=True, hide_index=True)

st.subheader("Weekly Adjusted Experiment Effect")

fig = px.bar(
    weekly,
    x="week_number",
    y="adjusted_lift_percentage",
    title="Adjusted Night-Order Lift by Experiment Week",
    labels={
        "week_number": "Experiment Week",
        "adjusted_lift_percentage": "Adjusted Lift (%)"
    },
    text_auto=".2f"
)
st.plotly_chart(fig, use_container_width=True)

st.subheader("Adjusted Statistical Model Results")
st.json(experiment_json)

st.caption(
    "Experiment statistics are precomputed full-period estimates and "
    "are not recalculated by the dashboard filters."
)

# ==========================================
# 10. DATA QUALITY
# ==========================================

st.markdown("---")
st.header("Data Quality Summary")

cleaning = load_json("cleaning_summary.json")
st.json(cleaning)

st.markdown("---")
st.caption(
    "Zippto Night Owl | India AI Open Round 2 | Data Analyst (Gen AI)"
)
