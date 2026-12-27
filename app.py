"""Zippto Night Owl dashboard.  Run: streamlit run app.py"""
import pathlib
import pandas as pd, plotly.express as px, streamlit as st

ROOT = pathlib.Path(__file__).parent
T = ROOT / "report" / "tables"
BANDS = ["00-02", "02-04", "04-06", "06-12", "12-18", "18-22", "22-24"]
st.set_page_config(page_title="Zippto Night Owl", layout="wide")

@st.cache_data
def load():
    d = pd.read_parquet(ROOT / "data_clean" / "order_econ.parquet")
    d["hour_band"] = pd.cut(d.hr, [0, 2, 4, 6, 12, 18, 22, 24], right=False, labels=BANDS).astype(str)
    d["week"] = pd.to_datetime(d.week_start).dt.date
    return d

def kpis(d):
    n = len(d)
    per_cust = d.groupby("customer_id").size()
    return {"Orders": n, "GMV": d.gmv.sum(), "AOV": d.gmv.mean(), "Margin / order": d.contribution.mean(),
            "Repeat rate": 100 * (per_cust >= 2).mean(), "On-time": 100 * d.on_time.mean()}

def table(d, by):
    g = d.groupby(by)
    out = g.agg(orders=("order_id", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
                margin_per_order=("contribution", "mean"), total_margin=("contribution", "sum"),
                on_time_pct=("on_time", "mean"))
    out["on_time_pct"] *= 100
    c = d.groupby([by, "customer_id"]).size()
    out["repeat_pct"] = 100 * (c >= 2).groupby(level=0).mean()
    return out.round(1).reset_index()

data = load()
st.title("Zippto Night Owl: are late-night orders making money?")
st.sidebar.header("Filters")
since = st.sidebar.toggle("Since launch only (28 Sep 2026 onwards)", value=True)
base = data[data.since_launch] if since else data
pick = {}
for col, label, options in [("city", "City", sorted(data.city.unique())), ("hour_band", "Hour band", BANDS),
                            ("week", "Week starting", sorted(base.week.unique())),
                            ("experiment_group", "Experiment group", ["control", "free_delivery"])]:
    pick[col] = st.sidebar.multiselect(label, options, placeholder="All")
f = base
for col, values in pick.items():
    if values:
        f = f[f[col].isin(values)]
st.sidebar.caption("Night = 00:00-04:00 IST. Delivered orders only. Repeat rate = share of customers with 2+ orders "
                   "inside the current filter. Margin = 22% of (GMV - discount) + fee - rider - packaging - night store "
                   "cost (each store-night's Rs 2,300 split over its night orders, whatever filter is applied). "
                   "Refunds are not deducted from margin.")
if f.empty:
    st.warning("No orders match these filters."); st.stop()

overview, drill, exp, quality = st.tabs(["Overview", "Drill-down", "Experiment", "Data quality"])
with overview:
    fmt = {"Orders": "{:,.0f}", "GMV": "₹{:,.1f} L", "AOV": "₹{:,.0f}", "Margin / order": "₹{:,.1f}",
           "Repeat rate": "{:.1f}%", "On-time": "{:.1f}%"}
    for label, g in [("All orders", f), ("Night", f[f.period == "night"]), ("Day", f[f.period == "day"])]:
        st.subheader(label)
        if g.empty:
            st.caption("No orders in this filter."); continue
        for box, (k, v) in zip(st.columns(6), kpis(g).items()):
            box.metric(k, fmt[k].format(v / 1e5 if k == "GMV" else v))
    metric = st.selectbox("Weekly trend of", ["orders", "gmv", "aov", "margin_per_order", "on_time_pct", "repeat_pct"],
                          index=3)
    w = pd.concat([table(g, "week").assign(period=p) for p, g in f.groupby("period")])
    st.plotly_chart(px.line(w, x="week", y=metric, color="period", markers=True), width="stretch")
    st.subheader("Margin per order: city x hour band (₹)")
    heat = f.pivot_table(index="hour_band", columns="city", values="contribution", aggfunc="mean").round(1)
    heat = heat.reindex([b for b in BANDS if b in heat.index])
    fig = px.imshow(heat, text_auto=True, color_continuous_scale="RdBu", color_continuous_midpoint=0, aspect="auto")
    fig.update_yaxes(type="category")
    st.plotly_chart(fig, width="stretch")
with drill:
    st.caption("Pick a city, then a store, then a date to reach individual orders.")
    st.dataframe(table(f, "city"), hide_index=True, width="stretch")
    city = st.selectbox("City", sorted(f.city.unique()))
    fc = f[f.city == city]
    st.dataframe(table(fc, "store_id"), hide_index=True, width="stretch")
    store = st.selectbox("Store", sorted(fc.store_id.unique()))
    fs = fc[fc.store_id == store]
    st.dataframe(table(fs, "order_date"), hide_index=True, width="stretch")
    day = st.selectbox("Date", sorted(fs.order_date.unique()), format_func=lambda x: str(x)[:10])
    st.dataframe(fs[fs.order_date == day][["order_id", "ts_ist", "period", "gmv", "discount", "delivery_fee",
                 "rider_cost", "store_cost", "contribution", "on_time", "experiment_group"]].sort_values("ts_ist"),
                 hide_index=True, width="stretch")
with exp:
    st.caption("Whole experiment since launch, per assigned user. These tables do not change with the filters.")
    w = pd.read_csv(T / "weekly_lift.csv")
    fig = px.line(w, x="week", y="lift_pct", markers=True, title="Lift in night orders per user, by week (%)")
    fig.add_hline(y=0, line_dash="dash")
    st.plotly_chart(fig, width="stretch")
    for name, title in [("effects", "Free delivery vs control"), ("balance", "Randomisation balance (before launch)"),
                        ("effects_adjusted", "Adjusted for pre-launch behaviour"), ("effects_city", "By city"),
                        ("scenarios", "Night contribution scenarios, 8 weeks")]:
        st.subheader(title)
        st.dataframe(pd.read_csv(T / f"{name}.csv"), hide_index=True, width="stretch")
with quality:
    st.dataframe(pd.read_csv(T / "data_quality.csv"), hide_index=True, width="stretch")
