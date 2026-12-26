
import pandas as pd
import numpy as np
import json
from pathlib import Path

# =====================================================
# 1. SETTINGS
# =====================================================

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"
OUT.mkdir(exist_ok=True)

LAUNCH = pd.Timestamp("2026-09-28")

# =====================================================
# 2. LOAD DATA
# =====================================================

customers = pd.read_csv(BASE / "customers.csv")
experiment = pd.read_csv(BASE / "experiment_assignment.csv")

delivered = pd.read_csv(
    OUT / "cleaned_delivered_orders.csv"
)

# =====================================================
# 3. PREPARE CUSTOMER AND EXPERIMENT DATA
# =====================================================

customers["signup_date"] = pd.to_datetime(
    customers["signup_date"],
    errors="coerce"
).dt.normalize()

experiment["assigned_at"] = pd.to_datetime(
    experiment["assigned_at"],
    errors="coerce"
)

experiment["assigned_date"] = (
    experiment["assigned_at"].dt.normalize()
)

experiment["experiment_group"] = (
    experiment["experiment_group"]
    .astype(str)
    .str.strip()
    .str.lower()
)

# Merge customer attributes with experiment groups
experiment_users = experiment.merge(
    customers[["customer_id", "city", "signup_date"]],
    on="customer_id",
    how="left",
    validate="one_to_one"
)

experiment_users["signup_tenure_days"] = (
    experiment_users["assigned_date"]
    - experiment_users["signup_date"]
).dt.days

# =====================================================
# 4. RANDOMIZATION BALANCE - GROUP COUNTS
# =====================================================

group_counts = (
    experiment_users.groupby("experiment_group")
    .agg(
        assigned_users=("customer_id", "nunique"),
        missing_city=("city", lambda x: x.isna().sum()),
        missing_signup_date=(
            "signup_date",
            lambda x: x.isna().sum()
        ),
        avg_signup_tenure_days=(
            "signup_tenure_days",
            "mean"
        ),
        median_signup_tenure_days=(
            "signup_tenure_days",
            "median"
        )
    )
    .reset_index()
)

group_counts.to_csv(
    OUT / "experiment_group_balance.csv",
    index=False
)

# =====================================================
# 5. CITY BALANCE
# =====================================================

city_balance = pd.crosstab(
    experiment_users["city"],
    experiment_users["experiment_group"]
)

city_balance.to_csv(
    OUT / "experiment_balance_by_city.csv"
)

city_p_value = None
city_chi2 = None

try:
    from scipy.stats import chi2_contingency

    valid_city_table = city_balance.loc[
        city_balance.sum(axis=1) > 0,
        city_balance.sum(axis=0) > 0
    ]

    if (
        valid_city_table.shape[0] >= 2
        and valid_city_table.shape[1] >= 2
    ):
        city_test = chi2_contingency(
            valid_city_table
        )

        city_chi2 = float(city_test.statistic)
        city_p_value = float(city_test.pvalue)

except ImportError:
    pass

# =====================================================
# 6. SIGNUP TENURE BALANCE
# =====================================================

signup_summary = (
    experiment_users.groupby("experiment_group")
    ["signup_tenure_days"]
    .agg(
        ["count", "mean", "median", "std"]
    )
)

signup_summary.to_csv(
    OUT / "experiment_signup_tenure_balance.csv"
)

tenure_test = {}

try:
    from scipy.stats import ttest_ind

    control_tenure = experiment_users.loc[
        experiment_users["experiment_group"] == "control",
        "signup_tenure_days"
    ].dropna()

    free_tenure = experiment_users.loc[
        experiment_users["experiment_group"] == "free_delivery",
        "signup_tenure_days"
    ].dropna()

    test = ttest_ind(
        free_tenure,
        control_tenure,
        equal_var=False
    )

    tenure_difference = (
        free_tenure.mean() - control_tenure.mean()
    )

    tenure_test = {
        "control_mean_signup_tenure_days": float(
            control_tenure.mean()
        ),
        "free_delivery_mean_signup_tenure_days": float(
            free_tenure.mean()
        ),
        "mean_difference_days": float(
            tenure_difference
        ),
        "welch_t_statistic": float(test.statistic),
        "p_value": float(test.pvalue)
    }

except ImportError:
    tenure_test = {
        "note": "SciPy not installed."
    }

# =====================================================
# 7. PREPARE DELIVERED ORDERS
# =====================================================

delivered["created_at_ist"] = pd.to_datetime(
    delivered["created_at_ist"],
    utc=True
).dt.tz_convert("Asia/Kolkata")

delivered["created_date"] = (
    delivered["created_at_ist"].dt.date
)

delivered["hour"] = (
    delivered["created_at_ist"].dt.hour
)

delivered["day_type"] = np.where(
    delivered["hour"].between(0, 3),
    "Night",
    "Day"
)

# Only night orders since launch
night_orders = delivered[
    (delivered["day_type"] == "Night")
    & (
        delivered["created_at_ist"]
        >= pd.Timestamp(LAUNCH, tz="Asia/Kolkata")
    )
].copy()

# Attach assignment group and assignment date
night_orders = night_orders.merge(
    experiment_users[
        [
            "customer_id",
            "experiment_group",
            "assigned_date"
        ]
    ],
    on="customer_id",
    how="inner",
    validate="many_to_one"
)

# Exclude orders placed before a customer's assignment date
night_orders = night_orders[
    night_orders["created_date"]
    >= night_orders["assigned_date"].dt.date
].copy()

# =====================================================
# 8. WEEKLY NIGHT ORDER ANALYSIS
# =====================================================

last_order_date = night_orders["created_at_ist"].max()

if pd.isna(last_order_date):
    raise ValueError(
        "No night orders found since launch."
    )

last_date = last_order_date.date()

last_week = (
    (last_date - LAUNCH.date()).days // 7
) + 1

weeks = pd.DataFrame({
    "week_number": range(1, last_week + 1)
})

weeks["week_start"] = weeks["week_number"].apply(
    lambda x: (
        LAUNCH + pd.Timedelta(days=(x - 1) * 7)
    ).date()
)

weeks["week_end_exclusive"] = weeks["week_number"].apply(
    lambda x: (
        LAUNCH + pd.Timedelta(days=x * 7)
    ).date()
)

# Assign each night order to a launch-relative week
night_orders["week_number"] = (
    (
        (
            night_orders["created_at_ist"]
            - pd.Timestamp(LAUNCH, tz="Asia/Kolkata")
        ).dt.days
    ) // 7
) + 1

weekly_order_counts = (
    night_orders.groupby(
        ["customer_id", "experiment_group", "week_number"]
    )
    .size()
    .rename("night_orders")
    .reset_index()
)

# Create customer-week grid.
# Every assigned user contributes to the denominator
# in every week in which they have been assigned.

experiment_users["join_key"] = 1
weeks["join_key"] = 1

user_week = experiment_users.merge(
    weeks,
    on="join_key",
    how="inner"
)

user_week = user_week[
    user_week["assigned_date"].notna()
    & (
        user_week["assigned_date"].dt.date
        < user_week["week_end_exclusive"]
    )
].copy()

user_week = user_week.merge(
    weekly_order_counts,
    on=[
        "customer_id",
        "experiment_group",
        "week_number"
    ],
    how="left"
)

user_week["night_orders"] = (
    user_week["night_orders"].fillna(0)
)

# Weekly summary
weekly_summary = (
    user_week.groupby(
        [
            "week_number",
            "week_start",
            "week_end_exclusive",
            "experiment_group"
        ]
    )
    .agg(
        assigned_users=("customer_id", "nunique"),
        night_orders=("night_orders", "sum"),
        avg_night_orders_per_user=(
            "night_orders", "mean"
        )
    )
    .reset_index()
)

weekly_summary.to_csv(
    OUT / "weekly_night_experiment_trend.csv",
    index=False
)

# =====================================================
# 9. WEEKLY TREATMENT LIFT
# =====================================================

weekly_pivot = weekly_summary.pivot(
    index="week_number",
    columns="experiment_group",
    values="avg_night_orders_per_user"
).reset_index()

weekly_pivot = weekly_pivot.merge(
    weeks[
        [
            "week_number",
            "week_start",
            "week_end_exclusive"
        ]
    ],
    on="week_number",
    how="left"
)

if {"control", "free_delivery"}.issubset(
    weekly_pivot.columns
):

    weekly_pivot["absolute_difference"] = (
        weekly_pivot["free_delivery"]
        - weekly_pivot["control"]
    )

    weekly_pivot["lift_percentage"] = np.where(
        weekly_pivot["control"] > 0,
        (
            weekly_pivot["absolute_difference"]
            / weekly_pivot["control"]
        ) * 100,
        np.nan
    )

weekly_pivot.to_csv(
    OUT / "weekly_night_experiment_lift.csv",
    index=False
)

# =====================================================
# 10. EARLY VS LATER PERIOD COMPARISON
# =====================================================

early_late = {}

if {"control", "free_delivery"}.issubset(
    set(weekly_summary["experiment_group"])
):

    # First four weeks versus week five onward
    weekly_summary["period"] = np.where(
        weekly_summary["week_number"] <= 4,
        "First 4 weeks",
        "Week 5 onward"
    )

    period_summary = (
        weekly_summary.groupby(
            ["period", "experiment_group"]
        )
        .agg(
            assigned_user_weeks=(
                "assigned_users", "sum"
            ),
            night_orders=("night_orders", "sum")
        )
        .reset_index()
    )

    period_summary["avg_night_orders_per_user_week"] = (
        period_summary["night_orders"]
        / period_summary["assigned_user_weeks"]
    )

    period_pivot = period_summary.pivot(
        index="period",
        columns="experiment_group",
        values="avg_night_orders_per_user_week"
    )

    if {"control", "free_delivery"}.issubset(
        period_pivot.columns
    ):

        period_pivot["lift_percentage"] = (
            (
                period_pivot["free_delivery"]
                - period_pivot["control"]
            )
            / period_pivot["control"]
        ) * 100

    period_pivot.to_csv(
        OUT / "experiment_early_late_comparison.csv"
    )

    early_late = {
        str(index): {
            str(column): float(value)
            for column, value in row.items()
            if pd.notna(value)
        }
        for index, row in period_pivot.iterrows()
    }

# =====================================================
# 11. SAVE DEEP-DIVE RESULTS
# =====================================================

results = {
    "experiment_group_counts": {
        str(row["experiment_group"]): int(
            row["assigned_users"]
        )
        for _, row in group_counts.iterrows()
    },

    "city_balance_chi_square": city_chi2,
    "city_balance_p_value": city_p_value,

    "signup_tenure_balance": tenure_test,

    "weekly_trend_file":
        "weekly_night_experiment_trend.csv",

    "weekly_lift_file":
        "weekly_night_experiment_lift.csv",

    "early_late_comparison_file":
        "experiment_early_late_comparison.csv",

    "early_late_comparison": early_late,

    "customers_missing_city": int(
        experiment_users["city"].isna().sum()
    ),

    "customers_missing_signup_date": int(
        experiment_users["signup_date"].isna().sum()
    ),

    "night_orders_used": int(len(night_orders))
}

with open(
    OUT / "experiment_deep_dive.json",
    "w"
) as f:
    json.dump(
        results,
        f,
        indent=4,
        default=str
    )

# =====================================================
# 12. DISPLAY RESULTS
# =====================================================

print("\n======================================")
print("EXPERIMENT BALANCE AND NOVELTY ANALYSIS")
print("======================================")

print("\n1. EXPERIMENT GROUP COUNTS")
print(group_counts.to_string(index=False))

print("\n2. CITY BALANCE")
print(city_balance.to_string())

print("City chi-square statistic:", city_chi2)
print("City balance p-value:", city_p_value)

print("\n3. SIGNUP TENURE BALANCE")
print(signup_summary.to_string())
print("Signup tenure test:", tenure_test)

print("\n4. WEEKLY NIGHT ORDER TREND")
print(weekly_summary.to_string(index=False))

print("\n5. WEEKLY NIGHT ORDER LIFT")
print(weekly_pivot.to_string(index=False))

print("\n6. FIRST FOUR WEEKS VS LATER WEEKS")
print(json.dumps(early_late, indent=4))

print("\n======================================")
print("DEEP-DIVE ANALYSIS COMPLETED")
print("Check outputs/experiment_deep_dive.json")
print("======================================")
