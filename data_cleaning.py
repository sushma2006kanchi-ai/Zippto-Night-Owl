
import pandas as pd
import json
import os

# =====================================
# STEP 1: LOAD DATASETS
# =====================================

orders = pd.read_csv("orders.csv")
customers = pd.read_csv("customers.csv")
stores = pd.read_csv("stores.csv")
riders = pd.read_csv("riders.csv")
experiment = pd.read_csv("experiment_assignment.csv")

print("Original Orders:", len(orders))


# =====================================
# STEP 2: STANDARDIZE CITY NAMES
# =====================================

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
    .str.strip()
    .str.lower()
    .map(city_mapping)
)

print("\n========== CITY CLEANING ==========")
print(orders["city"].value_counts(dropna=False))


# =====================================
# STEP 3: CONVERT ALL TIMESTAMPS TO IST
# =====================================

app_mask = orders["source_system"] == "app"
legacy_mask = orders["source_system"] == "legacy_pos"

# Create one common UTC timezone-aware column
created_utc = pd.Series(
    pd.NaT,
    index=orders.index,
    dtype="datetime64[ns, UTC]"
)

# App timestamps: already IST, convert to UTC for common storage
app_time = pd.to_datetime(
    orders.loc[app_mask, "created_at"],
    errors="coerce"
)

created_utc.loc[app_mask] = (
    app_time.dt.tz_localize("Asia/Kolkata").dt.tz_convert("UTC")
)

# Legacy timestamps: originally UTC
created_utc.loc[legacy_mask] = pd.to_datetime(
    orders.loc[legacy_mask, "created_at"],
    utc=True,
    errors="coerce"
)

# Convert common UTC timestamps to IST
orders["created_at_ist"] = created_utc.dt.tz_convert("Asia/Kolkata")

print("\n========== TIMESTAMP CLEANING ==========")
print("Missing converted timestamps:", orders["created_at_ist"].isna().sum())

print("\nTimestamp samples:")
print(
    orders[
        ["source_system", "created_at", "created_at_ist"]
    ].head(10).to_string(index=False)
)


# =====================================
# STEP 4: REMOVE EXACT DUPLICATE ROWS
# =====================================

before_exact = len(orders)

orders = orders.drop_duplicates().copy()

exact_removed = before_exact - len(orders)

print("\n========== EXACT DUPLICATES ==========")
print("Exact duplicate rows removed:", exact_removed)
print("Rows remaining:", len(orders))


# =====================================
# STEP 5: CHECK DUPLICATE ORDER IDS
# =====================================

duplicate_orders = orders[
    orders.duplicated("order_id", keep=False)
].copy()

print("\n========== DUPLICATE ORDER ID CHECK ==========")

print("Repeated order ID rows:", len(duplicate_orders))
print("Repeated unique order IDs:", duplicate_orders["order_id"].nunique())

comparison_columns = [
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
    "created_at_ist"
]

conflict_ids = []

for order_id, group in duplicate_orders.groupby("order_id"):

    if len(group[comparison_columns].drop_duplicates()) > 1:
        conflict_ids.append(order_id)

print("Order IDs with conflicting business details:", len(conflict_ids))

if conflict_ids:
    print("\nFirst 10 conflicting order IDs:")
    print(conflict_ids[:10])

    print("\nSample conflicting records:")
    print(
        duplicate_orders[
            duplicate_orders["order_id"].isin(conflict_ids[:5])
        ].to_string(index=False)
    )


# =====================================
# STEP 6: REFUND CHECK
# =====================================

print("\n========== REFUND CHECK ==========")

refunds = orders[orders["status"] == "REFUNDED"]

print("Refund rows:", len(refunds))
print("Negative GMV rows:", (orders["gmv"] < 0).sum())

print("\nStatus counts:")
print(orders["status"].value_counts())


# =====================================
# STEP 7: TEST ORDER CHECK
# =====================================

print("\n========== TEST ORDER CHECK ==========")
print(orders["is_test"].value_counts())


# =====================================
# STEP 8: EXPERIMENT CHECK
# =====================================

print("\n========== EXPERIMENT CHECK ==========")
print(experiment.columns.tolist())

print(
    experiment["experiment_group"].value_counts(dropna=False)
)


# =====================================
# STEP 9: STORE AND COST CHECK
# =====================================

print("\n========== STORE DETAILS ==========")
print(stores.to_string(index=False))

rider_cost = pd.read_csv("cost_rider_by_hour.csv")

print("\n========== RIDER COST ==========")
print(rider_cost.to_string(index=False))

with open("cost_sheet.json", "r") as file:
    cost_data = json.load(file)

print("\n========== COST SHEET ==========")
print(json.dumps(cost_data, indent=4))


# =====================================
# STEP 10: SAVE AUDIT FILES
# =====================================

os.makedirs("outputs", exist_ok=True)

duplicate_orders.to_csv(
    "outputs/repeated_order_ids_audit.csv",
    index=False
)

print("\nAudit file saved successfully.")


# =====================================
# FINAL
# =====================================

print("\n=====================================")
print("DATA INSPECTION COMPLETED")
print("Original CSV files are unchanged.")
print("=====================================")
