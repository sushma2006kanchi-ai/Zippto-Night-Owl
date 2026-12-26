
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px


# ==========================================
# 1. PAGE CONFIGURATION
# ==========================================

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="🌙",
    layout="wide"
)

st.title("🌙 Zippto Night Owl")
st.subheader("Night-Time Business Performance & Experiment Dashboard")
st.caption("Cloud Kitchen / Night-Time Delivery Business Analytics")


# ==========================================
# 2. HELPER FUNCTIONS
# ==========================================

def load_csv(filename):
    path = OUT / filename

    if not path.exists():
        return None

    return pd.read_csv(path)


def load_json(filename):
    path = OUT / filename

    if not path.exists():
        return None

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def money(value):
    return f"₹{value:,.2f}"


def format_percentage(value):
    return f"{value:.2f}%"


def show_table(data, money_columns=None):
    if data is None or data.empty:
        st.warning("No data available.")
        return

    display = data.copy()

    for col in money_columns or []:
        if col in display.columns:
            display[col] = display[col].apply(
                lambda x: money(x) if pd.notna(x) else "-"
            )

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True
    )


# ==========================================
# 3. LOAD DELIVERED ORDERS
# ==========================================

df = load_csv("cleaned_delivered_orders.csv")

if df is None:
    st.error("cleaned_delivered_orders.csv not found.")
    st.stop()

required = ["city", "gmv", "created_at_ist"]

missing = [col for col in required if col not in df.columns]

if missing:
    st.error(f"Missing required columns: {missing}")
    st.stop()

df["created_at_ist"] = pd.to_datetime(
    df["created_at_ist"],
    errors="coerce"
)

df["gmv"] = pd.to_numeric(df["gmv"], errors="coerce")

for col in ["discount", "delivery_fee"]:
    if col not in df.columns:
        df[col] = 0

    df[col] = pd.to_numeric(
        df[col],
        errors="coerce"
    ).fillna(0)

df = df.dropna(
    subset=["created_at_ist", "city", "gmv"]
).copy()

df["order_date"] = df["created_at_ist"].dt.date
df["order_hour"] = df["created_at_ist"].dt.hour

df["day_type"] = df["order_hour"].apply(
    lambda h: "Night" if 0 <= h < 4 else "Day"
)

df["net_gmv"] = df["gmv"] - df["discount"]

launch_date = pd.Timestamp("2026-09-28").date()

df = df[df["order_date"] >= launch_date].copy()

if df.empty:
    st.error("No delivered orders found since launch.")
    st.stop()


# ==========================================
# 4. SIDEBAR FILTERS
# ==========================================

st.sidebar.title("Dashboard Filters")

available_cities = sorted(df["city"].unique())

selected_cities = st.sidebar.multiselect(
    "Select Cities",
    available_cities,
    default=available_cities
)

min_date = min(df["order_date"])
max_date = max(df["order_date"])

start_date = st.sidebar.date_input(
    "Start Date",
    value=min_date,
    min_value=min_date,
    max_value=max_date
)

end_date = st.sidebar.date_input(
    "End Date",
    value=max_date,
    min_value=min_date,
    max_value=max_date
)

if start_date > end_date:
    st.error("Start date must be before end date.")
    st.stop()

filtered = df[
    df["city"].isin(selected_cities)
    & (df["order_date"] >= start_date)
    & (df["order_date"] <= end_date)
].copy()

if filtered.empty:
    st.warning("No orders found for selected filters.")
    st.stop()


# ==========================================
# 5. BUSINESS OVERVIEW
# ==========================================

st.markdown("## 📊 Business Overview")

total_orders = len(filtered)

night_orders = int(
    (filtered["day_type"] == "Night").sum()
)

night_share = (
    night_orders / total_orders * 100
    if total_orders else 0
)

average_order_value = filtered["gmv"].mean()

if {"delivered_minutes", "promised_minutes"}.issubset(filtered.columns):

    actual = pd.to_numeric(
        filtered["delivered_minutes"],
        errors="coerce"
    )

    promised = pd.to_numeric(
        filtered["promised_minutes"],
        errors="coerce"
    )

    valid = actual.notna() & promised.notna()

    on_time = (
        (actual[valid] <= promised[valid]).mean() * 100
        if valid.any() else 0
    )

else:
    on_time = 0

k1, k2, k3, k4 = st.columns(4)

k1.metric("Delivered Orders", f"{total_orders:,}")
k2.metric("Night Orders", f"{night_orders:,}")
k3.metric("Night Order Share", format_percentage(night_share))
k4.metric("Average Order Value", money(average_order_value))

st.metric("Overall On-Time Delivery", format_percentage(on_time))


# ==========================================
# 6. CITY-WISE PERFORMANCE
# ==========================================

st.markdown("---")
st.markdown("## 🏙️ City-Wise Performance")

city_summary = (
    filtered.groupby("city")
    .agg(
        delivered_orders=("gmv", "size"),
        net_gmv=("net_gmv", "sum"),
        average_order_value=("gmv", "mean")
    )
    .reset_index()
)

left, right = st.columns(2)

with left:
    fig = px.bar(
        city_summary,
        x="city",
        y="net_gmv",
        title="Net GMV by City",
        labels={
            "city": "City",
            "net_gmv": "Net GMV (₹)"
        },
        text_auto=".2s"
    )

    st.plotly_chart(fig, use_container_width=True)

with right:
    fig = px.bar(
        city_summary,
        x="city",
        y="delivered_orders",
        title="Delivered Orders by City",
        labels={
            "city": "City",
            "delivered_orders": "Orders"
        },
        text_auto=True
    )

    st.plotly_chart(fig, use_container_width=True)

show_table(
    city_summary,
    ["net_gmv", "average_order_value"]
)


# ==========================================
# 7. DAY VS NIGHT ANALYSIS
# ==========================================

st.markdown("---")
st.markdown("## ☀️ Day vs 🌙 Night Performance")

day_night = (
    filtered.groupby("day_type")
    .agg(
        orders=("gmv", "size"),
        average_order_value=("gmv", "mean"),
        total_net_gmv=("net_gmv", "sum")
    )
    .reset_index()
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

show_table(
    day_night,
    ["average_order_value", "total_net_gmv"]
)


# ==========================================
# 8. ON-TIME DELIVERY
# ==========================================

st.markdown("---")
st.markdown("## 🚚 On-Time Delivery Performance")

if {"delivered_minutes", "promised_minutes"}.issubset(filtered.columns):

    ontime_df = filtered.copy()

    ontime_df["actual_minutes"] = pd.to_numeric(
        ontime_df["delivered_minutes"],
        errors="coerce"
    )

    ontime_df["promised_time"] = pd.to_numeric(
        ontime_df["promised_minutes"],
        errors="coerce"
    )

    ontime_df = ontime_df.dropna(
        subset=["actual_minutes", "promised_time"]
    )

    ontime_df["is_on_time"] = (
        ontime_df["actual_minutes"]
        <= ontime_df["promised_time"]
    )

    ontime_summary = (
        ontime_df.groupby("day_type")
        .agg(
            orders=("is_on_time", "size"),
            on_time_orders=("is_on_time", "sum"),
            on_time_percentage=("is_on_time", "mean")
        )
        .reset_index()
    )

    ontime_summary["on_time_percentage"] *= 100

    fig = px.bar(
        ontime_summary,
        x="day_type",
        y="on_time_percentage",
        title="On-Time Delivery Rate by Day Type",
        text_auto=".2f"
    )

    st.plotly_chart(fig, use_container_width=True)

    show_table(ontime_summary)

else:
    st.info("Delivery-time columns are unavailable.")


# ==========================================
# 9. CONTRIBUTION MARGIN
# ==========================================

st.markdown("---")
st.markdown("## 💰 Contribution Margin Analysis")

cm_day = load_csv("contribution_margin_day_night.csv")
cm_city = load_csv("contribution_margin_by_city.csv")

if cm_city is not None:

    # This output contains city-level full-period figures.
    # City selection can be applied, but date filtering cannot.

    cm_city_filtered = cm_city[
        cm_city["city"].isin(selected_cities)
    ].copy()

    st.markdown("### City-Level Contribution Margin")

    show_table(
        cm_city_filtered,
        [
            "revenue",
            "rider_cost",
            "packaging_cost",
            "allocated_store_cost",
            "full_night_store_fixed_cost",
            "unallocated_zero_order_cost",
            "contribution",
            "contribution_per_order"
        ]
    )

    cm_day_filtered = (
        cm_city_filtered.groupby("day_type")
        .agg(
            orders=("orders", "sum"),
            revenue=("revenue", "sum"),
            rider_cost=("rider_cost", "sum"),
            packaging_cost=("packaging_cost", "sum"),
            full_night_store_fixed_cost=(
                "full_night_store_fixed_cost", "sum"
            ),
            contribution=("contribution", "sum")
        )
        .reset_index()
    )

    cm_day_filtered["contribution_per_order"] = (
        cm_day_filtered["contribution"]
        / cm_day_filtered["orders"]
    )

    st.markdown("### Contribution Margin by Day Type")

    fig = px.bar(
        cm_day_filtered,
        x="day_type",
        y="contribution_per_order",
        title="Contribution Margin per Order",
        text_auto=".2f"
    )

    st.plotly_chart(fig, use_container_width=True)

    show_table(
        cm_day_filtered,
        [
            "revenue",
            "rider_cost",
            "packaging_cost",
            "full_night_store_fixed_cost",
            "contribution",
            "contribution_per_order"
        ]
    )

else:
    st.warning("City contribution margin file not found.")

st.caption(
    "Contribution margin is calculated from the precomputed "
    "full-period analysis. City filters apply; date filters do not."
)


# ==========================================
# 10. REFUND ANALYSIS
# ==========================================

st.markdown("---")
st.markdown("## ↩️ Refund Analysis")

refunds = load_csv("refund_rate_by_day_type.csv")

if refunds is not None:

    if "Unnamed: 0" in refunds.columns:
        refunds = refunds.rename(
            columns={"Unnamed: 0": "day_type"}
        )

    st.markdown("### Day vs Night Refund Rate")

    fig = px.bar(
        refunds,
        x="day_type",
        y="refund_rate_percentage",
        title="Refund Rate by Day Type",
        text_auto=".2f"
    )

    st.plotly_chart(fig, use_container_width=True)

    show_table(
        refunds,
        ["delivered_gmv", "refunded_gmv"]
    )

    st.caption(
        "Refund rate = refunded GMV divided by delivered GMV. "
        "These are full-period precomputed results."
    )

else:
    st.warning("Refund analysis file not found.")


# ==========================================
# 11. EXPERIMENT ANALYSIS
# ==========================================

st.markdown("---")
st.markdown("## 🧪 Free Delivery Experiment")

experiment = load_csv("experiment_summary.csv")

weekly = load_csv(
    "adjusted_weekly_experiment_effects.csv"
)

experiment_json = load_json(
    "adjusted_experiment_results.json"
)

if experiment is not None:

    st.markdown("### Control vs Free Delivery")

    show_table(
        experiment,
        [
            "total_gmv",
            "avg_gmv_per_user",
            "avg_night_gmv_per_user",
            "avg_margin_per_user"
        ]
    )

    if len(experiment) == 2:

        control = experiment[
            experiment["experiment_group"] == "control"
        ]

        treatment = experiment[
            experiment["experiment_group"] == "free_delivery"
        ]

        if not control.empty and not treatment.empty:

            control_rate = float(
                control.iloc[0]["avg_night_orders_per_user"]
            )

            treatment_rate = float(
                treatment.iloc[0]["avg_night_orders_per_user"]
            )

            lift = (
                (treatment_rate / control_rate) - 1
            ) * 100

            a, b, c = st.columns(3)

            a.metric(
                "Control Night Orders/User",
                f"{control_rate:.4f}"
            )

            b.metric(
                "Free Delivery Night Orders/User",
                f"{treatment_rate:.4f}"
            )

            c.metric(
                "Unadjusted Lift",
                f"{lift:.2f}%"
            )


if weekly is not None:

    st.markdown("### Adjusted Weekly Treatment Effect")

    fig = px.line(
        weekly,
        x="week_number",
        y="adjusted_lift_percentage",
        markers=True,
        title="Adjusted Night-Order Lift by Experiment Week",
        labels={
            "week_number": "Experiment Week",
            "adjusted_lift_percentage": "Adjusted Lift (%)"
        }
    )

    fig.add_hline(
        y=0,
        line_dash="dash"
    )

    st.plotly_chart(fig, use_container_width=True)

    show_table(weekly)


if experiment_json is not None:

    early = experiment_json.get(
        "early_four_weeks", {}
    )

    late = experiment_json.get(
        "later_weeks", {}
    )

    difference = experiment_json.get(
        "later_minus_early_effect", {}
    )

    st.markdown("### Early vs Late Treatment Effect")

    a, b, c = st.columns(3)

    a.metric(
        "Weeks 1–4 Adjusted Lift",
        f"{early.get('lift_percentage', 0):.2f}%"
    )

    b.metric(
        "Weeks 5–8 Adjusted Lift",
        f"{late.get('lift_percentage', 0):.2f}%"
    )

    c.metric(
        "Relative Effect Change",
        f"{difference.get('lift_percentage', 0):.2f}%"
    )

    st.write(
        "Early period p-value:",
        f"{early.get('p_value', float('nan')):.3g}"
    )

    st.write(
        "Late period p-value:",
        f"{late.get('p_value', float('nan')):.3g}"
    )

    st.write(
        "Effect change p-value:",
        f"{difference.get('p_value', float('nan')):.3g}"
    )

    st.caption(
        "Adjusted model: Poisson GEE with customer-level clustering, "
        "city and signup-tenure adjustment."
    )

else:
    st.warning("Adjusted experiment results not found.")

st.caption(
    "Experiment results are full-experiment precomputed estimates. "
    "The order date and city filters do not change these estimates."
)


# ==========================================
# 12. DATA QUALITY
# ==========================================

st.markdown("---")
st.markdown("## 🧹 Data Quality Summary")

cleaning = load_json("cleaning_summary.json")

if cleaning is not None:

    quality_items = {
        "Original Rows": cleaning.get("original_order_rows"),
        "Exact Duplicates Removed": cleaning.get(
            "exact_duplicate_rows_removed"
        ),
        "Repeated Order IDs Removed": cleaning.get(
            "repeated_order_id_rows_removed"
        ),
        "Test Orders Excluded": cleaning.get(
            "test_orders_excluded"
        ),
        "Final Business Rows": cleaning.get(
            "business_order_rows"
        ),
        "Missing IST Timestamps": cleaning.get(
            "missing_ist_timestamps"
        )
    }

    cols = st.columns(3)

    for i, (label, value) in enumerate(quality_items.items()):
        cols[i % 3].metric(
            label,
            f"{value:,}" if isinstance(value, (int, float)) else str(value)
        )

    with st.expander("View complete cleaning summary"):
        st.json(cleaning)

st.markdown("---")

st.caption(
    "Zippto Night Owl | Data Analytics Project | "
    "Financial and experiment outputs use the documented "
    "full-period analysis methodology."
)
