# SSRS Build Guide: three reports + one drill-through

**Prerequisites:** SQL Server Reporting Services (or Power BI Report Server), Visual Studio with the **Microsoft Reporting Services Projects** extension, and scripts `07_reporting_procedures_SSRS.sql` deployed. Expected outputs from the prototype warehouse are in `expected_output_preview/` (CSV + PNG), so you can check that your rendered numbers match.

## Setup
1. New project → **Report Server Project** → `CreditRisk_Reports`.
2. *Shared Data Sources* → Add → `DS_CreditRiskDW`: Microsoft SQL Server, `Data Source=localhost;Initial Catalog=CreditRiskDW`, Windows authentication.
3. *Shared Datasets* (Query type = **Stored Procedure**):
   - `dsMonths` → `rpt_param_StatementMonths`
   - `dsDrivers` → `rpt_param_Drivers`

---
## Report 1: Portfolio Monthly Summary (DESCRIPTIVE) answers Q1, Q2
- **Dataset:** `rpt_PortfolioMonthlySummary` with parameters `@FromDateKey` and `@ToDateKey`.
- **Parameters:** both *Available values* from `dsMonths` (Value = DateKey, Label = MonthLabel); defaults 20050430 and 20050930.
- **Layout:**
  1. Title + subtitle expression: `="Statement months " & Parameters!FromDateKey.Label & " to " & Parameters!ToDateKey.Label`
  2. Four KPI text boxes for the latest month, e.g. delinquency rate: `=Last(Fields!DelinquencyRate.Value)`, format `P1`.
  3. **Column chart:** Category = YearMonth, Value = TotalOutstandingBalance (format `#,0,,"M"`).
  4. **Line chart:** DelinquencyRate and UtilisationRate by month (secondary axis or both as %).
  5. **Table (tablix):** one row per month with every column; format money as `N0` and rates as `P1`.
  6. **Conditional formatting** on DelinquencyRate (Font Color expression):
     `=IIF(Fields!DelinquencyRate.Value > 0.15, "Red", IIF(Fields!DelinquencyRate.Value > 0.10, "DarkOrange", "Green"))`
- **Insight to state:** delinquency doubles from 10.3% (Apr) to 22.7% (Sep) while utilisation rises from 23% to 31%. Part of the September spike comes from a repayment-status coding change in the source (status 1 appears only in September), and saying so shows critical evaluation.

## Report 2: Delinquency by Segment (DIAGNOSTIC, drill-down) answers Q3, Q4
- **Dataset:** `rpt_DelinquencyBySegment` with `@StatementDateKey` (from `dsMonths`, default 20050930) and `@Gender` (available values: All, Female, Male).
- **Matrix/Tablix with row groups:** `Education` (parent) → `AgeBand` (child), and the child group **hidden, toggled by the Education text box** (Group Properties → Visibility → *Display can be toggled by this report item*). This is the drill-down.
- **Columns:** Accounts, Delinquent, **Delinquency Rate** = `=Sum(Fields!DelinquentAccounts.Value)/Sum(Fields!Accounts.Value)` (recalculated at each group level, never averaged), Severe, Outstanding Balance, **Balance at Risk**, **% Balance at Risk** = `=Sum(Fields!BalanceAtRisk.Value)/Sum(Fields!OutstandingBalance.Value)`.
- **Data bar or indicator** in the rate column (Insert → Indicator, 3 traffic lights; thresholds 0.15 and 0.25).
- **Drill-through:** add a second dataset `rpt_CustomerList` if you want a customer list. Otherwise link a text box action → *Go to report* `CustomerStatementHistory` with a CustomerID parameter (see Report 4).
- **Insight to state:** which education/age cells sit above the portfolio rate, and how much balance they hold.

## Report 3: Default Driver Analysis (DIAGNOSTIC) answers Q5, Q6
- **Dataset:** `rpt_DefaultDriverAnalysis` with `@Driver` (available values from `dsDrivers`, default "Repayment Status (Sep-2005)").
- **Layout:**
  1. Bar chart: Category = DriverValue, Value = DefaultRate.
     Series colour expression: `=IIF(Fields!DefaultRate.Value > Fields!PortfolioDefaultRate.Value, "#C0392B", "#1F4E79")`
  2. Add a **strip line / reference line** at the portfolio default rate (22.1%), or a second line series of PortfolioDefaultRate.
  3. Table: DriverValue, Customers, Defaulters, DefaultRate (`P1`), Lift = `=Fields!DefaultRate.Value / Fields!PortfolioDefaultRate.Value` (`0.00x`), ExposureOfDefaulters (`N0`).
- **How it is diagnostic:** the user switches the driver parameter and sees *why* default happens. For example, 2+ months late gives about 49–72% default vs 12.8% for revolvers; limits under 50K default at 36% vs 11% for 500K+; customers over their limit default at 30%.

## Report 4 (drill-through target): Customer Statement History answers Q7
- **Dataset:** `rpt_CustomerStatementHistory` with `@CustomerID` (hidden parameter when called by drill-through; visible text box when run on its own).
- Header with demographic fields; table of the six months; sparkline of BillAmount; shows the SCD2 version (CustomerKey, EffectiveFrom/To) used for each month.

## Deploy
Project Properties → `TargetServerURL` = `http://localhost/ReportServer` → Build → Deploy. Open the web portal at `http://localhost/Reports`.

**Evidence to capture:** each rendered report (with parameters visible), Report 2 expanded and collapsed, Report 3 with two different drivers, and the dataset query/procedure for each.
