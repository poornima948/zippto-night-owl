"""Independent pandas re-computation of the 12 answers (no shared code with the SQL)."""
import pandas as pd
from build import DATA, connect, answers
o = pd.read_csv(DATA / "orders.csv")
utc = o.created_at.str.endswith("Z")
o["ts"] = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z"))
o.loc[utc, "ts"] += pd.Timedelta(minutes=330)
o["city"] = o.city.str.strip().str.lower().map({"bengaluru":"Bengaluru","bangalore":"Bengaluru","blr":"Bengaluru",
    "mumbai":"Mumbai","bombay":"Mumbai","gurugram":"Gurugram","gurgaon":"Gurugram","hyderabad":"Hyderabad","hyd":"Hyderabad"})
assert o.city.notna().all()
d = o.drop_duplicates("order_id"); d = d[~d.is_test]
ref = d[d.status == "REFUNDED"]; ref = (-ref.gmv).groupby(ref.order_id.str[:-2]).sum()
d = d[d.status == "DELIVERED"].copy(); d["ref"] = d.order_id.map(ref).fillna(0)
d["night"] = d.ts.dt.hour < 4
p = d[d.ts >= "2026-09-28"].copy()
rider = pd.read_csv(DATA / "cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
p["var"] = 0.22*(p.gmv - p.discount) + p.delivery_fee - p.ts.dt.hour.map(rider) - 7
st = pd.read_csv(DATA / "stores.csv"); nights = (p.ts.max().normalize() - pd.Timestamp("2026-09-28")).days + 1
night, day = p[p.night], p[~p.night]
by_city = night.groupby("city")["var"].sum() - st[st.night_enabled].groupby("city").size()*nights*2300
a = pd.read_csv(DATA / "experiment_assignment.csv"); g = a.experiment_group.value_counts()
ex = night.customer_id.map(a.set_index("customer_id").experiment_group).value_counts() / g
mine = {"Q1": len(d), "Q2": (p.gmv - p.ref).groupby(p.city).sum().max(), "Q3": 100*p.night.mean(),
 "Q4": night.gmv.mean(), "Q5": 100*(night.delivered_minutes <= night.promised_minutes).mean(),
 "Q6": (night["var"].sum() - st.night_enabled.sum()*nights*2300)/len(night), "Q7": (by_city/night.groupby("city").size()).min(),
 "Q8": 100*(night.customer_id.value_counts() >= 2).mean(), "Q9": 100*night.ref.sum()/night.gmv.sum(),
 "Q10": len(o) - o.order_id.nunique(), "Q11": int(utc.sum()), "Q12": 100*(ex["free_delivery"]/ex["control"] - 1)}
s = {k: v[1] for k, v in answers(connect()).items()}
sql = {"Q1": s["Q1"].iloc[0,0], "Q2": s["Q2"].net_gmv.max(), "Q3": s["Q3"].iloc[0,0], "Q4": s["Q4"].aov.iloc[1],
 "Q5": s["Q5"].on_time_pct.iloc[1], "Q6": s["Q6"].cm_per_order.iloc[1], "Q7": s["Q7"].cm_per_night_order.min(),
 "Q8": s["Q8"].iloc[0,0], "Q9": s["Q9"].refund_rate_pct.iloc[1], "Q10": s["Q10"].iloc[0,0], "Q11": s["Q11"].iloc[0,0],
 "Q12": s["Q12"].lift_pct.max()}
for k in mine:
    ok = abs(mine[k] - sql[k]) < 0.006
    print(k, round(float(mine[k]), 4), float(sql[k]), "OK" if ok else "MISMATCH")
