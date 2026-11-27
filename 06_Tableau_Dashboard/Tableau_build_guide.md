# Tableau Build Guide: "Credit Card Portfolio Risk Monitor"

**Audience:** Chief Risk Officer and Collections Manager. **Goal:** one screen that shows *how the portfolio is trending* and *where the risk sits*, with interactive drill-down. `dashboard_layout_preview.png` shows the intended layout, rendered from the prototype warehouse.

## 1. Connect live to the data warehouse (brief requirement)
1. Tableau Desktop → Connect → **Microsoft SQL Server** → Server `localhost`, Database `CreditRiskDW`, Windows auth.
2. Keep **Live** (not Extract). Screenshot the Data Source tab as evidence of a direct DW connection.
3. Build the data model with **relationships** (the logical layer, so each fact keeps its own grain):
   - Drag `FactMonthlyStatement` → relate `DimDate` (DateKey = DateKey), `DimCustomer` (CustomerKey = CustomerKey), `DimRepaymentStatus` (RepaymentStatusKey = RepaymentStatusKey).
   - Drag `FactCreditOutcome` → relate to `DimCustomer` (CustomerKey = CustomerKey).
   - Tableau relationships avoid the double counting a physical join of two facts would cause, which is a good point to explain in the presentation.
4. Rename the fields to friendly names; set `CreditLimitBand` and `AgeBand` sort orders; give the amounts a NT$ number format.

## 2. Calculated fields
```
// Delinquency Rate  (ratio of sums, never an average of ratios)
SUM([Is Delinquent]) / SUM([Statement Count])

// Utilisation Rate
SUM([Bill Amount]) / SUM([Credit Limit Amount])

// Payment to Balance Ratio
SUM([Payment Amount]) / SUM(IF [Bill Amount] > 0 THEN [Bill Amount] END)

// Balance at Risk
SUM(IF [Is Delinquent] = 1 THEN [Bill Amount] END)

// Default Rate  (FactCreditOutcome)
AVG([Default Flag])

// Latest Month Balance  (semi-additive: take the latest month only, never sum across months)
SUM(IF [Year Month] = {FIXED : MAX([Year Month])} THEN [Bill Amount] END)

// Delinquency Rate change vs previous month (table calculation, compute using Year Month)
[Delinquency Rate] - LOOKUP([Delinquency Rate], -1)

// Utilisation Band (customer level, Sep-2005)
IF [Latest Bill Amount] / [Credit Limit Amount (FactCreditOutcome)] < 0.1 THEN "1. <10%"
ELSEIF [Latest Bill Amount] / [Credit Limit Amount (FactCreditOutcome)] < 0.5 THEN "2. 10-49%"
ELSEIF [Latest Bill Amount] / [Credit Limit Amount (FactCreditOutcome)] < 0.8 THEN "3. 50-79%"
ELSEIF [Latest Bill Amount] / [Credit Limit Amount (FactCreditOutcome)] <= 1 THEN "4. 80-100%"
ELSE "5. Over limit" END
```

## 3. Parameters
- **p_Metric** (string list: *Outstanding Balance, Payments, Delinquency Rate, Utilisation*) with calculated field
  `CASE [p_Metric] WHEN "Outstanding Balance" THEN SUM([Bill Amount]) WHEN "Payments" THEN SUM([Payment Amount]) WHEN "Delinquency Rate" THEN [Delinquency Rate] ELSE [Utilisation Rate] END`. This is the metric switcher for the trend chart.
- **p_Segment** (*Education, Age Band, Gender, Marital Status, Credit Limit Band*) with a calculated dimension `CASE [p_Segment] WHEN "Education" THEN [Education] ... END` for the segment bar chart.

## 4. Worksheets
| Sheet | Build |
|---|---|
| **KPI – Balance / Payments / Delinquency / Default** | Four BANs (big numbers): the latest month value plus a ▲▼ change vs previous month. Use a text mark; colour the arrow red when risk rises. |
| **Trend** | Columns: `Year Month`; Rows: the metric-switcher field; line + circle marks; reference line = average. Title: *"<Metric> by month"* (dynamic title using the parameter). |
| **Delinquency Heatmap** | Columns: `Age Band`; Rows: `Education`; Colour: Delinquency Rate (red sequential); Label: rate; Filter: Year Month = 2005-09. |
| **Default by Repayment Status** | Rows: `Status Group`; Columns: Default Rate; colour = above/below the portfolio average (`[Default Rate] > WINDOW_AVG(...)`, or a fixed LOD of the portfolio rate); reference line at the portfolio default rate. |
| **Default by Segment** | Bars by the `p_Segment` dimension; colour by Default Rate. |
| **Limit × Delay Matrix** | Rows: `Max Months Past Due 6M`; Columns: `Credit Limit Band`; Colour: Default Rate; Size: number of customers. Answers Q6. |
| **Customer Detail** | Customer ID, Status Description, Bill, Payment, Months Past Due by Year Month, for drill-through (hidden until a selection is made). |

## 5. Dashboard (1366 × 900, fixed)
```
┌──────────────── Title + filters (Year Month range, Gender, Credit Limit Band) ────────────────┐
│ [KPI Balance] [KPI Payments] [KPI Delinquency %] [KPI Default %]                               │
├───────────────────────────────────────────────┬────────────────────────────────────────────────┤
│ Trend (metric switcher)                       │ Delinquency heatmap Education × Age             │
├───────────────────────────────────────────────┼────────────────────────────────────────────────┤
│ Default by repayment status                   │ Default by segment (segment switcher)           │
├───────────────────────────────────────────────┴────────────────────────────────────────────────┤
│ Customer detail table (appears when a heatmap cell is clicked)                                  │
└────────────────────────────────────────────────────────────────────────────────────────────────┘
```

## 6. Interactivity
- **Filter action:** Heatmap → Customer Detail (select a cell to list the matching customers; *Leaving the selection: exclude all values* so the table stays empty until something is clicked).
- **Highlight action:** hovering a status group highlights the matching marks in the other sheets.
- **Filters** applied to *All using this data source*: Year Month (range slider), Gender, Credit Limit Band.
- **Parameter actions** (optional): clicking a bar in "Default by Segment" sets `p_Segment`.
- **Tooltips** with context, e.g. *"In Sep-2005, 28% of University customers aged 21-25 were delinquent; NT$ <Balance at Risk> is at risk."*
- **Drill-down hierarchy:** Year → Quarter → Year Month on the trend axis.

## 7. Design rules
- Colour has a fixed meaning: **red = risk above the portfolio average**, blue = below, grey = neutral.
- Titles state the insight ("Delinquency doubled Apr→Sep") rather than describing the chart ("Delinquency by month").
- Percentages to one decimal place; money in NT$ millions.
- Add a footnote: *"Sep-2005 delinquency includes a repayment-status coding change in the source data."*

## 8. Evidence
Screenshots of the data source (live SQL Server connection and relationships), each sheet, the dashboard, and the dashboard after a filter action. Save the workbook as `.twb` (a live connection can't be packaged with data; a `.twbx` would also need an extract).
