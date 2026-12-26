
import pandas as pd
import numpy as np
import json
from pathlib import Path

# =====================================================
# 1. SETTINGS AND FILES
# =====================================================

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"
OUT.mkdir(exist_ok=True)

LAUNCH_DATE = pd.Timestamp("2026-09-28")

GROSS_MARGIN = 0.22
PACKAGING_COST = 7.0
NIGHT_STORE_COST = 2300.0

orders = pd.read_csv(OUT / "cleaned_orders.csv")
delivered = pd.read_csv(OUT / "cleaned_delivered_orders.csv")
refunds = pd.read_csv(OUT / "cleaned_refund_orders.csv")

stores = pd.read_csv(BASE / "stores.csv")
rider_costs = pd.read_csv(BASE / "cost_rider_by_hour.csv")
experiment = pd.read_csv(BASE / "experiment_assignment.csv")

with open(BASE / "cost_sheet.json", "r") as f:
    cost_sheet = json.load(f)

# =====================================================
# 2. DATA PREPARATION
# =====================================================

for df in [orders, delivered, refunds]:

    df["created_at_ist"] = pd.to_datetime(
        df["created_at_ist"],
        utc=True
    ).dt.tz_convert("Asia/Kolkata")

    df["order_date"] = df["created_at_ist"].dt.date
    df["hour"] = df["created_at_ist"].dt.hour

    df["day_type"] = np.where(
        df["hour"].between(0, 3),
        "Night",
        "Day"
    )

    for col in ["gmv", "discount", "delivery_fee"]:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        ).fillna(0)

# Since-launch filter
orders_since = orders[
    orders["created_at_ist"] >=
    pd.Timestamp(LAUNCH_DATE, tz="Asia/Kolkata")
].copy()

delivered_since = delivered[
    delivered["created_at_ist"] >=
    pd.Timestamp(LAUNCH_DATE, tz="Asia/Kolkata")
].copy()

# =====================================================
# 3. LINK REFUNDS TO ORIGINAL ORDERS
# =====================================================

refunds["original_order_id"] = (
    refunds["order_id"]
    .astype(str)
    .str.replace(r"-R$", "", regex=True)
)

refunds = refunds.rename(
    columns={"gmv": "refund_gmv_raw"}
)

original_orders = orders[
    [
        "order_id",
        "city",
        "store_id",
        "customer_id",
        "created_at_ist",
        "order_date",
        "day_type",
        "status"
    ]
].copy()

refund_linked = refunds.merge(
    original_orders,
    left_on="original_order_id",
    right_on="order_id",
    how="left",
    suffixes=("_refund", "_original")
)

refund_linked["refund_gmv"] = (
    refund_linked["refund_gmv_raw"].abs()
)

refund_linked_since = refund_linked[
    refund_linked["created_at_ist_original"].notna()
    & (
        refund_linked["created_at_ist_original"]
        >= pd.Timestamp(LAUNCH_DATE, tz="Asia/Kolkata")
    )
].copy()

unmatched_refunds = refund_linked[
    refund_linked["created_at_ist_original"].isna()
].copy()

refund_linked_since.to_csv(
    OUT / "refunds_linked_to_original_orders.csv",
    index=False
)

unmatched_refunds.to_csv(
    OUT / "unmatched_refunds_audit.csv",
    index=False
)

# =====================================================
# 4. Q1 - DELIVERED ORDERS
# =====================================================

q1 = len(delivered)
q1_since = len(delivered_since)

# =====================================================
# 5. Q2 - NET GMV BY CITY
# =====================================================

city_gmv = (
    delivered_since.groupby("city")["gmv"].sum()
)

city_refunds = (
    refund_linked_since
    .groupby("city_original")["refund_gmv"]
    .sum()
)

city_summary = pd.DataFrame({
    "delivered_gmv": city_gmv,
    "refunded_gmv": city_refunds
}).fillna(0)

city_summary["net_gmv"] = (
    city_summary["delivered_gmv"]
    - city_summary["refunded_gmv"]
)

city_summary = city_summary.sort_values(
    "net_gmv",
    ascending=False
)

city_summary.to_csv(
    OUT / "city_net_gmv.csv"
)

# =====================================================
# 6. Q3 - NIGHT ORDER SHARE
# =====================================================

night_count = int(
    (delivered_since["day_type"] == "Night").sum()
)

day_count = int(
    (delivered_since["day_type"] == "Day").sum()
)

total_since = len(delivered_since)

night_share = (
    night_count / total_since * 100
    if total_since else 0
)

# =====================================================
# 7. Q4 - NIGHT/DAY AOV
# =====================================================

aov = delivered_since.groupby("day_type").agg(
    orders=("order_id", "count"),
    total_gmv=("gmv", "sum")
)

aov["AOV"] = (
    aov["total_gmv"] / aov["orders"]
)

aov.to_csv(
    OUT / "night_day_aov.csv"
)

# =====================================================
# 8. Q5 - ON-TIME DELIVERY
# =====================================================

delivered_since["delivered_minutes"] = pd.to_numeric(
    delivered_since["delivered_minutes"],
    errors="coerce"
)

delivered_since["promised_minutes"] = pd.to_numeric(
    delivered_since["promised_minutes"],
    errors="coerce"
)

delivered_since["on_time"] = (
    delivered_since["delivered_minutes"]
    <= delivered_since["promised_minutes"]
)

on_time = delivered_since.groupby("day_type").agg(
    total_orders=("order_id", "count"),
    on_time_orders=("on_time", "sum")
)

on_time["on_time_percentage"] = (
    on_time["on_time_orders"]
    / on_time["total_orders"] * 100
)

on_time.to_csv(
    OUT / "on_time_performance.csv"
)

# =====================================================
# 9. Q6 - CONTRIBUTION MARGIN
# =====================================================

# Net revenue per delivered order
delivered_since["net_revenue"] = (
    GROSS_MARGIN
    * (
        delivered_since["gmv"]
        - delivered_since["discount"]
    )
    + delivered_since["delivery_fee"]
)

# Rider cost
rider_map = dict(
    zip(
        rider_costs["hour"],
        rider_costs["rider_cost_per_order"]
    )
)

delivered_since["rider_cost"] = (
    delivered_since["hour"].map(rider_map)
)

if delivered_since["rider_cost"].isna().any():
    raise ValueError(
        "Rider cost missing for one or more order hours."
    )

# Packaging cost
delivered_since["packaging_cost"] = PACKAGING_COST

# Identify night-enabled stores
stores["night_enabled"] = (
    stores["night_enabled"]
    .astype(str)
    .str.lower()
    .map({
        "true": True,
        "false": False
    })
)

if stores["night_enabled"].isna().any():
    raise ValueError(
        "Invalid night_enabled values in stores.csv."
    )

night_stores = stores[
    stores["night_enabled"]
].copy()

night_store_ids = set(
    night_stores["store_id"]
)

# -----------------------------------------------------
# 9A. Build every store-night from launch to last date
# -----------------------------------------------------

last_date = orders["created_at_ist"].max().date()

calendar_nights = pd.date_range(
    start=LAUNCH_DATE,
    end=pd.Timestamp(last_date),
    freq="D"
).date

night_store_calendar = pd.MultiIndex.from_product(
    [
        sorted(night_store_ids),
        calendar_nights
    ],
    names=["store_id", "order_date"]
).to_frame(index=False)

# Attach city to each store
night_store_calendar = night_store_calendar.merge(
    night_stores[["store_id", "city"]],
    on="store_id",
    how="left"
)

# Count DELIVERED night orders in each store-night.
# This allocates fixed cost across the orders used
# in the delivered-order contribution-margin metric.

delivered_night_orders = delivered_since[
    (delivered_since["day_type"] == "Night")
    & (
        delivered_since["store_id"].isin(night_store_ids)
    )
].copy()

store_night_counts = (
    delivered_night_orders
    .groupby(["store_id", "order_date"])
    .size()
    .rename("delivered_night_orders")
    .reset_index()
)

night_store_calendar = night_store_calendar.merge(
    store_night_counts,
    on=["store_id", "order_date"],
    how="left"
)

night_store_calendar["delivered_night_orders"] = (
    night_store_calendar["delivered_night_orders"]
    .fillna(0)
)

# Full fixed cost applies to every night-enabled store,
# even if that store has zero delivered orders.

night_store_calendar["fixed_store_cost"] = (
    NIGHT_STORE_COST
)

# Allocate the complete store-night cost across
# delivered night orders where delivered orders exist.

night_store_calendar["cost_per_delivered_order"] = np.where(
    night_store_calendar["delivered_night_orders"] > 0,
    NIGHT_STORE_COST
    / night_store_calendar["delivered_night_orders"],
    0
)

# Store-nights with no delivered orders have no order
# to receive an allocation. Their full cost is retained
# separately and deducted in the city-level CM.

night_store_calendar["unallocated_cost"] = np.where(
    night_store_calendar["delivered_night_orders"] == 0,
    NIGHT_STORE_COST,
    0
)

night_store_calendar.to_csv(
    OUT / "night_store_cost_allocation.csv",
    index=False
)

# -----------------------------------------------------
# 9B. Attach allocated store cost to delivered orders
# -----------------------------------------------------

delivered_since["store_night_cost"] = 0.0

allocation_map = night_store_calendar.set_index(
    ["store_id", "order_date"]
)["cost_per_delivered_order"]

night_mask = (
    (delivered_since["day_type"] == "Night")
    & (
        delivered_since["store_id"].isin(night_store_ids)
    )
)

for idx in delivered_since[night_mask].index:

    key = (
        delivered_since.at[idx, "store_id"],
        delivered_since.at[idx, "order_date"]
    )

    delivered_since.at[idx, "store_night_cost"] = (
        allocation_map.get(key, 0)
    )

# Per-order margin before any residual zero-order costs
delivered_since["contribution_margin"] = (
    delivered_since["net_revenue"]
    - delivered_since["rider_cost"]
    - delivered_since["packaging_cost"]
    - delivered_since["store_night_cost"]
)

# -----------------------------------------------------
# 9C. Full fixed cost by city
# -----------------------------------------------------

city_fixed_cost = (
    night_store_calendar
    .groupby("city")["fixed_store_cost"]
    .sum()
)

city_unallocated_cost = (
    night_store_calendar
    .groupby("city")["unallocated_cost"]
    .sum()
)

# City-level contribution margin.
# Subtract the FULL fixed cost by city exactly once.
# Do not subtract allocated cost again.

city_unit = delivered_since.groupby(
    ["day_type", "city"]
).agg(
    orders=("order_id", "count"),
    revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("packaging_cost", "sum"),
    allocated_store_cost=("store_night_cost", "sum")
).reset_index()

city_unit["full_night_store_fixed_cost"] = np.where(
    city_unit["day_type"] == "Night",
    city_unit["city"].map(city_fixed_cost).fillna(0),
    0
)

city_unit["unallocated_zero_order_cost"] = np.where(
    city_unit["day_type"] == "Night",
    city_unit["city"].map(city_unallocated_cost).fillna(0),
    0
)

# Full fixed cost is deducted, not just allocated cost.
city_unit["contribution"] = (
    city_unit["revenue"]
    - city_unit["rider_cost"]
    - city_unit["packaging_cost"]
    - city_unit["full_night_store_fixed_cost"]
)

city_unit["contribution_per_order"] = (
    city_unit["contribution"]
    / city_unit["orders"]
)

city_unit.to_csv(
    OUT / "contribution_margin_by_city.csv",
    index=False
)

# -----------------------------------------------------
# 9D. Overall night/day contribution margin
# -----------------------------------------------------

total_fixed_cost = (
    night_store_calendar["fixed_store_cost"].sum()
)

zero_order_store_nights = int(
    (
        night_store_calendar["delivered_night_orders"] == 0
    ).sum()
)

unallocated_zero_order_cost = (
    night_store_calendar["unallocated_cost"].sum()
)

day_night_cm = delivered_since.groupby(
    "day_type"
).agg(
    orders=("order_id", "count"),
    revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("packaging_cost", "sum")
)

day_night_cm["full_night_store_fixed_cost"] = 0.0

if "Night" in day_night_cm.index:
    day_night_cm.loc[
        "Night",
        "full_night_store_fixed_cost"
    ] = total_fixed_cost

day_night_cm["contribution"] = (
    day_night_cm["revenue"]
    - day_night_cm["rider_cost"]
    - day_night_cm["packaging_cost"]
    - day_night_cm["full_night_store_fixed_cost"]
)

day_night_cm["contribution_per_order"] = (
    day_night_cm["contribution"]
    / day_night_cm["orders"]
)

day_night_cm.to_csv(
    OUT / "contribution_margin_day_night.csv"
)

# -----------------------------------------------------
# 9E. Hourly unit economics
# -----------------------------------------------------

delivered_since["hour_band"] = pd.cut(
    delivered_since["hour"],
    bins=[-1, 3, 5, 21, 23],
    labels=[
        "00-03 Night",
        "04-05 Early Morning",
        "06-21 Day",
        "22-23 Late Night"
    ]
)

# Group by hour only to avoid artificial
# hour/hour-band combinations.

hour_economics = delivered_since.groupby(
    "hour",
    observed=True
).agg(
    orders=("order_id", "count"),
    revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("packaging_cost", "sum"),
    allocated_store_cost=("store_night_cost", "sum"),
    contribution_before_residual=("contribution_margin", "sum")
).reset_index()

hour_economics["day_type"] = np.where(
    hour_economics["hour"].between(0, 3),
    "Night",
    "Day"
)

hour_economics["hour_band"] = pd.cut(
    hour_economics["hour"],
    bins=[-1, 3, 5, 21, 23],
    labels=[
        "00-03 Night",
        "04-05 Early Morning",
        "06-21 Day",
        "22-23 Late Night"
    ]
)

hour_economics["contribution_per_order"] = (
    hour_economics["contribution_before_residual"]
    / hour_economics["orders"]
)

hour_economics.to_csv(
    OUT / "contribution_margin_by_hour.csv",
    index=False
)

# -----------------------------------------------------
# 9F. Q7 - City with lowest night CM per order
# -----------------------------------------------------

night_city_cm = city_unit[
    city_unit["day_type"] == "Night"
].copy()

night_city_cm = night_city_cm.sort_values(
    "contribution_per_order",
    ascending=True
)

worst_night_city = (
    night_city_cm.iloc[0]["city"]
    if len(night_city_cm) else None
)

# =====================================================
# 10. Q8 - NIGHT REPEAT RATE
# =====================================================

night_orders = delivered_since[
    delivered_since["day_type"] == "Night"
].copy()

night_customer_orders = (
    night_orders.groupby("customer_id").size()
)

night_customers = len(night_customer_orders)

repeat_customers = int(
    (night_customer_orders >= 2).sum()
)

night_repeat_rate = (
    repeat_customers / night_customers * 100
    if night_customers else 0
)

# =====================================================
# 11. Q9 - REFUND RATE
# =====================================================

refund_summary = (
    refund_linked_since
    .groupby("day_type_original")["refund_gmv"]
    .sum()
    .rename("refunded_gmv")
)

delivered_gmv_by_day = (
    delivered_since
    .groupby("day_type")["gmv"]
    .sum()
    .rename("delivered_gmv")
)

refund_rate = pd.concat(
    [
        delivered_gmv_by_day,
        refund_summary
    ],
    axis=1
).fillna(0)

refund_rate["refund_rate_percentage"] = np.where(
    refund_rate["delivered_gmv"] > 0,
    refund_rate["refunded_gmv"]
    / refund_rate["delivered_gmv"] * 100,
    0
)

refund_rate.to_csv(
    OUT / "refund_rate_by_day_type.csv"
)

# =====================================================
# 12. Q10 - DUPLICATE ROWS REMOVED
# =====================================================

with open(OUT / "cleaning_summary.json", "r") as f:
    cleaning_summary = json.load(f)

q10_exact = int(
    cleaning_summary["exact_duplicate_rows_removed"]
)

q10_order_id = int(
    cleaning_summary["repeated_order_id_rows_removed"]
)

q10_total = q10_exact + q10_order_id

# =====================================================
# 13. Q11 - RAW UTC TIMESTAMP ROWS
# =====================================================

raw = pd.read_csv(BASE / "orders.csv")

q11_utc_rows = int(
    raw["source_system"]
    .astype(str)
    .str.lower()
    .eq("legacy_pos")
    .sum()
)

# =====================================================
# 14. Q12 - EXPERIMENT ANALYSIS
# =====================================================

experiment["assigned_at"] = pd.to_datetime(
    experiment["assigned_at"],
    errors="coerce"
)

user_orders = delivered_since.groupby(
    "customer_id"
).agg(
    total_orders=("order_id", "count"),
    night_orders=(
        "day_type",
        lambda x: (x == "Night").sum()
    ),
    total_gmv=("gmv", "sum"),
    night_gmv=(
        "gmv",
        lambda x: x[
            delivered_since.loc[x.index, "day_type"] == "Night"
        ].sum()
    ),
    total_margin=("contribution_margin", "sum")
).reset_index()

experiment_data = experiment.merge(
    user_orders,
    on="customer_id",
    how="left"
)

metric_cols = [
    "total_orders",
    "night_orders",
    "total_gmv",
    "night_gmv",
    "total_margin"
]

experiment_data[metric_cols] = (
    experiment_data[metric_cols].fillna(0)
)

experiment_data["converted"] = (
    experiment_data["total_orders"] > 0
).astype(int)

experiment_data["night_converted"] = (
    experiment_data["night_orders"] > 0
).astype(int)

experiment_summary = experiment_data.groupby(
    "experiment_group"
).agg(
    assigned_users=("customer_id", "nunique"),
    converted_users=("converted", "sum"),
    conversion_rate=("converted", "mean"),
    night_converted_users=("night_converted", "sum"),
    night_conversion_rate=("night_converted", "mean"),
    total_orders=("total_orders", "sum"),
    avg_orders_per_user=("total_orders", "mean"),
    night_orders=("night_orders", "sum"),
    avg_night_orders_per_user=("night_orders", "mean"),
    total_gmv=("total_gmv", "sum"),
    avg_gmv_per_user=("total_gmv", "mean"),
    avg_night_gmv_per_user=("night_gmv", "mean"),
    avg_margin_per_user=("total_margin", "mean")
).reset_index()

experiment_summary.to_csv(
    OUT / "experiment_summary.csv",
    index=False
)

# Percentage lift
exp_lookup = experiment_summary.set_index(
    "experiment_group"
)

required_groups = {"control", "free_delivery"}

if not required_groups.issubset(set(exp_lookup.index)):
    raise ValueError(
        "Experiment groups must contain control and free_delivery."
    )

control_mean = exp_lookup.loc[
    "control",
    "avg_night_orders_per_user"
]

treatment_mean = exp_lookup.loc[
    "free_delivery",
    "avg_night_orders_per_user"
]

night_order_lift = (
    (treatment_mean - control_mean)
    / control_mean * 100
    if control_mean else np.nan
)

# Welch t-test and approximate confidence interval
significance = {}

try:
    from scipy.stats import ttest_ind

    control_values = experiment_data.loc[
        experiment_data["experiment_group"] == "control",
        "night_orders"
    ].to_numpy()

    treatment_values = experiment_data.loc[
        experiment_data["experiment_group"] == "free_delivery",
        "night_orders"
    ].to_numpy()

    test = ttest_ind(
        treatment_values,
        control_values,
        equal_var=False
    )

    se = np.sqrt(
        treatment_values.var(ddof=1) / len(treatment_values)
        + control_values.var(ddof=1) / len(control_values)
    )

    difference = (
        treatment_values.mean()
        - control_values.mean()
    )

    significance = {
        "welch_t_statistic": float(test.statistic),
        "p_value": float(test.pvalue),
        "mean_difference": float(difference),
        "approx_95_ci_lower": float(difference - 1.96 * se),
        "approx_95_ci_upper": float(difference + 1.96 * se)
    }

except ImportError:

    significance = {
        "note": "SciPy not installed; significance test not calculated."
    }

# =====================================================
# 15. BONUS - NIGHT CUSTOMER DAY BEHAVIOUR
# =====================================================

night_customer_ids = set(
    night_orders["customer_id"]
)

night_user_day_orders = delivered_since[
    delivered_since["customer_id"].isin(night_customer_ids)
    & (delivered_since["day_type"] == "Day")
]

bonus_day_behavior = pd.DataFrame({
    "metric": [
        "Unique night customers",
        "Day orders by night customers",
        "Night orders by night customers"
    ],
    "value": [
        len(night_customer_ids),
        len(night_user_day_orders),
        len(night_orders)
    ]
})

bonus_day_behavior.to_csv(
    OUT / "night_customer_day_behavior.csv",
    index=False
)

# =====================================================
# 16. SAVE ALL ANSWERS
# =====================================================

answers = {
    "Q1_delivered_orders_all_period": int(q1),
    "Q1_delivered_orders_since_launch": int(q1_since),

    "Q2_net_gmv_by_city_since_launch": {
        str(city): round(float(value), 2)
        for city, value in city_summary["net_gmv"].items()
    },

    "Q3_night_order_share_percentage": round(
        float(night_share), 2
    ),
    "Q3_night_orders": int(night_count),
    "Q3_total_delivered_orders_since_launch": int(total_since),

    "Q4_night_day_aov": {
        str(index): round(float(value), 2)
        for index, value in aov["AOV"].items()
    },

    "Q5_on_time_percentage": {
        str(index): round(float(value), 2)
        for index, value in on_time["on_time_percentage"].items()
    },

    "Q6_contribution_margin_day_night_file":
        "contribution_margin_day_night.csv",

    "Q6_contribution_margin_by_city_file":
        "contribution_margin_by_city.csv",

    "Q6_contribution_margin_by_hour_file":
        "contribution_margin_by_hour.csv",

    "Q6_total_night_store_fixed_cost": round(
        float(total_fixed_cost), 2
    ),

    "Q6_zero_order_store_nights": int(
        zero_order_store_nights
    ),

    "Q6_unallocated_zero_order_store_cost": round(
        float(unallocated_zero_order_cost), 2
    ),

    "Q7_city_with_lowest_night_contribution_per_order":
        str(worst_night_city),

    "Q8_night_repeat_rate_percentage": round(
        float(night_repeat_rate), 2
    ),

    "Q8_night_customers": int(night_customers),
    "Q8_repeat_night_customers": int(repeat_customers),

    "Q9_refund_rate_file":
        "refund_rate_by_day_type.csv",

    "Q10_exact_duplicate_rows_removed": int(q10_exact),
    "Q10_repeated_order_id_rows_removed": int(q10_order_id),
    "Q10_total_duplicate_rows_removed": int(q10_total),

    "Q11_raw_utc_timestamp_rows": int(q11_utc_rows),

    "Q12_experiment_night_order_lift_percentage": (
        round(float(night_order_lift), 2)
        if pd.notna(night_order_lift) else None
    ),

    "Q12_significance_test": significance,

    "unmatched_refund_rows": int(len(unmatched_refunds))
}

with open(OUT / "analysis_answers.json", "w") as f:
    json.dump(
        answers,
        f,
        indent=4,
        default=str
    )

# =====================================================
# 17. DISPLAY RESULTS
# =====================================================

print("\n======================================")
print("ZIPPTO NIGHT OWL - ANALYSIS RESULTS")
print("======================================")

print("\nQ1 - DELIVERED ORDERS")
print("All period:", q1)
print("Since launch:", q1_since)

print("\nQ2 - NET GMV BY CITY")
print(city_summary.to_string())

print("\nQ3 - NIGHT ORDER SHARE")
print("Night orders:", night_count)
print("Total:", total_since)
print("Night share:", round(night_share, 2), "%")

print("\nQ4 - NIGHT/DAY AOV")
print(aov.to_string())

print("\nQ5 - ON-TIME DELIVERY")
print(on_time.to_string())

print("\nQ6 - CONTRIBUTION MARGIN: DAY VS NIGHT")
print(day_night_cm.to_string())

print("\nQ6 - CONTRIBUTION MARGIN BY CITY")
print(city_unit.to_string(index=False))

print("\nQ6 - CONTRIBUTION MARGIN BY HOUR")
print(hour_economics.to_string(index=False))

print("\nTotal night-store fixed cost:",
      round(total_fixed_cost, 2))

print("Zero-delivered-order store-nights:",
      zero_order_store_nights)

print("Unallocated zero-order store cost:",
      round(unallocated_zero_order_cost, 2))

print("\nQ7 - CITY WITH LOWEST NIGHT CM PER ORDER")
print(worst_night_city)

print("\nQ8 - NIGHT REPEAT RATE")
print("Night customers:", night_customers)
print("Repeat customers:", repeat_customers)
print("Repeat rate:", round(night_repeat_rate, 2), "%")

print("\nQ9 - REFUND RATE")
print(refund_rate.to_string())

print("\nQ10 - DUPLICATES REMOVED")
print("Exact duplicates:", q10_exact)
print("Repeated order IDs:", q10_order_id)
print("Total removed:", q10_total)

print("\nQ11 - RAW UTC TIMESTAMP ROWS")
print(q11_utc_rows)

print("\nQ12 - EXPERIMENT SUMMARY")
print(experiment_summary.to_string(index=False))

print("\nNight order lift:",
      round(float(night_order_lift), 2), "%")

print("Significance:", significance)

print("\nUnmatched refunds:", len(unmatched_refunds))

print("\n======================================")
print("ANALYSIS COMPLETED")
print("Check outputs/analysis_answers.json")
print("======================================")
