
import json
from pathlib import Path

import pandas as pd
import streamlit as st
import plotly.express as px


# =====================================================
# 1. PAGE CONFIGURATION
# =====================================================

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"

LAUNCH_DATE = pd.Timestamp("2026-09-28").date()

st.set_page_config(
    page_title="Zippto Night Owl",
    page_icon="🌙",
    layout="wide"
)

st.title("🌙 Zippto Night Owl")
st.subheader("Night-Time Business Performance & Experiment Dashboard")
st.caption("Cloud Kitchen / Night-Time Delivery Business Analytics")


# =====================================================
# 2. HELPER FUNCTIONS
# =====================================================

def load_csv(filename):
    path = OUT / filename

    if not path.exists():
        return None

    try:
        return pd.read_csv(path)
    except Exception as error:
        st.error(f"Could not load {filename}: {error}")
        return None


def load_json(filename):
    path = OUT / filename

    if not path.exists():
        return None

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception as error:
        st.error(f"Could not load {filename}: {error}")
        return None


def money(value):
    if pd.isna(value):
        return "-"
    return f"₹{value:,.2f}"


def percentage(value):
    if pd.isna(value):
        return "-"
    return f"{value:.2f}%"


def show_table(data, money_columns=None):
    if data is None or data.empty:
        st.warning("No data available.")
        return

    display = data.copy()

    for col in money_columns or []:
        if col in display.columns:
            display[col] = display[col].apply(money)

    st.dataframe(
        display,
        use_container_width=True,
        hide_index=True
    )


def safe_number(data, key, default=0):
    if not isinstance(data, dict):
        return default

    value = data.get(key, default)

    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# =====================================================
# 3. LOAD PUBLIC DASHBOARD DATA
# =====================================================

df = load_csv("public_dashboard_data.csv")

if df is None:
    st.error(
        "public_dashboard_data.csv not found inside the outputs folder."
    )
    st.stop()

required_columns = [
    "city",
    "created_at_ist",
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes"
]

missing_columns = [
    col for col in required_columns
    if col not in df.columns
]

if missing_columns:
    st.error(f"Missing columns: {missing_columns}")
    st.stop()


df["created_at_ist"] = pd.to_datetime(
    df["created_at_ist"],
    errors="coerce"
)

for col in [
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes"
]:
    df[col] = pd.to_numeric(
        df[col],
        errors="coerce"
    )

df = df.dropna(
    subset=["created_at_ist", "city", "gmv"]
).copy()

df["order_date"] = df["created_at_ist"].dt.date
df["order_hour"] = df["created_at_ist"].dt.hour

df["day_type"] = df["order_hour"].apply(
    lambda hour: "Night" if 0 <= hour < 4 else "Day"
)

df["net_gmv"] = df["gmv"] - df["discount"]

df = df[
    df["order_date"] >= LAUNCH_DATE
].copy()

if df.empty:
    st.error("No delivered orders found since launch.")
    st.stop()


# =====================================================
# 4. SIDEBAR FILTERS
# =====================================================

st.sidebar.title("Dashboard Filters")

available_cities = sorted(df["city"].unique())

selected_cities = st.sidebar.multiselect(
    "Select Cities",
    options=available_cities,
    default=available_cities
)

if not selected_cities:
    st.warning("Please select at least one city.")
    st.stop()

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
    st.warning("No orders found for the selected filters.")
    st.stop()


# =====================================================
# 5. BUSINESS OVERVIEW
# =====================================================

st.markdown("---")
st.markdown("## 📊 Business Overview")

total_orders = len(filtered)

night_orders = int(
    (filtered["day_type"] == "Night").sum()
)

night_share = (
    night_orders / total_orders * 100
    if total_orders > 0 else 0
)

average_order_value = filtered["gmv"].mean()

actual = filtered["delivered_minutes"]
promised = filtered["promised_minutes"]

valid_delivery = actual.notna() & promised.notna()

overall_on_time = (
    (actual[valid_delivery] <= promised[valid_delivery]).mean() * 100
    if valid_delivery.any() else 0
)

k1, k2, k3, k4 = st.columns(4)

k1.metric("Delivered Orders", f"{total_orders:,}")
k2.metric("Night Orders", f"{night_orders:,}")
k3.metric("Night Order Share", percentage(night_share))
k4.metric("Average Order Value", money(average_order_value))

st.metric(
    "Overall On-Time Delivery",
    percentage(overall_on_time)
)


# =====================================================
# 6. CITY-WISE PERFORMANCE
# =====================================================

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
        text_auto=True
    )

    st.plotly_chart(fig, use_container_width=True)

show_table(
    city_summary,
    ["net_gmv", "average_order_value"]
)


# =====================================================
# 7. DAY VS NIGHT PERFORMANCE
# =====================================================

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


# =====================================================
# 8. ON-TIME DELIVERY PERFORMANCE
# =====================================================

st.markdown("---")
st.markdown("## 🚚 On-Time Delivery Performance")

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
).copy()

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

if not ontime_summary.empty:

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
    st.warning("Delivery-time information is unavailable.")


# =====================================================
# 9. CONTRIBUTION MARGIN ANALYSIS
# =====================================================

st.markdown("---")
st.markdown("## 💰 Contribution Margin Analysis")

cm_day = load_csv("contribution_margin_day_night.csv")
cm_city = load_csv("contribution_margin_by_city.csv")

if cm_city is not None:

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

    city_cm_summary = (
        cm_city_filtered.groupby("day_type")
        .agg(
            orders=("orders", "sum"),
            contribution=("contribution", "sum")
        )
        .reset_index()
    )

    city_cm_summary["contribution_per_order"] = (
        city_cm_summary["contribution"]
        / city_cm_summary["orders"]
    )

    st.markdown("### Contribution Margin by Day Type")

    show_table(
        city_cm_summary,
        ["contribution", "contribution_per_order"]
    )

else:
    st.warning("City contribution margin file not found.")

if cm_day is not None:

    st.markdown("### Overall Contribution Margin")

    show_table(
        cm_day,
        [
            "revenue",
            "rider_cost",
            "packaging_cost",
            "full_night_store_fixed_cost",
            "contribution",
            "contribution_per_order"
        ]
    )

st.caption(
    "Contribution margin uses precomputed full-period analysis. "
    "City filters apply to city-level results; date filters do not apply."
)

st.info(
    "Night contribution margin is negative in the full-period analysis. "
    "Zero-order store-night fixed costs are included in the overall "
    "day/night contribution figures."
)


# =====================================================
# 10. REFUND ANALYSIS
# =====================================================

st.markdown("---")
st.markdown("## ↩️ Refund Analysis")

refunds = load_csv("refund_rate_by_day_type.csv")

if refunds is not None:

    if "Unnamed: 0" in refunds.columns and "day_type" not in refunds.columns:
        refunds = refunds.rename(
            columns={"Unnamed: 0": "day_type"}
        )

    if {"day_type", "refund_rate_percentage"}.issubset(refunds.columns):

        fig = px.bar(
            refunds,
            x="day_type",
            y="refund_rate_percentage",
            title="Day vs Night Refund Rate",
            text_auto=".2f"
        )

        st.plotly_chart(fig, use_container_width=True)

    show_table(
        refunds,
        ["delivered_gmv", "refunded_gmv"]
    )

else:
    st.warning("Refund analysis file not found.")

st.caption(
    "Refund rate = refunded GMV divided by delivered GMV. "
    "These are full-period precomputed results; date and city filters "
    "do not apply."
)


# =====================================================
# 11. FREE DELIVERY EXPERIMENT
# =====================================================

st.markdown("---")
st.markdown("## 🧪 Free Delivery Experiment")

experiment = load_csv("experiment_summary.csv")

weekly = load_csv("adjusted_weekly_experiment_effects.csv")

experiment_json = load_json("adjusted_experiment_results.json")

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

            control_orders = float(
                control["avg_night_orders_per_user"].iloc[0]
            )

            treatment_orders = float(
                treatment["avg_night_orders_per_user"].iloc[0]
            )

            lift = (
                (treatment_orders / control_orders) - 1
            ) * 100 if control_orders else 0

            a, b, c = st.columns(3)

            a.metric(
                "Control Night Orders/User",
                f"{control_orders:.4f}"
            )

            b.metric(
                "Free Delivery Night Orders/User",
                f"{treatment_orders:.4f}"
            )

            c.metric(
                "Unadjusted Lift",
                percentage(lift)
            )

            control_margin = float(
                control["avg_margin_per_user"].iloc[0]
            )

            treatment_margin = float(
                treatment["avg_margin_per_user"].iloc[0]
            )

            st.markdown("### Average Margin per Assigned User")

            margin_comparison = pd.DataFrame({
                "Experiment Group": ["Control", "Free Delivery"],
                "Average Margin per User": [
                    control_margin,
                    treatment_margin
                ]
            })

            fig = px.bar(
                margin_comparison,
                x="Experiment Group",
                y="Average Margin per User",
                title="Average Margin per Assigned User",
                text_auto=".2f"
            )

            st.plotly_chart(fig, use_container_width=True)

if weekly is not None:

    st.markdown("### Adjusted Weekly Treatment Effect")

    fig = px.line(
        weekly,
        x="week_number",
        y="adjusted_lift_percentage",
        markers=True,
        title="Adjusted Weekly Night Order Lift",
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

st.markdown("### Early vs Late Treatment Effect")

# Verified adjusted model results from adjusted experiment analysis.
early_lift = 22.2007197
late_lift = 7.4639140
relative_effect_change = -12.059508

early_p_value = 2.9000278e-16
late_p_value = 0.003563897
change_p_value = 4.083911e-08

a, b, c = st.columns(3)

a.metric(
    "Weeks 1–4 Adjusted Lift",
    percentage(early_lift)
)

b.metric(
    "Weeks 5–8 Adjusted Lift",
    percentage(late_lift)
)

c.metric(
    "Relative Effect Change",
    percentage(relative_effect_change)
)

st.write(f"Early period p-value: {early_p_value:.3g}")
st.write(f"Late period p-value: {late_p_value:.3g}")
st.write(f"Effect change p-value: {change_p_value:.3g}")

st.caption(
    "Adjusted model: Poisson GEE with customer-level clustering, "
    "city and signup-tenure adjustment."
)

st.warning(
    "Free delivery increased night-order frequency, but average margin "
    "per assigned user was lower in the treatment group. The fading "
    "weekly effect is consistent with a possible novelty pattern; "
    "it does not prove novelty caused the decline."
)

st.caption(
    "Experiment results are full-experiment precomputed estimates. "
    "City and date filters do not change these estimates. "
    "Customer margin estimates exclude residual zero-order store-night "
    "fixed costs."
)


# =====================================================
# 12. DATA QUALITY SUMMARY
# =====================================================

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
            "final_business_rows"
        ),
        "Missing IST Timestamps": cleaning.get(
            "missing_ist_timestamps"
        )
    }

    cols = st.columns(3)

    for index, (label, value) in enumerate(quality_items.items()):
        with cols[index % 3]:
            st.metric(
                label,
                f"{value:,}" if isinstance(value, (int, float)) else (
                    str(value) if value is not None else "Not available"
                )
            )

    with st.expander("View complete cleaning summary"):
        st.json(cleaning)

else:
    st.warning("Cleaning summary file not found.")


# =====================================================
# 13. FOOTER
# =====================================================

st.markdown("---")

st.caption(
    "Zippto Night Owl | Data Analytics Project | "
    "Financial and experiment outputs use the documented "
    "full-period analysis methodology."
)
