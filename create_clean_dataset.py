
import pandas as pd
import json
from pathlib import Path

# ==========================================
# 1. FILE PATHS
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(exist_ok=True)

orders = pd.read_csv(BASE_DIR / "orders.csv")

original_rows = len(orders)

print("ORIGINAL ROWS:", original_rows)

# ==========================================
# 2. STANDARDIZE CITY NAMES
# ==========================================

city_mapping = {
    "blr": "Bengaluru",
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurgaon": "Gurugram",
    "gurugram": "Gurugram",
    "hyd": "Hyderabad",
    "hyderabad": "Hyderabad"
}

orders["city"] = (
    orders["city"]
    .astype(str)
    .str.strip()
    .str.lower()
    .map(city_mapping)
)

if orders["city"].isna().any():
    raise ValueError("Unknown city values found. Check the raw city column.")

# ==========================================
# 3. CONVERT ALL TIMESTAMPS TO IST
# ==========================================

app_mask = orders["source_system"].eq("app")
legacy_mask = orders["source_system"].eq("legacy_pos")

app_utc = (
    pd.to_datetime(orders.loc[app_mask, "created_at"], errors="coerce")
    .dt.tz_localize("Asia/Kolkata")
    .dt.tz_convert("UTC")
)

legacy_utc = pd.to_datetime(
    orders.loc[legacy_mask, "created_at"],
    errors="coerce",
    utc=True
)

created_utc = (
    pd.concat([app_utc, legacy_utc])
    .sort_index()
    .reindex(orders.index)
)

orders["created_at_ist"] = created_utc.dt.tz_convert("Asia/Kolkata")

if orders["created_at_ist"].isna().any():
    raise ValueError("Some timestamps could not be converted.")

# ==========================================
# 4. REMOVE EXACT DUPLICATE ROWS
# ==========================================

before_exact = len(orders)

orders = orders.drop_duplicates().copy()

exact_duplicates_removed = before_exact - len(orders)

# ==========================================
# 5. REMOVE REPEATED ORDER IDs
# ==========================================

repeated_id_rows = int(
    orders.duplicated(subset=["order_id"], keep="first").sum()
)

# Prefer app record when otherwise identical business records exist.
orders["source_priority"] = orders["source_system"].map({
    "app": 0,
    "legacy_pos": 1
}).fillna(2)

orders = orders.sort_values(
    ["order_id", "source_priority"]
)

orders = orders.drop_duplicates(
    subset=["order_id"],
    keep="first"
).copy()

orders = orders.drop(columns=["source_priority"])

# ==========================================
# 6. SEPARATE TEST AND NON-TEST ORDERS
# ==========================================

test_orders = orders[orders["is_test"] == True].copy()

business_orders = orders[orders["is_test"] == False].copy()

# ==========================================
# 7. SEPARATE ORDER TYPES
# ==========================================

delivered_orders = business_orders[
    business_orders["status"].str.upper() == "DELIVERED"
].copy()

refund_orders = business_orders[
    business_orders["status"].str.upper() == "REFUNDED"
].copy()

cancelled_orders = business_orders[
    business_orders["status"].str.upper() == "CANCELLED"
].copy()

# ==========================================
# 8. ADD ANALYSIS COLUMNS
# ==========================================

for df in [business_orders, delivered_orders, refund_orders, cancelled_orders]:

    df["order_date_ist"] = df["created_at_ist"].dt.date

    df["order_hour_ist"] = df["created_at_ist"].dt.hour

    df["day_type"] = df["order_hour_ist"].apply(
        lambda hour: "Night" if 0 <= hour < 4 else "Day"
    )

# ==========================================
# 9. SAVE CLEANED DATASETS
# ==========================================

business_orders.to_csv(
    OUTPUT_DIR / "cleaned_orders.csv",
    index=False
)

delivered_orders.to_csv(
    OUTPUT_DIR / "cleaned_delivered_orders.csv",
    index=False
)

refund_orders.to_csv(
    OUTPUT_DIR / "cleaned_refund_orders.csv",
    index=False
)

cancelled_orders.to_csv(
    OUTPUT_DIR / "cleaned_cancelled_orders.csv",
    index=False
)

test_orders.to_csv(
    OUTPUT_DIR / "excluded_test_orders.csv",
    index=False
)

# ==========================================
# 10. CLEANING SUMMARY
# ==========================================

summary = {
    "original_order_rows": int(original_rows),
    "exact_duplicate_rows_removed": int(exact_duplicates_removed),
    "rows_after_exact_deduplication": int(before_exact - exact_duplicates_removed),
    "repeated_order_id_rows_removed": int(repeated_id_rows),
    "rows_after_order_id_deduplication": int(
        before_exact - exact_duplicates_removed - repeated_id_rows
    ),
    "test_orders_excluded": int(len(test_orders)),
    "business_order_rows": int(len(business_orders)),
    "delivered_orders": int(len(delivered_orders)),
    "refund_orders": int(len(refund_orders)),
    "cancelled_orders": int(len(cancelled_orders)),
    "missing_ist_timestamps": int(business_orders["created_at_ist"].isna().sum()),
    "standardized_cities": {
        str(city): int(count)
        for city, count in business_orders["city"].value_counts().items()
    }
}

with open(OUTPUT_DIR / "cleaning_summary.json", "w") as file:
    json.dump(summary, file, indent=4, default=str)

# ==========================================
# 11. DISPLAY RESULTS
# ==========================================

print("\n========== CLEANING SUMMARY ==========")

for key, value in summary.items():
    print(f"{key}: {value}")

print("\n========== OUTPUT FILES ==========")

for file in OUTPUT_DIR.iterdir():
    if file.is_file():
        print(file.name)

print("\nCLEANING COMPLETED SUCCESSFULLY!")
print("Original CSV files were not modified.")
