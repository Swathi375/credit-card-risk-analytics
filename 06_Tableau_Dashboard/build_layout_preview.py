"""Static mock-up of the Tableau dashboard, drawn from the prototype warehouse (for planning only)."""
import sqlite3
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
con = sqlite3.connect(ROOT / "warehouse" / "CreditRiskDW_prototype.sqlite")
m = pd.read_sql("""SELECT d.YearMonth, SUM(BillAmount) bal, SUM(PaymentAmount) pay, AVG(IsDelinquent*1.0) dq,
                   SUM(BillAmount)*1.0/SUM(CreditLimitAmount) util FROM FactMonthlyStatement f JOIN DimDate d USING(DateKey)
                   GROUP BY 1 ORDER BY 1""", con)
heat = pd.read_sql("""SELECT c.Education, c.AgeBand, AVG(f.IsDelinquent*1.0) r FROM FactMonthlyStatement f
                      JOIN DimCustomer c USING(CustomerKey) WHERE DateKey=20050930 AND c.Education NOT IN ('Unknown')
                      GROUP BY 1,2""", con).pivot(index="Education", columns="AgeBand", values="r")
st = pd.read_sql("""SELECT rs.StatusGroup g, AVG(o.DefaultFlag*1.0) r FROM FactCreditOutcome o
                    JOIN FactMonthlyStatement f ON f.CustomerKey=o.CustomerKey AND f.DateKey=20050930
                    JOIN DimRepaymentStatus rs USING(RepaymentStatusKey) GROUP BY 1 ORDER BY 2""", con)
lim = pd.read_sql("""SELECT c.CreditLimitBand g, AVG(o.DefaultFlag*1.0) r FROM FactCreditOutcome o
                     JOIN DimCustomer c USING(CustomerKey) GROUP BY 1 ORDER BY 1""", con)
port = pd.read_sql("SELECT AVG(DefaultFlag*1.0) r FROM FactCreditOutcome", con).r[0]

fig = plt.figure(figsize=(16, 10)); gs = fig.add_gridspec(3, 4, height_ratios=[0.55, 1.6, 1.6], hspace=0.55, wspace=0.35)
fig.suptitle("Credit Card Portfolio Risk Monitor  (layout preview – build in Tableau)", fontsize=16, fontweight="bold", x=0.02, ha="left")
last, prev = m.iloc[-1], m.iloc[-2]
kpis = [("Outstanding balance (Sep)", f"NT$ {last.bal/1e9:.2f}B", f"▲ {last.bal/prev.bal-1:+.1%} vs Aug", "#c0392b"),
        ("Payments (Sep)", f"NT$ {last.pay/1e6:.0f}M", f"{last.pay/prev.pay-1:+.1%} vs Aug", "#7f8c8d"),
        ("Delinquency rate (Sep)", f"{last.dq:.1%}", f"▲ {(last.dq-prev.dq)*100:+.1f} pts vs Aug", "#c0392b"),
        ("Default rate (Oct outcome)", f"{port:.1%}", "6,636 of 30,000 customers", "#7f8c8d")]
for i, (t, v, s, c) in enumerate(kpis):
    a = fig.add_subplot(gs[0, i]); a.axis("off")
    a.add_patch(plt.Rectangle((0, 0), 1, 1, transform=a.transAxes, fc="#f4f6f7", ec="#d5d8dc"))
    a.text(.05, .78, t, fontsize=10, color="#555", transform=a.transAxes)
    a.text(.05, .32, v, fontsize=20, fontweight="bold", transform=a.transAxes)
    a.text(.05, .08, s, fontsize=9.5, color=c, transform=a.transAxes)
a = fig.add_subplot(gs[1, :2])
a.plot(m.YearMonth, m.dq * 100, marker="o", color="#c0392b", lw=2.5, label="Delinquency rate %")
a.plot(m.YearMonth, m.util * 100, marker="s", color="#1f4e79", lw=2, label="Utilisation %")
a.set_title("Delinquency doubled Apr→Sep while utilisation rose", loc="left", fontweight="bold"); a.legend(frameon=False)
a.spines[["top", "right"]].set_visible(False)
a = fig.add_subplot(gs[1, 2:])
im = a.imshow(heat.values * 100, cmap="Reds", aspect="auto")
a.set_xticks(range(heat.shape[1]), heat.columns); a.set_yticks(range(heat.shape[0]), heat.index)
for i in range(heat.shape[0]):
    for j in range(heat.shape[1]):
        a.text(j, i, f"{heat.values[i, j]*100:.0f}%", ha="center", va="center", fontsize=9)
a.set_title("Sep delinquency: Education × Age (click a cell → customer list)", loc="left", fontweight="bold")
a = fig.add_subplot(gs[2, :2])
a.barh(st.g, st.r * 100, color=["#c0392b" if r > port else "#1f4e79" for r in st.r]); a.axvline(port * 100, ls="--", color="grey")
a.set_title("Default rate by Sep repayment status (dashed = portfolio)", loc="left", fontweight="bold"); a.spines[["top", "right"]].set_visible(False)
a = fig.add_subplot(gs[2, 2:])
a.bar(lim.g, lim.r * 100, color=["#c0392b" if r > port else "#1f4e79" for r in lim.r]); a.axhline(port * 100, ls="--", color="grey")
a.set_title("Default rate by credit-limit band  [segment switcher]", loc="left", fontweight="bold"); a.spines[["top", "right"]].set_visible(False)
fig.savefig(ROOT / "06_Tableau_Dashboard" / "dashboard_layout_preview.png", dpi=110, bbox_inches="tight")
print("ok")
