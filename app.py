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

RED, GREEN = "#E5484D", "#30A46C"

def money(v):
    return f"{'−' if v < 0 else ''}₹{abs(v):,.1f}"

def verb(v):
    return "lose" if v < 0 else "earn"

def banner(night, day):
    parts = [f"{name} orders {verb(g.contribution.mean())} {money(abs(g.contribution.mean()))} each."
             for name, g in [("Night", night), ("Day", day)] if not g.empty]
    loss = not night.empty and night.contribution.mean() < 0
    colour = RED if loss else GREEN
    st.markdown(f'<div style="background:{colour}0D;border-left:3px solid {colour}99;padding:8px 14px;'
                f'font-size:1rem;margin-bottom:14px">{" ".join(parts)}</div>', unsafe_allow_html=True)

def card(title, g):
    if g.empty:
        st.markdown(f"**{title}**"); st.caption("No orders in this filter."); return
    k = kpis(g)
    colour = RED if k["Margin / order"] < 0 else GREEN
    cells = [("Orders", f"{k['Orders']:,.0f}"), ("AOV", f"₹{k['AOV']:,.0f}"), ("On-time", f"{k['On-time']:.1f}%"),
             ("GMV", f"₹{k['GMV'] / 1e5:,.1f} L"), ("Repeat rate", f"{k['Repeat rate']:.1f}%")]
    grid = "".join(f'<div><div style="opacity:.65;font-size:.8rem">{a}</div>'
                   f'<div style="font-size:1.15rem;font-weight:600">{b}</div></div>' for a, b in cells)
    st.markdown(f'<div style="border-top:5px solid {colour};background:{colour}14;padding:14px 18px">'
                f'<div style="font-weight:600">{title}</div>'
                f'<div style="font-size:2.4rem;font-weight:700;color:{colour}">{money(k["Margin / order"])}</div>'
                f'<div style="opacity:.65;margin-bottom:10px">margin per order</div>'
                f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px">{grid}</div></div>',
                unsafe_allow_html=True)

def bars(labels, values, title):
    fig = px.bar(x=values, y=labels, orientation="h", title=title,
                 text=[f"{'+' if v > 0 else '−'}{abs(v):.1f}" for v in values])
    fig.update_traces(marker_color=[RED if v < 0 else GREEN for v in values], textposition="auto", textangle=0)
    fig.update_yaxes(autorange="reversed", title=None)
    fig.update_xaxes(title=None, showticklabels=False)
    fig.update_layout(height=320, margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(fig, width="stretch")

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
    night, day = f[f.period == "night"], f[f.period == "day"]
    banner(night, day)
    left, right = st.columns(2)
    with left:
        card("Night (12–4 AM)", night)
    with right:
        card("Day", day)
    total = kpis(f)
    st.caption(f"All orders: {total['Orders']:,} · GMV ₹{total['GMV'] / 1e5:,.1f} L · AOV ₹{total['AOV']:,.0f} · "
               f"margin {money(total['Margin / order'])} · repeat rate {total['Repeat rate']:.1f}% · "
               f"on-time {total['On-time']:.1f}%")
    if not night.empty:
        commission = 0.22 * (night.gmv - night.discount).mean()
        fee, rider, store = night.delivery_fee.mean(), night.rider_cost.mean(), night.store_cost.mean()
        packaging = commission + fee - rider - store - night.contribution.mean()
        left, right = st.columns(2)
        with left:
            bars(["Commission", "Delivery fee", "Store cost", "Rider", "Packaging"],
                 [commission, fee, -store, -rider, -packaging], "Night: money in and out (₹ per order)")
        with right:
            by_city = night.groupby("city").contribution.mean().sort_values()
            bars(list(by_city.index), list(by_city.values), "Night margin by city (₹ per order)")
    st.subheader("Weekly trend")
    names = {"orders": "Orders", "gmv": "GMV (₹)", "aov": "Average order value (₹)",
             "margin_per_order": "Margin per order (₹)", "on_time_pct": "On-time (%)", "repeat_pct": "Repeat rate (%)"}
    metric = st.columns([1, 2])[0].selectbox("Choose a metric", list(names), index=3, format_func=names.get)
    w = pd.concat([table(g, "week").assign(period=p) for p, g in f.groupby("period")])
    st.plotly_chart(px.line(w, x="week", y=metric, color="period", markers=True,
                            labels={**names, "week": "Week starting"}, height=450), width="stretch")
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
