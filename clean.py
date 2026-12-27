# M1 data quality, in pandas. Each "# %%" block is one notebook cell.
# Needs DATA (folder with the raw CSVs) to be defined.

# %% md
# ## M1.1 Initial data exploration
# %%
import pandas as pd

raw = pd.read_csv(DATA / "orders.csv")
stores = pd.read_csv(DATA / "stores.csv")
customers = pd.read_csv(DATA / "customers.csv")
riders = pd.read_csv(DATA / "riders.csv")
experiment = pd.read_csv(DATA / "experiment_assignment.csv")
rider_cost = pd.read_csv(DATA / "cost_rider_by_hour.csv")
print("orders shape:", raw.shape)
raw.head()
# %% md
# **Columns, types, missing values, unique values**
# %%
pd.DataFrame({"type": raw.dtypes.astype(str), "missing": raw.isna().sum(),
              "missing_pct": (raw.isna().mean() * 100).round(2), "unique": raw.nunique()})
# %% md
# **Are missing delivery times expected?** They should be blank only when an order was not delivered.
# %%
pd.crosstab(raw["status"], raw["delivered_minutes"].isna(), colnames=["delivered_minutes missing"])
# %% md
# **Numeric summary.** Negative `gmv` means refunds.
# %%
raw[["gmv", "discount", "delivery_fee", "promised_minutes", "delivered_minutes"]].describe().T.round(2)
# %% md
# **Value counts for category columns**
# %%
for col in ["city", "status", "source_system", "is_test", "promo_code", "delivery_fee", "promised_minutes"]:
    print(f"\n--- {col}: {raw[col].nunique()} unique ---")
    print(raw[col].value_counts(dropna=False).to_string())
# %% md
# **The other files:** duplicate keys, missing values, and order IDs that match nothing.
# %%
files = {"customers": (customers, "customer_id"), "stores": (stores, "store_id"), "riders": (riders, "rider_id"),
         "experiment_assignment": (experiment, "customer_id"), "rider_cost": (rider_cost, "hour")}
real = raw[~raw["is_test"]]
pd.DataFrame([{"file": name, "rows": len(t), "duplicate_keys": t[key].duplicated().sum(),
               "missing_values": t.isna().sum().sum(),
               "unmatched_order_rows": (~real[key].isin(t[key])).sum() if key in real else "-"}
              for name, (t, key) in files.items()])
# %% md
# ## M1.2 Data quality issues
# **City spellings:** 13 spellings for 4 cities (see the value counts above). **Time zones:** `legacy_pos` rows end in Z (UTC).
# %%
ends_z = raw["created_at"].str.endswith("Z")
pd.crosstab(raw["source_system"], ends_z, colnames=["ends with Z (UTC)"])
# %% md
# **Duplicates:** exact copies, and repeated order IDs whose copies differ in source system or city spelling.
# %%
print("Exact duplicate rows:", raw.duplicated().sum())
print("Repeated order_id rows:", raw["order_id"].duplicated().sum())
raw[raw["order_id"] == "O0000129"]
# %% md
# **Test orders, refunds and cancelled orders**
# %%
print(raw.groupby(["is_test", raw["customer_id"].eq("C_TEST_QA").rename("qa_customer")])["gmv"].agg(["count", "min", "max"]))
print(raw.groupby("status")["gmv"].agg(["count", "min", "max"]))
# %% md
# ## M1.3 Cleaning
# **City and time zone.** Map every spelling to one of 4 cities, and add 5h30m to UTC rows.
# %%
CITY = {"bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru", "mumbai": "Mumbai", "bombay": "Mumbai",
        "gurugram": "Gurugram", "gurgaon": "Gurugram", "hyderabad": "Hyderabad", "hyd": "Hyderabad"}
typed = raw.copy()
typed["city_raw"] = typed["city"]
typed["city"] = typed["city"].str.strip().str.lower().map(CITY)
ts = pd.to_datetime(typed["created_at"].str.replace("T", " ").str.rstrip("Z"), format="%Y-%m-%d %H:%M:%S")
typed["ts_ist"] = ts.where(~ends_z, ts + pd.Timedelta(hours=5, minutes=30))
# %% md
# **Duplicates:** keep one row per `order_id`, preferring the `app` copy. **Test orders:** remove.
# %%
dedup = typed.sort_values(["order_id", "source_system", "city_raw"]).drop_duplicates("order_id")
no_test = dedup[~dedup["is_test"]]
print(len(raw), "->", len(dedup), "->", len(no_test))
# %% md
# **Refunds** are separate rows with negative GMV. Each is linked to its original order by removing `-R`, added up,
# and attached to that order. The refund takes the original order's date and hour.
# %%
refund_rows = no_test[no_test["status"] == "REFUNDED"]
refunds = (-refund_rows["gmv"]).groupby(refund_rows["order_id"].str.replace("-R$", "", regex=True)).sum()

orders = no_test[no_test["status"] == "DELIVERED"].copy()
orders["refunded_gmv"] = orders["order_id"].map(refunds).fillna(0)
orders["hr"] = orders["ts_ist"].dt.hour
orders["period"] = orders["hr"].lt(4).map({True: "night", False: "day"})
orders["since_launch"] = orders["ts_ist"] >= pd.Timestamp("2026-09-28")
orders["order_date"] = orders["ts_ist"].dt.date
orders["week_start"] = (orders["ts_ist"].dt.normalize() - pd.to_timedelta(orders["ts_ist"].dt.dayofweek, unit="D")).dt.date
orders["on_time"] = (orders["delivered_minutes"] <= orders["promised_minutes"]).astype(int)
orders = (orders.merge(experiment[["customer_id", "experiment_group"]], on="customer_id", how="left")
                .merge(stores[["store_id", "night_enabled"]], on="store_id", how="left"))
orders = orders[["order_id", "customer_id", "store_id", "city", "ts_ist", "order_date", "week_start", "hr", "period",
                 "since_launch", "gmv", "discount", "delivery_fee", "promo_code", "refunded_gmv", "on_time",
                 "experiment_group", "night_enabled"]]
print("delivered orders:", len(orders))
# %% md
# ## M1.4 Post-cleaning validation
# Every count should be 0.
# %%
both = typed.groupby("order_id").agg(systems=("source_system", "nunique"), times=("ts_ist", "nunique"))
chk = no_test.merge(stores[["store_id", "city"]], on="store_id", suffixes=("", "_store")) \
             .merge(riders.rename(columns={"city": "city_rider"}), on="rider_id") \
             .merge(customers[["customer_id", "city"]].rename(columns={"city": "city_customer"}), on="customer_id")
checks = pd.Series({
    "duplicate order_id left": dedup["order_id"].duplicated().sum(),
    "unmapped city rows": typed["city"].isna().sum(),
    "app/legacy pairs with different time": ((both["systems"] == 2) & (both["times"] > 1)).sum(),
    "test rows left": (no_test["is_test"] | no_test["customer_id"].eq("C_TEST_QA")).sum(),
    "refunds without a delivered order": (~refunds.index.isin(orders["order_id"])).sum(),
    "city differs from store": (chk["city"] != chk["city_store"]).sum(),
    "city differs from rider": (chk["city"] != chk["city_rider"]).sum(),
    "city differs from customer": (chk["city"] != chk["city_customer"]).sum()}, name="count")
assert (checks == 0).all()
checks.to_frame()
# %% md
# ## M1.5 Data quality summary
# %%
n_raw, n_dedup, n_test, n_ref = len(raw), len(dedup), len(no_test), len(refund_rows)
summary = pd.DataFrame([
    ("Duplicate order_id rows (copies differ only in source system / city spelling)", n_raw - n_dedup,
     "Keep one row per order_id, preferring the app copy", n_raw, n_dedup),
    ("Test orders (is_test, customer C_TEST_QA, GMV Rs 1)", n_dedup - n_test,
     "Removed. 917 rows in the raw file, 17 were duplicate copies, so 900 are removed here", n_dedup, n_test),
    ("City spelled inconsistently (raw rows)", (typed["city_raw"] != typed["city"]).sum(),
     "Mapped 13 spellings to 4 cities, including 'Hyd'", n_raw, n_raw),
    ("Timestamps in UTC (legacy_pos, ending Z; raw rows)", ends_z.sum(), "Added 5h30m to get IST", n_raw, n_raw),
    ("Refunds stored as negative rows (after removing duplicates and tests)", n_ref,
     "Joined to the original order (id minus -R); inherits its date and hour", n_test, n_test - n_ref),
    ("Cancelled orders", (no_test["status"] == "CANCELLED").sum(), "Excluded: not delivered", n_test - n_ref, len(orders)),
], columns=["issue", "rows_affected", "fix", "rows_before", "rows_after"])
summary
