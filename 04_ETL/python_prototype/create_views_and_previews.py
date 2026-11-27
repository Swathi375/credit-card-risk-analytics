"""
Creates the Part B extraction view in the SQLite prototype (same SQL as
03_SQL_Server_DW/09_partB_ml_extract_view.sql) and runs SQLite translations of the
three SSRS report datasets so their expected output can be previewed (CSV + PNG).
"""
import re
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
con = sqlite3.connect(ROOT / "warehouse" / "CreditRiskDW_prototype.sqlite")
PREV = ROOT / "05_SSRS_Reports" / "expected_output_preview"
PREV.mkdir(exist_ok=True)

# ---- 1. ML view: reuse the SQL Server definition, strip T-SQL specifics
tsql = (ROOT / "03_SQL_Server_DW" / "09_partB_ml_extract_view.sql").read_text()
body = re.search(r"CREATE OR ALTER VIEW dbo\.vw_ML_CustomerFeatures AS(.*?)\nGO", tsql, re.S).group(1)
body = body.replace("dbo.", "").replace("CAST(o.DefaultFlag AS INT)", "o.DefaultFlag")
con.execute("DROP VIEW IF EXISTS vw_ML_CustomerFeatures")
con.execute("CREATE VIEW vw_ML_CustomerFeatures AS " + body)
n = con.execute("SELECT COUNT(*) FROM vw_ML_CustomerFeatures").fetchone()[0]
print("vw_ML_CustomerFeatures rows:", n)

plt.rcParams.update({"figure.dpi": 120, "axes.spines.top": False, "axes.spines.right": False})
BLUE, RED, GREY = "#1f4e79", "#c0392b", "#7f8c8d"

# ---- 2. Report 1: Portfolio Monthly Summary
r1 = pd.read_sql("""
SELECT d.YearMonth, COUNT(*) Accounts,
       SUM(CASE WHEN rs.StatusCode <> -2 THEN 1 ELSE 0 END) ActiveAccounts,
       SUM(f.BillAmount) TotalOutstandingBalance, SUM(f.PaymentAmount) TotalPayments,
       SUM(f.BillAmount)*1.0/SUM(f.CreditLimitAmount) UtilisationRate,
       SUM(f.PaymentAmount)*1.0/SUM(CASE WHEN f.BillAmount>0 THEN f.BillAmount END) PaymentToBalanceRatio,
       SUM(f.IsDelinquent) DelinquentAccounts, AVG(f.IsDelinquent*1.0) DelinquencyRate,
       SUM(CASE WHEN f.MonthsPastDue>=3 THEN 1 ELSE 0 END) SevereDelinquentAccounts
FROM FactMonthlyStatement f JOIN DimDate d ON d.DateKey=f.DateKey
JOIN DimRepaymentStatus rs ON rs.RepaymentStatusKey=f.RepaymentStatusKey
GROUP BY d.YearMonth ORDER BY d.YearMonth""", con)
r1.to_csv(PREV / "report1_portfolio_monthly_summary.csv", index=False)
fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
ax[0].bar(r1.YearMonth, r1.TotalOutstandingBalance / 1e6, color=BLUE)
ax[0].set_title("Outstanding balance (NT$ millions)"); ax[0].tick_params(axis="x", rotation=30)
ax[1].plot(r1.YearMonth, r1.DelinquencyRate * 100, marker="o", color=RED, label="Delinquency rate %")
ax[1].plot(r1.YearMonth, r1.UtilisationRate * 100, marker="s", color=BLUE, label="Utilisation %")
ax[1].set_title("Delinquency vs utilisation"); ax[1].legend(frameon=False); ax[1].tick_params(axis="x", rotation=30)
fig.suptitle("Report 1 preview – Portfolio Monthly Summary", fontweight="bold"); fig.tight_layout()
fig.savefig(PREV / "report1_preview.png"); plt.close(fig)

# ---- 3. Report 2: Delinquency by Segment (Sep-2005)
r2 = pd.read_sql("""
SELECT c.Education, c.AgeBand, COUNT(*) Accounts, SUM(f.IsDelinquent) DelinquentAccounts,
       SUM(CASE WHEN f.MonthsPastDue>=3 THEN 1 ELSE 0 END) SevereDelinquent,
       SUM(f.BillAmount) OutstandingBalance,
       SUM(CASE WHEN f.IsDelinquent=1 THEN f.BillAmount ELSE 0 END) BalanceAtRisk
FROM FactMonthlyStatement f JOIN DimCustomer c ON c.CustomerKey=f.CustomerKey
WHERE f.DateKey=20050930 GROUP BY c.Education, c.AgeBand""", con)
r2["DelinquencyRate"] = r2.DelinquentAccounts / r2.Accounts
r2.to_csv(PREV / "report2_delinquency_by_segment.csv", index=False)
piv = r2.pivot_table(index="Education", columns="AgeBand", values="DelinquencyRate")
fig, ax = plt.subplots(figsize=(8, 3.8))
im = ax.imshow(piv.values * 100, cmap="Reds", aspect="auto")
ax.set_xticks(range(len(piv.columns)), piv.columns); ax.set_yticks(range(len(piv.index)), piv.index)
for i in range(piv.shape[0]):
    for j in range(piv.shape[1]):
        v = piv.values[i, j]
        if pd.notna(v): ax.text(j, i, f"{v*100:.0f}%", ha="center", va="center", fontsize=9)
fig.colorbar(im, ax=ax, label="Delinquency rate %")
ax.set_title("Report 2 preview – Sep-2005 delinquency rate: Education × Age band", fontweight="bold")
fig.tight_layout(); fig.savefig(PREV / "report2_preview.png"); plt.close(fig)

# ---- 4. Report 3: Default driver analysis (two drivers shown)
base = pd.read_sql("""
SELECT o.DefaultFlag, o.LatestBillAmount, o.CreditLimitAmount, o.MaxMonthsPastDue6M,
       c.CreditLimitBand, rs.StatusGroup
FROM FactCreditOutcome o JOIN DimCustomer c ON c.CustomerKey=o.CustomerKey
JOIN FactMonthlyStatement f ON f.CustomerKey=o.CustomerKey AND f.DateKey=20050930
JOIN DimRepaymentStatus rs ON rs.RepaymentStatusKey=f.RepaymentStatusKey""", con)
u = base.LatestBillAmount / base.CreditLimitAmount
base["UtilisationBand"] = pd.cut(u, [-1e9, .1, .5, .8, 1.0, 1e9], right=False,
                                 labels=["1. < 10%", "2. 10-49%", "3. 50-79%", "4. 80-100%", "5. Over limit"])
port = base.DefaultFlag.mean()
out = []
fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
for a, drv in zip(ax, ["StatusGroup", "CreditLimitBand", "UtilisationBand"]):
    g = base.groupby(drv, observed=True).agg(Customers=("DefaultFlag", "size"), DefaultRate=("DefaultFlag", "mean")).reset_index()
    g.insert(0, "Driver", drv); out.append(g.rename(columns={drv: "DriverValue"}))
    a.barh(g[drv].astype(str), g.DefaultRate * 100, color=[RED if r > port else BLUE for r in g.DefaultRate])
    a.axvline(port * 100, color=GREY, ls="--"); a.set_title(drv); a.set_xlabel("Default rate %")
fig.suptitle(f"Report 3 preview – Default rate by driver (dashed = portfolio {port:.1%})", fontweight="bold")
fig.tight_layout(); fig.savefig(PREV / "report3_preview.png"); plt.close(fig)
pd.concat(out).to_csv(PREV / "report3_default_driver_analysis.csv", index=False)
print("Previews written to", PREV.relative_to(ROOT))
print(r1[["YearMonth", "DelinquencyRate", "UtilisationRate"]].round(4).to_string(index=False))
print(pd.concat(out).round(4).to_string(index=False))
