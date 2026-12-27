"""Builds report/Zippto_Night_Owl_Report.pdf from report/tables and the SQL answers."""
from xml.sax.saxutils import escape
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Preformatted)
from build import connect, answers, ROOT

T = ROOT / "report" / "tables"
ss = getSampleStyleSheet()
ss["BodyText"].fontSize = 10.5; ss["BodyText"].leading = 13.5
small = ss["BodyText"].clone("small", fontSize=8, leading=10)
code = ss["Code"].clone("sql", fontSize=7, leading=8.5, leftIndent=0)
W = A4[0] - 84
S = []
H = lambda t, l=2: S.append(Paragraph(t, ss[f"Heading{l}"]))
P = lambda t: S.append(Paragraph(t, ss["BodyText"]))
B = lambda items: [S.append(Paragraph(i, ss["BodyText"], bulletText="•")) for i in items]

def tbl(df, widths=None, digits=2):
    def fmt(v):
        if isinstance(v, float):
            if pd.isna(v): return "-"
            if v != 0 and abs(v) < 0.001: return f"{v:.1e}"
            return f"{v:,.0f}" if v.is_integer() else f"{v:,.{digits}f}"
        return f"{v:,}" if isinstance(v, int) else str(v)
    rows = [[Paragraph(f"<b>{escape(str(c).replace('_', ' '))}</b>", small) for c in df.columns]]
    rows += [[Paragraph(escape(fmt(v)), small) for v in r] for r in df.astype(object).itertuples(index=False)]
    w = [W * x / sum(widths) for x in widths] if widths else [W / len(df.columns)] * len(df.columns)
    t = Table(rows, colWidths=w, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .3, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7"))]))
    S.extend([t, Spacer(1, 8)])
read = lambda n: pd.read_csv(T / f"{n}.csv")

# ---------------- page 1: CFO memo
H("CFO memo: Zippto midnight-to-4 AM delivery", 1)
P("<b>Decision.</b> Nights as run today lose money: <b>Rs 6.32 lakh in 8 weeks</b>. Do not scale them, and do not shut all of them. "
  "(1) End free night delivery now and charge Rs 25. (2) Keep nights in Bengaluru. (3) Give Mumbai 4 weeks to reach 38 orders "
  "per store-night, or close it. (4) Close night operations in Gurugram and Hyderabad.")
H("Evidence", 3)
B(["<b>Each night order loses Rs 21.5; each day order earns Rs 97.2.</b> A night order has a lower basket (Rs 475 vs Rs 575), "
   "a dearer rider (Rs 58) and carries Rs 70 of night store cost.",
   "<b>Free delivery does not build a habit.</b> Its lift in night orders was +36.6% in week 1 and 0.0% in week 8. It did not "
   "significantly raise the share of users who order at night, and it cut margin per user before store cost by 2.0% (95% CI: 0.3% to 3.7%).",
   "<b>Store volume decides profit.</b> A store needs about 37 night orders to cover Rs 2,300. At a Rs 25 fee for all, expected "
   "volume is 42 in Bengaluru, 37 in Mumbai (break-even), 22 in Hyderabad and 21 in Gurugram."])
H("What Growth has right", 3)
P("Night orders look additive: day order volume was flat before and after launch (1,43,255 vs 1,44,383 delivered), and 86% of "
  "night customers ordered at night again. But night users did <b>not</b> order more in the daytime than before.")
H("Expected night contribution per 8 weeks", 3)
s = read("scenarios"); s.columns = ["scenario", "cost sheet basis (Rs)", "if full refunds are deducted (Rs)"]
tbl(s, [3, 1.5, 1.5])
H("Risks", 3)
B(["<b>The profit is thin.</b> Bengaluru makes about Rs 72,000 per 8 weeks. If refunds are deducted in full, every night scenario loses money.",
   "<b>Taking away a perk</b> may cost more orders than never offering it. The estimate uses the control group, which never had it.",
   "<b>Short window:</b> 8 weeks of nights. Store cost and rider pay could be renegotiated, which would change the answer.",
   "<b>Closing two cities</b> may lose customers overall. We cannot measure this: night access was not randomised.",
   "<b>Review in 4 weeks:</b> orders per store-night, margin per night order, and day orders of former night users."])
S.append(PageBreak())

# ---------------- data quality
H("1. Data quality", 1)
tbl(read("data_quality"), [3.2, 1, 3, 1, 1])
P("Method: the raw data was profiled first (types, missing values, duplicates, value counts, ranges), then cleaned in pandas, then validated "
  "(0 duplicate order_ids, 0 unmapped cities, 0 test rows, 0 unmatched refunds). Raw rows: 340,249. Clean delivered orders: 316,981. City and time-zone fixes change values, not row counts. "
  "City spellings were cross-checked against each order's store. A refund takes the date and hour of the <i>original</i> order: "
  "refund rows are stamped 6 hours later, so using their own time would move money between day and night. "
  "De-duplication removes 3,702 rows (some of them test or refund rows), counted before test orders are dropped.")
# ---------------- unit economics
H("2. Unit economics (since launch, Rs per delivered order)", 1)
P("contribution = 22% x (GMV - discount) + delivery fee - rider cost - Rs 7 packaging - night store share. "
  "Night store share = Rs 2,300 per night-enabled store per night (16 stores x 56 nights = Rs 20.6 lakh), split over that "
  "store-night's orders. Every store-night had at least one order, so none was left unallocated (the SQL handles it if one is).")
tbl(read("margin_buildup"))
P("<b>Night orders are not margin-positive.</b> Before store cost they earn Rs 48.7; the Rs 70.2 store share turns that negative.")
H("Margin per order by hour band and city", 3); tbl(read("margin_city_band"))
P("No delivered orders fall between 04:00 and 06:00.")
H("Refund sensitivity", 3); tbl(read("refund_sensitivity"))
P("The cost sheet's net revenue does not mention refunds, so the headline figures exclude them.")
H("Break-even volume", 3); tbl(read("breakeven"))
S.append(PageBreak())
# ---------------- 12 questions
H("3. The 12 questions", 1)
P("Tables <font face='Courier'>orders</font> and <font face='Courier'>order_econ</font> are built by src/clean.py (pandas) and sql/02_margin.sql.")
con = connect()
titles = ["Delivered orders after cleaning", "Net GMV by city since launch (Rs)", "Night share of orders (%)", "AOV (Rs)",
          "On-time %", "Contribution margin per order (Rs)", "Most negative city per night order (answer: Hyderabad)",
          "Night repeat rate (%)", "Refund rate (%)", "Duplicate rows removed", "Raw rows stamped in UTC",
          "Night orders per assigned user and % lift"]
for title, (k, (q, df)) in zip(titles, answers(con).items()):
    H(f"{k}. {title}", 3); S.append(Preformatted(q, code, maxLineLength=105)); S.append(Spacer(1, 3)); tbl(df, digits=4 if k == "Q12" else 2)
S.append(PageBreak())
# ---------------- experiment
H("4. Experiment: free night delivery vs control", 1)
P("Unit: assigned user (42,000; 21,098 free delivery, 20,902 control), including users with no orders. Differences in means with "
  "Welch t-tests with 95% intervals; per-order metrics use standard errors clustered by customer. Per-order AOV and margin compare only orders that were placed, so they are conditional comparisons; the per-assigned-user figures measure the causal effect. Margin here is variable margin: it excludes night store cost, so it is not the same as the contribution in section 2. Night fee was "
  "Rs 0 for every treated night order and Rs 25 for every control one.")
H("Randomisation check", 3)
P("Sample-ratio test p = 0.34; city mix p = 0.49. Pre-launch orders, GMV and margin match. Two small differences are "
  "statistically significant: the treated group had more pre-launch active users (+1.1 points) and 3 days less tenure. "
  "Both standardised differences are about 0.03, and adjusting for them barely moves the results.")
tbl(read("balance"), [2, 1.2, 1.2, 1, 1, 1, 1, 1.1, 1], 3)
H("Effects over 8 weeks", 3); tbl(read("effects"), [3.3, 1, 1.1, 1, 1, 1, 1, 1], 3)
H("Adjusted for pre-launch orders, GMV, activity and tenure", 3); tbl(read("effects_adjusted"), digits=3)
H("Novelty effect: lift by week", 3)
tbl(read("weekly_lift")[["week", "control", "free_delivery", "diff", "ci_low", "ci_high", "lift_pct", "p_value"]], digits=4)
P("The treatment effect falls by 0.0034 night orders per user each week (95% CI 0.0025 to 0.0043, p below 0.001) while control "
  "stays flat. The 8-week average (+14.9%) overstates what free delivery would deliver from here.")
H("By city", 3); tbl(read("effects_city"), [1.3, 1.5, 1, 1.1, 1, 1, 1, 1, 1], 3)
H("How this could be wrong", 3)
B(["Decay may partly be season or events, although control was flat, which argues against it.",
   "City results and weekly results are many comparisons; treat single cells with caution.",
   "Users may share households or talk to each other, which would blur the two groups.",
   "Removing an existing perk is not the same as never giving it."])
# ---------------- dashboard + bonus
H("5. Dashboard", 1)
P("Streamlit app (app.py). Filters: city, hour band, week, experiment group. Orders, GMV, AOV, margin per order, repeat rate and "
  "on-time % for night and day; weekly trends; city x hour heatmap; drill-down city, store, date, order.")
H("6. Bonus", 1)
H("Do night users order more in the day?", 3); tbl(read("day_habit"))
P("No. Night users' day orders did not rise, while other users' rose slightly. Night users chose themselves, so this is not causal.")
H("4-week night demand forecast (orders)", 3); tbl(read("forecast_weekly"))
P(f"Method: last 4 weeks' daily level x day-of-week factor, by city. Error on a 14-day holdout (WAPE): "
  f"{read('forecast_backtest').wape_pct[0]}%. It assumes today's pricing and stores, and no trend or holidays.")
# ---------------- AI judgment
H("7. AI judgment", 1)
P("<b>Where AI helped:</b> Claude (an AI assistant) profiled the data, wrote the pandas, SQL and Python code and the dashboard, and drafted this report.")
P("<b>How the work was checked:</b> the 12 answers were recomputed in separate pandas code (src/verify.py) and all match; that "
  "tests the code, not the definitions. City labels were compared with store cities, and duplicate copies compared field by field.")
P("<b>Where the AI was wrong:</b> (1) Its first city mapping missed the spelling 'Hyd'. Comparing order city with store city showed "
  "8,932 mismatched orders. (2) Its first break-even table lined up city names against another city's order volume. The "
  "per-store figures contradicted it, and the table was fixed.")

doc = SimpleDocTemplate(str(ROOT / "report" / "Zippto_Night_Owl_Report.pdf"), pagesize=A4, leftMargin=42, rightMargin=42,
                        topMargin=34, bottomMargin=34, title="Zippto Night Owl report")
doc.build(S)
