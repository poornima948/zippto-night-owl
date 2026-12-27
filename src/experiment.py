"""Free-delivery experiment readout. Unit of analysis = assigned user (the unit that was randomised)."""
import pathlib, numpy as np, pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
from build import connect, DATA, ROOT

LAUNCH = pd.Timestamp("2026-09-28")
con = connect()
o = con.execute("SELECT * FROM order_econ").df()
a = pd.read_csv(DATA / "experiment_assignment.csv")
c = pd.read_csv(DATA / "customers.csv", parse_dates=["signup_date"])
u = a.merge(c, on="customer_id", how="left").set_index("customer_id")
o["var_margin"] = o.net_revenue - o.rider_cost - o.packaging_cost            # before fixed night store cost
o["var_margin_ref"] = o.var_margin - 0.22 * o.refunded_gmv

def add(name, frame, col, how):
    g = frame.groupby("customer_id")[col].agg(how)
    u[name] = g.reindex(u.index).fillna(0)

pre, post = o[~o.since_launch], o[o.since_launch]
night, day = post[post.period == "night"], post[post.period == "day"]
add("pre_orders", pre, "order_id", "count"); add("pre_gmv", pre, "gmv", "sum")
add("pre_margin", pre, "var_margin", "sum")
add("night_orders", night, "order_id", "count"); add("night_gmv", night, "gmv", "sum")
add("night_margin", night, "var_margin", "sum")
add("day_orders", day, "order_id", "count"); add("all_orders", post, "order_id", "count")
add("all_margin", post, "var_margin", "sum"); add("all_margin_ref", post, "var_margin_ref", "sum")
add("all_gmv", post, "gmv", "sum")
u["night_converted"] = (u.night_orders > 0).astype(int)
u["pre_active"] = (u.pre_orders > 0).astype(int)
u["tenure_days"] = (LAUNCH - u.signup_date).dt.days
T, C = u[u.experiment_group == "free_delivery"], u[u.experiment_group == "control"]

def welch(metric, label):
    """Welch's t-test (unequal variances) with a 95% t confidence interval."""
    t, k = T[metric].to_numpy(float), C[metric].to_numpy(float)
    d = t.mean() - k.mean()
    v_t, v_c = t.var(ddof=1) / len(t), k.var(ddof=1) / len(k)
    se = np.sqrt(v_t + v_c)
    dof = (v_t + v_c) ** 2 / (v_t ** 2 / (len(t) - 1) + v_c ** 2 / (len(k) - 1))  # Welch-Satterthwaite
    crit = stats.t.ppf(0.975, dof)
    return dict(metric=label, control=k.mean(), free_delivery=t.mean(), diff=d,
                ci_low=d - crit * se, ci_high=d + crit * se,
                lift_pct=100 * d / k.mean() if k.mean() != 0 else np.nan,
                p_value=2 * stats.t.sf(abs(d / se), dof))

# 0. data checks: is every metric computed on the right assigned population?
print("Unique assigned customers:", a.customer_id.nunique())
print("Duplicate assignments:", a.customer_id.duplicated().sum())
print("Orders without experiment assignment:", (~o.customer_id.isin(u.index)).sum())
print("Missing signup dates:", u.signup_date.isna().sum())
print(u.experiment_group.value_counts().to_string())

# 1. randomisation
n_t, n_c = len(T), len(C)
srm_p = stats.chisquare([n_t, n_c]).pvalue
bal = pd.DataFrame([welch(m, m) for m in ["pre_orders", "pre_gmv", "pre_margin", "pre_active", "tenure_days"]])
sd = lambda m: np.sqrt((T[m].var() + C[m].var()) / 2)
bal["std_mean_diff"] = [r["diff"] / sd(r.metric) for _, r in bal.iterrows()]
city_tab = pd.crosstab(u.city, u.experiment_group)
city_p = stats.chi2_contingency(city_tab).pvalue

# 2. effects
eff = [welch("night_converted", "Night conversion (share of users with 1+ night order)"),
       welch("night_orders", "Night orders per assigned user"),
       welch("night_gmv", "Night GMV per assigned user (Rs)"),
       welch("day_orders", "Day orders per assigned user"),
       welch("all_orders", "All orders per assigned user"),
       welch("night_margin", "Night variable margin per user (Rs)"),
       welch("all_margin", "Total variable margin per user, day+night (Rs)"),
       welch("all_margin_ref", "Total variable margin per user, after refunds (Rs)")]

# order-level ratios (AOV, margin per order): cluster-robust by customer.
# These compare only orders that were placed, and free delivery can change who orders, so they are
# descriptive (conditional) comparisons. The per-assigned-user metrics above are the causal effects.
def ratio(col, label):
    d = night.assign(t=(night.experiment_group == "free_delivery").astype(int))
    m = smf.ols(f"{col} ~ t", d).fit(cov_type="cluster", cov_kwds={"groups": d.customer_id.astype("category").cat.codes})
    lo, hi = m.conf_int().loc["t"]
    return dict(metric=label, control=m.params.Intercept, free_delivery=m.params.Intercept + m.params.t,
                diff=m.params.t, ci_low=lo, ci_high=hi, lift_pct=100 * m.params.t / m.params.Intercept,
                p_value=m.pvalues.t)
eff += [ratio("gmv", "Night AOV (Rs, per order)"), ratio("var_margin", "Night variable margin per order (Rs)")]

# 3. CUPED-style adjustment with pre-period behaviour
u["t"] = (u.experiment_group == "free_delivery").astype(int)
adj = []
for m in ["night_orders", "all_orders", "all_margin"]:
    fit = smf.ols(f"{m} ~ t + pre_orders + pre_gmv + pre_active + tenure_days", u).fit(cov_type="HC1")
    lo, hi = fit.conf_int().loc["t"]
    adj.append(dict(metric=m, diff=fit.params.t, ci_low=lo, ci_high=hi, p_value=fit.pvalues.t))

# 4. novelty: weekly lift in night orders per assigned user
night = night.assign(week=((night.ts_ist - LAUNCH).dt.days // 7) + 1)
weekly = []
for w in range(1, 9):
    cnt = night[night.week == w].groupby("customer_id").size().reindex(u.index).fillna(0)
    u["_w"] = cnt
    T, C = u[u.t == 1], u[u.t == 0]
    r = welch("_w", f"week {w}"); r["week"] = w; weekly.append(r)
weekly = pd.DataFrame(weekly)
# trend test: per-user change in effect per week (cluster = user)
panel = night.groupby(["customer_id", "week"]).size()
full = pd.MultiIndex.from_product([u.index, range(1, 9)], names=["customer_id", "week"])
panel = panel.reindex(full, fill_value=0).rename("n").reset_index()
panel["t"] = panel.customer_id.map(u.t)
tr = smf.ols("n ~ t * week", panel).fit(cov_type="cluster", cov_kwds={"groups": panel.customer_id.astype("category").cat.codes})
trend = dict(slope_diff=tr.params["t:week"], ci_low=tr.conf_int().loc["t:week"][0],
             ci_high=tr.conf_int().loc["t:week"][1], p_value=tr.pvalues["t:week"])

# by city
city_eff = []
for city, g in u.groupby("city"):
    T, C = g[g.t == 1], g[g.t == 0]
    city_eff += [dict(city=city, **welch("night_orders", "night_orders")), dict(city=city, **welch("all_margin", "all_margin"))]

out = ROOT / "report" / "tables"; out.mkdir(parents=True, exist_ok=True)
bal.to_csv(out / "balance.csv", index=False); pd.DataFrame(eff).to_csv(out / "effects.csv", index=False)
pd.DataFrame(adj).to_csv(out / "effects_adjusted.csv", index=False); weekly.to_csv(out / "weekly_lift.csv", index=False)
pd.DataFrame(city_eff).to_csv(out / "effects_city.csv", index=False)
pd.set_option("display.width", 200)
print("SRM", n_t, n_c, srm_p, "city p", city_p); print(city_tab)
for x in [bal, pd.DataFrame(eff), pd.DataFrame(adj), weekly, pd.DataFrame(city_eff)]: print(x.to_string(index=False))
print("trend", trend)
