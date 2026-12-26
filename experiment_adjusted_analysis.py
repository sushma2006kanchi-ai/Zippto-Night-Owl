
import pandas as pd
import numpy as np
import json
import warnings
from pathlib import Path

import statsmodels.api as sm
import patsy

from scipy.stats import norm, chi2

warnings.filterwarnings("ignore")

# =====================================================
# 1. SETTINGS
# =====================================================

BASE = Path(__file__).resolve().parent
OUT = BASE / "outputs"
OUT.mkdir(exist_ok=True)

LAUNCH_DATE = pd.Timestamp("2026-09-28")
LAUNCH_IST = pd.Timestamp(
    "2026-09-28",
    tz="Asia/Kolkata"
)

# =====================================================
# 2. LOAD DATA
# =====================================================

customers = pd.read_csv(BASE / "customers.csv")

experiment = pd.read_csv(
    BASE / "experiment_assignment.csv"
)

delivered = pd.read_csv(
    OUT / "cleaned_delivered_orders.csv"
)

print("Datasets loaded successfully.")

# =====================================================
# 3. PREPARE CUSTOMER DATA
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

if experiment["customer_id"].duplicated().any():
    raise ValueError(
        "Duplicate customer IDs in experiment assignment."
    )

if customers["customer_id"].duplicated().any():
    raise ValueError(
        "Duplicate customer IDs in customers.csv."
    )

if experiment["assigned_date"].isna().any():
    raise ValueError(
        "Missing experiment assignment dates."
    )

valid_groups = {"control", "free_delivery"}

if not set(experiment["experiment_group"]).issubset(
    valid_groups
):
    raise ValueError(
        "Unexpected experiment group names."
    )

users = experiment.merge(
    customers[
        ["customer_id", "city", "signup_date"]
    ],
    on="customer_id",
    how="left",
    validate="one_to_one"
)

if users["city"].isna().any():
    raise ValueError("Missing customer city.")

if users["signup_date"].isna().any():
    raise ValueError("Missing customer signup date.")

users["city"] = users["city"].astype(str)

users["signup_tenure_days"] = (
    users["assigned_date"] - users["signup_date"]
).dt.days

if (users["signup_tenure_days"] < 0).any():
    raise ValueError(
        "Signup date occurs after assignment date."
    )

users["signup_tenure_30"] = (
    users["signup_tenure_days"]
    - users["signup_tenure_days"].mean()
) / 30

users["treatment"] = (
    users["experiment_group"] == "free_delivery"
).astype(int)

print("Assigned customers:", len(users))
print(
    users["experiment_group"].value_counts().to_string()
)

# =====================================================
# 4. PREPARE DELIVERED NIGHT ORDERS
# =====================================================

delivered["created_at_ist"] = pd.to_datetime(
    delivered["created_at_ist"],
    errors="coerce",
    utc=True
).dt.tz_convert("Asia/Kolkata")

delivered = delivered[
    delivered["created_at_ist"].notna()
].copy()

delivered["order_date"] = (
    delivered["created_at_ist"].dt.date
)

delivered["hour"] = (
    delivered["created_at_ist"].dt.hour
)

night_orders = delivered[
    (delivered["hour"] >= 0)
    & (delivered["hour"] < 4)
    & (
        delivered["created_at_ist"] >= LAUNCH_IST
    )
].copy()

night_orders = night_orders.merge(
    users[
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

night_orders = night_orders[
    night_orders["order_date"]
    >= night_orders["assigned_date"].dt.date
].copy()

print(
    "Eligible delivered night orders:",
    len(night_orders)
)

if night_orders.empty:
    raise ValueError("No eligible night orders found.")

# =====================================================
# 5. CREATE WEEKLY PERIODS
# =====================================================

last_order_date = max(
    night_orders["order_date"]
)

last_week = (
    (last_order_date - LAUNCH_DATE.date()).days // 7
) + 1

weeks = pd.DataFrame({
    "week_number": range(1, last_week + 1)
})

weeks["week_start"] = weeks["week_number"].apply(
    lambda x: (
        LAUNCH_DATE
        + pd.Timedelta(days=(x - 1) * 7)
    ).date()
)

weeks["week_end_exclusive"] = weeks["week_number"].apply(
    lambda x: (
        LAUNCH_DATE
        + pd.Timedelta(days=x * 7)
    ).date()
)

# =====================================================
# 6. COUNT NIGHT ORDERS PER CUSTOMER PER WEEK
# =====================================================

night_orders["week_number"] = (
    (
        (
            night_orders["created_at_ist"]
            - LAUNCH_IST
        ).dt.days
    ) // 7
) + 1

weekly_counts = (
    night_orders.groupby(
        ["customer_id", "week_number"]
    )
    .size()
    .rename("night_orders")
    .reset_index()
)

# =====================================================
# 7. CREATE CUSTOMER-WEEK PANEL
# =====================================================

users["_key"] = 1
weeks["_key"] = 1

panel = users.merge(
    weeks,
    on="_key",
    how="inner"
)

panel = panel[
    panel["assigned_date"].dt.date
    < panel["week_end_exclusive"]
].copy()

panel = panel.merge(
    weekly_counts,
    on=["customer_id", "week_number"],
    how="left",
    validate="one_to_one"
)

panel["night_orders"] = (
    panel["night_orders"]
    .fillna(0)
    .astype(int)
)

panel["period"] = np.where(
    panel["week_number"] <= 4,
    "First 4 weeks",
    "Week 5 onward"
)

print("\nCustomer-week panel created.")
print("Panel rows:", len(panel))
print(
    "Unique customers:",
    panel["customer_id"].nunique()
)

# =====================================================
# 8. BUILD DESIGN MATRIX EXPLICITLY
# =====================================================

# Keep category levels fixed so that prediction rows
# use exactly the same columns as the fitted model.

week_levels = sorted(
    panel["week_number"].unique().tolist()
)

city_levels = sorted(
    panel["city"].unique().tolist()
)

panel["week_number"] = pd.Categorical(
    panel["week_number"],
    categories=week_levels
)

panel["city"] = pd.Categorical(
    panel["city"],
    categories=city_levels
)

formula = (
    "night_orders ~ treatment * C(week_number)"
    " + C(city)"
    " + signup_tenure_30"
)

y, X = patsy.dmatrices(
    formula,
    data=panel,
    return_type="dataframe"
)

# Retain design information for later predictions
design_info = X.design_info

# =====================================================
# 9. FIT POISSON GEE MODEL
# =====================================================

gee_model = sm.GEE(
    endog=y.iloc[:, 0],
    exog=X,
    groups=panel["customer_id"],
    family=sm.families.Poisson(),
    cov_struct=sm.cov_struct.Exchangeable()
)

result = gee_model.fit(
    maxiter=100,
    cov_type="robust"
)

print("\nAdjusted GEE model completed.")

with open(
    OUT / "adjusted_experiment_model_summary.txt",
    "w",
    encoding="utf-8"
) as f:
    f.write(result.summary().as_text())

# =====================================================
# 10. WEEK-SPECIFIC TREATMENT EFFECTS
# =====================================================

params = result.params.to_numpy()

covariance = result.cov_params().to_numpy()

city_reference = users["city"].mode().iloc[0]

weekly_effects = []
weekly_contrasts = []

for week in week_levels:

    prediction_data = pd.DataFrame({
        "treatment": [0, 1],
        "week_number": pd.Categorical(
            [week, week],
            categories=week_levels
        ),
        "city": pd.Categorical(
            [city_reference, city_reference],
            categories=city_levels
        ),
        "signup_tenure_30": [0.0, 0.0]
    })

    design = patsy.build_design_matrices(
        [design_info],
        prediction_data,
        return_type="dataframe"
    )[0]

    design = np.asarray(design)

    # Difference between treatment and control
    contrast = design[1] - design[0]

    weekly_contrasts.append(contrast)

    log_rate_ratio = float(
        contrast @ params
    )

    variance = float(
        contrast @ covariance @ contrast.T
    )

    standard_error = np.sqrt(
        max(variance, 0)
    )

    z_value = (
        log_rate_ratio / standard_error
        if standard_error > 0
        else np.nan
    )

    p_value = (
        2 * norm.sf(abs(z_value))
        if np.isfinite(z_value)
        else np.nan
    )

    lower_log = (
        log_rate_ratio - 1.96 * standard_error
    )

    upper_log = (
        log_rate_ratio + 1.96 * standard_error
    )

    rate_ratio = np.exp(log_rate_ratio)

    weekly_effects.append({
        "week_number": int(week),
        "adjusted_rate_ratio": float(rate_ratio),
        "adjusted_lift_percentage": float(
            (rate_ratio - 1) * 100
        ),
        "ci_lower_lift_percentage": float(
            (np.exp(lower_log) - 1) * 100
        ),
        "ci_upper_lift_percentage": float(
            (np.exp(upper_log) - 1) * 100
        ),
        "p_value": (
            float(p_value)
            if np.isfinite(p_value)
            else None
        )
    })

weekly_effects_df = pd.DataFrame(
    weekly_effects
)

weekly_effects_df.to_csv(
    OUT / "adjusted_weekly_experiment_effects.csv",
    index=False
)

# =====================================================
# 11. TEST TREATMENT EFFECT VARIATION BY WEEK
# =====================================================

parameter_names = list(X.columns)

interaction_indices = [
    i
    for i, name in enumerate(parameter_names)
    if (
        "treatment" in name
        and "C(week_number)" in name
    )
]

if interaction_indices:

    interaction_beta = params[
        interaction_indices
    ]

    interaction_cov = covariance[
        np.ix_(
            interaction_indices,
            interaction_indices
        )
    ]

    wald_statistic = float(
        interaction_beta.T
        @ np.linalg.pinv(interaction_cov)
        @ interaction_beta
    )

    interaction_df = len(interaction_indices)

    interaction_p_value = float(
        chi2.sf(
            wald_statistic,
            interaction_df
        )
    )

else:
    wald_statistic = None
    interaction_df = 0
    interaction_p_value = None

# =====================================================
# 12. COMPARE EARLY AND LATER WEEKS
# =====================================================

contrasts = np.vstack(
    weekly_contrasts
)

early_indices = [
    i for i, week in enumerate(week_levels)
    if week <= 4
]

late_indices = [
    i for i, week in enumerate(week_levels)
    if week > 4
]

if not early_indices or not late_indices:
    raise ValueError(
        "Need both early and later weeks for comparison."
    )

early_contrast = contrasts[
    early_indices
].mean(axis=0)

late_contrast = contrasts[
    late_indices
].mean(axis=0)


def calculate_contrast(contrast):

    estimate = float(
        contrast @ params
    )

    variance = float(
        contrast @ covariance @ contrast.T
    )

    se = np.sqrt(
        max(variance, 0)
    )

    z = (
        estimate / se
        if se > 0
        else np.nan
    )

    p = (
        2 * norm.sf(abs(z))
        if np.isfinite(z)
        else np.nan
    )

    return {
        "log_rate_ratio": estimate,
        "rate_ratio": float(np.exp(estimate)),
        "lift_percentage": float(
            (np.exp(estimate) - 1) * 100
        ),
        "ci_lower_lift_percentage": float(
            (np.exp(estimate - 1.96 * se) - 1) * 100
        ),
        "ci_upper_lift_percentage": float(
            (np.exp(estimate + 1.96 * se) - 1) * 100
        ),
        "p_value": (
            float(p)
            if np.isfinite(p)
            else None
        )
    }


early_result = calculate_contrast(
    early_contrast
)

late_result = calculate_contrast(
    late_contrast
)

# Later treatment effect minus early treatment effect
period_difference_contrast = (
    late_contrast - early_contrast
)

period_difference = calculate_contrast(
    period_difference_contrast
)

# =====================================================
# 13. SAVE RESULTS
# =====================================================

final_results = {
    "model": "Poisson GEE with exchangeable correlation",
    "standard_errors": "Robust",
    "customer_level_clustering": True,
    "adjusted_for": [
        "City",
        "Signup tenure"
    ],
    "customers": int(
        users["customer_id"].nunique()
    ),
    "customer_week_observations": int(
        len(panel)
    ),
    "eligible_night_orders": int(
        len(night_orders)
    ),
    "weekly_adjusted_effects": weekly_effects,
    "weekly_interaction_test": {
        "wald_chi_square": wald_statistic,
        "degrees_of_freedom": interaction_df,
        "p_value": interaction_p_value
    },
    "early_four_weeks": early_result,
    "later_weeks": late_result,
    "later_minus_early_effect": period_difference
}

with open(
    OUT / "adjusted_experiment_results.json",
    "w",
    encoding="utf-8"
) as f:
    json.dump(
        final_results,
        f,
        indent=4
    )

# =====================================================
# 14. DISPLAY RESULTS
# =====================================================

print("\n==========================================")
print("ADJUSTED EXPERIMENT ANALYSIS")
print("==========================================")

print("\n1. WEEKLY ADJUSTED TREATMENT EFFECTS")

print(
    weekly_effects_df.round(4).to_string(
        index=False
    )
)

print("\n2. WEEKLY INTERACTION TEST")

print("Wald chi-square:", wald_statistic)
print("Degrees of freedom:", interaction_df)
print("P-value:", interaction_p_value)

print("\n3. FIRST FOUR WEEKS")

print(
    json.dumps(
        early_result,
        indent=4
    )
)

print("\n4. WEEKS FIVE ONWARD")

print(
    json.dumps(
        late_result,
        indent=4
    )
)

print("\n5. LATER PERIOD MINUS EARLY PERIOD")

print(
    json.dumps(
        period_difference,
        indent=4
    )
)

print("\n==========================================")
print("ANALYSIS COMPLETED")
print("==========================================")

print(
    "\nFiles saved:"
    "\n- adjusted_experiment_results.json"
    "\n- adjusted_weekly_experiment_effects.csv"
    "\n- adjusted_experiment_model_summary.txt"
)
