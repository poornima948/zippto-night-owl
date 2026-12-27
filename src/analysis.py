"""Data-quality log, margin tables, pricing/footprint scenarios, day-habit check, 4-week forecast."""
import numpy as np, pandas as pd
from build import connect, ROOT

con = connect()
out = ROOT / "report" / "tables"; out.mkdir(parents=True, exist_ok=True)
df = lambda s: con.execute(s).df()
one = lambda s: con.execute(s).fetchone()[0]
def save(name, frame):
    frame.to_csv(out / f"{name}.csv", index=False); print(f"\n== {name}\n{frame.to_string(index=False)}")

# ---- data quality table is built in pandas by clean.py
save("data_quality", df("SELECT * FROM data_quality"))

band = """CASE WHEN hr<2 THEN '00-02' WHEN hr<4 THEN '02-04' WHEN hr<6 THEN '04-06' WHEN hr<12 THEN '06-12'
          WHEN hr<18 THEN '12-18' WHEN hr<22 THEN '18-22' ELSE '22-24' END"""
save("margin_buildup", df("""SELECT period, COUNT(*) orders, AVG(gmv) gmv, AVG(discount) discount, AVG(net_revenue) net_revenue,
   AVG(rider_cost) rider, AVG(packaging_cost) packaging, AVG(store_cost) night_store, AVG(contribution) contribution
   FROM order_econ WHERE since_launch GROUP BY period ORDER BY period"""))
m = df(f"SELECT city, {band} hour_band, AVG(contribution) cm, COUNT(*) orders FROM order_econ WHERE since_launch GROUP BY 1,2")
save("margin_city_band", m.pivot(index="hour_band", columns="city", values="cm").round(1).reset_index())
save("refund_sensitivity", df("""SELECT period, AVG(contribution) as_cost_sheet, AVG(contribution-0.22*refunded_gmv) refund_margin_reversed,
   AVG(contribution-refunded_gmv) full_refund_deducted FROM order_econ WHERE since_launch GROUP BY period ORDER BY period"""))

# ---- scenarios, priced off the control arm (Rs 25 night fee), scaled to all assigned users
users = df("SELECT experiment_group g, COUNT(*) n FROM experiment_assignment GROUP BY 1").set_index("g").n
c = df("""SELECT city, COUNT(*) n, SUM(net_revenue-rider_cost-packaging_cost) var, SUM(refunded_gmv) ref FROM order_econ
   WHERE since_launch AND period='night' AND experiment_group='control' GROUP BY city ORDER BY city""").set_index("city")
scale = users.sum() / users["control"]
now = df("""SELECT city, COUNT(*) n, SUM(contribution) total, SUM(refunded_gmv) ref FROM order_econ
   WHERE since_launch AND period='night' GROUP BY city ORDER BY city""").set_index("city")
store = 4 * 56 * 2300.0
fee25 = c["var"] * scale - store
fee25_ref = fee25 - c.ref * scale
two = ["Bengaluru", "Mumbai"]
sc = [("Today: half free, all 4 cities", now.total.sum(), (now.total - now.ref).sum()),
      ("Rs 25 night fee for everyone, all 4 cities", fee25.sum(), fee25_ref.sum()),
      ("Rs 25 fee, Bengaluru + Mumbai only", fee25[two].sum(), fee25_ref[two].sum()),
      ("Rs 25 fee, Bengaluru only", fee25["Bengaluru"], fee25_ref["Bengaluru"]),
      ("Stop night delivery everywhere", 0.0, 0.0)]
save("scenarios", pd.DataFrame(sc, columns=["scenario", "night_contribution_8wk_rs", "if_full_refunds_deducted_rs"]).round(0))
vm = c["var"] / c.n
save("breakeven", pd.DataFrame({"orders_per_store_night_today": now.n / 224,
     "orders_per_store_night_at_rs25": c.n * scale / 224, "variable_margin_per_order_rs25": vm,
     "orders_per_store_night_to_break_even": 2300 / vm}).round(1).reset_index())

# ---- bonus 1: do night users order more in the day? difference-in-differences (self-selected, so not causal)
save("day_habit", df("""WITH f AS (SELECT customer_id,
      MAX(CASE WHEN since_launch AND period='night' THEN 1 ELSE 0 END) night_user,
      COUNT(*) FILTER (WHERE period='day' AND NOT since_launch) pre,
      COUNT(*) FILTER (WHERE period='day' AND since_launch) post FROM orders GROUP BY 1),
   a AS (SELECT COALESCE(night_user,0) night_user, COALESCE(pre,0) pre, COALESCE(post,0) post
         FROM experiment_assignment e LEFT JOIN f USING(customer_id))
   SELECT night_user, COUNT(*) users, AVG(pre) day_orders_8wk_before, AVG(post) day_orders_8wk_after,
          AVG(post-pre) change, 1.96*stddev(post-pre)/sqrt(COUNT(*)) ci95_half_width FROM a GROUP BY 1 ORDER BY 1"""))

# ---- bonus 2: 4-week night forecast = recent level x day-of-week factor, per city
d = df("SELECT city, order_date, COUNT(*) n FROM orders WHERE since_launch AND period='night' GROUP BY 1,2")
d["order_date"] = pd.to_datetime(d.order_date)
def forecast(hist, dates):
    rows = []
    for city, g in hist.groupby("city"):
        level = g[g.order_date > g.order_date.max() - pd.Timedelta("28D")].n.mean()
        dow = g.groupby(g.order_date.dt.dayofweek).n.mean() / g.n.mean()
        rows += [(city, x, level * dow[x.dayofweek]) for x in dates]
    return pd.DataFrame(rows, columns=["city", "order_date", "forecast"])
cut = d.order_date.max() - pd.Timedelta("14D")
test = d[d.order_date > cut]
bt = test.merge(forecast(d[d.order_date <= cut], sorted(test.order_date.unique())), on=["city", "order_date"])
wape = 100 * (bt.n - bt.forecast).abs().sum() / bt.n.sum()
future = pd.date_range(d.order_date.max() + pd.Timedelta("1D"), periods=28)
f = forecast(d, future); f["week"] = (f.order_date - future[0]).dt.days // 7 + 1
save("forecast_weekly", f.pivot_table(index="week", columns="city", values="forecast", aggfunc="sum").round(0).reset_index())
save("forecast_backtest", pd.DataFrame({"holdout_days": [14], "wape_pct": [round(wape, 1)]}))
