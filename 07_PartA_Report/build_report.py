import json, subprocess
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent
def img(rel, cap, width=6.2):
    w, h = Image.open(ROOT / rel).size
    return {"t": "img", "path": str(ROOT / rel), "ratio": h / w, "width": width, "caption": cap}
P = lambda s: {"t": "p", "text": s}
H1 = lambda s: {"t": "h1", "text": s}; H2 = lambda s: {"t": "h2", "text": s}
B = lambda *xs: {"t": "bullets", "items": list(xs)}
T = lambda header, rows, widths=None, caption=None: {"t": "table", "header": header, "rows": rows, "widths": widths, "caption": caption}

blocks = [
 {"t": "title", "text": "Credit Card Portfolio Risk Data Warehouse"},
 {"t": "subtitle", "text": "Part A – Proof-of-Concept Data Warehouse, ETL, Reporting & Visualisation"},
 {"t": "subtitle", "text": "Milestone Report"},
 {"t": "kv", "items": [["Author", "[Your name]"], ["Project type", "Personal portfolio project (modelled on DBS B9IS107 Part A)"],
   ["Tools", "SQL Server, SSIS, SSRS, Tableau, draw.io, Python (prototype)"], ["Dataset", "Default of Credit Card Clients (Yeh & Lien, 2009), UCI, CC BY 4.0"],
   ["Date", "November 2026"]]},
 {"t": "pagebreak"}, {"t": "toc"}, {"t": "pagebreak"},

 H1("1. Introduction"),
 P("This report documents the design and implementation of a proof-of-concept (PoC) data warehouse for a retail bank's credit card portfolio. The aim is to give risk, collections and finance teams a single, trusted source of monthly portfolio data. The warehouse supports **descriptive** reporting (what is happening to balances and delinquency) and **diagnostic** reporting (which customers and behaviours drive default), and it feeds the predictive model built in Part B."),
 P("The solution follows a classic Kimball architecture: flat-file extracts from an operational card system land in a staging database, SSIS orchestrates set-based T-SQL transformations into a star schema in SQL Server, and the warehouse is consumed by three SSRS reports and an interactive Tableau dashboard. Every design decision is traced back to a business question and evaluated critically in Section 9."),

 H1("2. Business Domain & Requirements"),
 H2("2.1 Domain and dataset"),
 P("The business is a card-issuing bank. Revenue comes from interest on revolving balances, while losses arise when customers default. The public **Default of Credit Card Clients** dataset (Yeh & Lien, 2009) covers 30,000 cardholders of a Taiwanese issuer over six monthly statement cycles (April–September 2005). Each customer has a credit limit, demographics, monthly repayment status, bill amount and payment amount, plus a flag showing whether they defaulted in October 2005."),
 P("The raw file is a single wide table (one row per customer, six months side by side). To create a realistic ETL scenario, it was first reshaped into the normalised tables an operational card platform would hold: **customers** (30,000 rows), **monthly_statements** (180,000 rows: one per customer per month), **default_outcomes** (30,000) and a small **customer change feed** (600 rows). The change feed is explicitly *simulated* and used only to demonstrate slowly changing dimension (SCD) processing. Raw data-quality defects were deliberately preserved so that the ETL has to handle them."),
 H2("2.2 Stakeholders"),
 T(["Stakeholder", "Responsibility", "Decisions the warehouse supports"], [
   ["Chief Risk Officer", "Portfolio credit risk, loss appetite", "Risk appetite, provisioning, policy changes"],
   ["Collections Manager", "Arrears and recovery operations", "Prioritising contact, escalation"],
   ["Credit Policy Lead", "Credit limits and approval rules", "Limit increases/decreases by segment"],
   ["Finance Controller", "IFRS 9 expected credit loss", "Exposure and balance at risk"],
   ["Marketing Lead", "Cross-sell and limit-increase campaigns", "Which segments are safe to target"]], [0.24, 0.33, 0.43]),
 H2("2.3 Strategic vision"),
 P("**\u201cReduce credit losses by detecting deteriorating customers before they default, while keeping credit available to low-risk customers, using a single trusted source of portfolio data.\u201d** This vision breaks down into four objectives: one version of the truth for portfolio KPIs, early warning of rising delinquency, explanation of default drivers, and (in Part B) prediction of individual default risk."),
 H2("2.4 Analytical questions"),
 T(["#", "Question", "Type", "Delivered in"], [
   ["Q1", "How have outstanding balance, payments and utilisation changed month by month?", "Descriptive", "SSRS R1, Tableau"],
   ["Q2", "What share of accounts is delinquent each month, and is it rising?", "Descriptive", "SSRS R1, Tableau"],
   ["Q3", "Which segments (education, age, gender) have the highest delinquency in the latest month?", "Diagnostic", "SSRS R2, Tableau"],
   ["Q4", "How much balance is held by delinquent customers (balance at risk)?", "Descriptive", "SSRS R2"],
   ["Q5", "How does the default rate vary with repayment status, credit limit and utilisation?", "Diagnostic", "SSRS R3, Tableau"],
   ["Q6", "Do low-limit customers default more at every level of payment delay?", "Diagnostic", "SSRS R3, Tableau"],
   ["Q7", "What is a single customer's six-month history?", "Operational", "SSRS drill-through"],
   ["Q8", "How did customers whose credit limit changed behave over time?", "Diagnostic", "SCD2 history (SQL)"],
   ["Q9", "Which customers are most likely to default next month?", "Predictive", "Part B"]], [0.06, 0.6, 0.14, 0.2]),
 H2("2.5 Key performance indicators"),
 T(["KPI", "Definition (warehouse formula)"], [
   ["Outstanding balance", "SUM(BillAmount) within one month (semi-additive: never summed across months)"],
   ["Utilisation rate", "SUM(BillAmount) / SUM(CreditLimitAmount)"],
   ["Payment-to-balance ratio", "SUM(PaymentAmount) / SUM(BillAmount where > 0)"],
   ["Delinquency rate", "SUM(IsDelinquent) / SUM(StatementCount)"],
   ["Severe delinquency rate", "Accounts with MonthsPastDue ≥ 3 / accounts"],
   ["Balance at risk", "SUM(BillAmount) where IsDelinquent = 1"],
   ["Default rate", "AVG(DefaultFlag) on FactCreditOutcome"]], [0.3, 0.7]),

 H1("3. Data Architecture"),
 img("02_Schema_Design/architecture.png", "Figure 1 – End-to-end architecture", 6.4),
 P("The architecture has four layers. **Source:** four CSV extracts that stand in for the card platform's operational tables. **Staging** (`CreditRisk_Staging`): a landing zone where every column is VARCHAR, so that no raw row is rejected at extract time and cleansing happens in one controlled place. **Warehouse** (`CreditRiskDW`): the dimensional model, together with the cleansing views, load procedures, reporting procedures, an audit log and the Part B extraction view. **Consumption:** SSRS for parameterised operational reports, Tableau for exploratory dashboards, and Python for machine learning."),
 P("Separating staging from the warehouse isolates the raw data from business rules and makes the pipeline re-runnable: staging is truncated and reloaded on every run, and each load step is idempotent. SSIS acts as the orchestrator, while the transformations are written as set-based T-SQL stored procedures (an ELT pattern), which are faster than row-by-row SSIS components and can be unit-tested directly in SSMS."),
 P("Because SQL Server cannot run in every environment, the identical pipeline was also implemented as a **Python/SQLite prototype** (`04_ETL/python_prototype`). The prototype was used to test the design, reconcile totals and produce the expected report outputs that the SQL Server build is checked against."),

 H1("4. Dimensional Model"),
 img("02_Schema_Design/star_schema.png", "Figure 2 – Star schema (fact constellation sharing conformed dimensions)", 6.4),
 H2("4.1 Business process and grain"),
 P("Following Kimball's four-step process, the business process is **monthly card account statementing**. The primary fact table, **FactMonthlyStatement**, is a *periodic snapshot* whose grain is **one row per customer per statement month**. It is enforced by a unique constraint on (CustomerKey, DateKey) and produces 180,000 rows. This is the most atomic grain in the source, so every monthly KPI can be computed and any coarser aggregation remains possible."),
 P("Default is observed once per customer, a month after the last statement. Storing it on the monthly fact would repeat it six times and invite double counting, so it lives in a second fact table, **FactCreditOutcome**, at a grain of **one row per customer per observation date**. It also carries six-month behavioural summaries. The two facts share the conformed dimensions DimCustomer and DimDate, forming a small fact constellation, and they can be combined safely by drilling across."),
 H2("4.2 Dimensions"),
 T(["Dimension", "Key", "Notes"], [
   ["DimDate", "DateKey INT (YYYYMMDD)", "Daily calendar 2005–2006 with month, quarter and month-end flags. Role-playing: statement date and observation date. A smart key keeps date filtering readable."],
   ["DimCustomer", "CustomerKey INT IDENTITY (surrogate); CustomerID (business key)", "Demographics, age band, credit-limit band. Mixed SCD types (see 4.4)."],
   ["DimRepaymentStatus", "RepaymentStatusKey INT", "Static reference data built from the dataset documentation: code −2…8, description, group, delinquency flag. It turns cryptic codes into business language."]], [0.2, 0.3, 0.5]),
 P("Every dimension has an **unknown member** with key −1, so a failed lookup can never drop a fact row. Surrogate keys decouple the warehouse from source identifiers and are required for SCD Type 2."),
 H2("4.3 Facts and measure additivity"),
 T(["Measure", "Table", "Additivity", "Reason"], [
   ["BillAmount", "FactMonthlyStatement", "Semi-additive", "A balance: summed across customers but never across months"],
   ["CreditLimitAmount", "both", "Semi-additive", "Snapshot of the limit in force"],
   ["PaymentAmount", "FactMonthlyStatement", "Additive", "A cash flow that sums across all dimensions"],
   ["IsDelinquent, IsCreditBalance, StatementCount", "FactMonthlyStatement", "Additive", "0/1 flags and counts: SUM gives a count"],
   ["MonthsPastDue", "FactMonthlyStatement", "Non-additive", "Use MAX or AVG; summing delays has no meaning"],
   ["DefaultFlag, CustomerCount, DelinquentMonths6M, TotalPayment6M", "FactCreditOutcome", "Additive", "Counts and flows (AVG(DefaultFlag) = default rate)"],
   ["MaxMonthsPastDue6M", "FactCreditOutcome", "Non-additive", "A maximum"],
   ["Utilisation, delinquency rate", "derived", "Non-additive", "Ratios are computed from summed parts at query time and never stored"]], [0.3, 0.2, 0.15, 0.35]),
 H2("4.4 Slowly changing dimensions"),
 T(["Attribute", "SCD type", "Justification"], [
   ["Gender", "Type 0 (fixed)", "Not expected to change in the source"],
   ["Education", "Type 1 (overwrite)", "Changes are corrections of bad codes, so history has no analytical value"],
   ["CreditLimit", "Type 2 (history)", "Limit changes are risk decisions; analysts must see which limit applied when a statement was produced"],
   ["MaritalStatus", "Type 2 (history)", "A life event that may change risk; history preserved"]], [0.2, 0.2, 0.6]),
 P("Type 2 rows carry EffectiveFrom, EffectiveTo and IsCurrent. Fact loads use a **point-in-time lookup** (statement date BETWEEN EffectiveFrom AND EffectiveTo), so every statement links to the customer version that was valid at that moment. Applying the simulated October change feed created **574 new Type 2 versions** and **17 Type 1 corrections**. The April–September facts correctly remain attached to the original versions."),

 H1("5. Data Warehouse Implementation & ETL"),
 H2("5.1 Build scripts"),
 P("The warehouse is built by ten numbered T-SQL scripts plus a SQLCMD runner (`00_RUN_ALL_sqlcmd.sql`): database creation, staging tables, star-schema DDL with primary and foreign keys and the grain constraint, static dimension population, an optional BULK INSERT route (used to test without SSIS), the ETL procedures, the reporting procedures, validation queries, and the Part B extraction view."),
 H2("5.2 SSIS pipeline"),
 P("A master package runs two child packages. **01_Extract_To_Staging** truncates staging and runs four parallel Data Flows (Flat File Source → Row Count → OLE DB Destination fast-load). The file paths come from a project parameter, and error outputs are redirected to reject files. **02_Transform_Load_DW** chains Execute SQL Tasks that call the stored procedures in dependency order: DimCustomer → SCD changes → FactMonthlyStatement → FactCreditOutcome → reconciliation. A failure path writes to the audit log. Row counts and outcomes of every step are recorded in `EtlAuditLog`."),
 H2("5.3 Transformation rules and data quality"),
 T(["Issue found in source", "Volume", "Handling"], [
   ["Undocumented education codes (0, 4, 5, 6)", "468 customers", "Mapped to 'Unknown' / 'Other' in a single cleansing view"],
   ["Marital status 'na'", "54 customers", "Mapped to 'Unknown'"],
   ["Repayment status stored as text ('m+2', 'm-1')", "180,000 rows", "Parsed to an integer code and looked up in DimRepaymentStatus"],
   ["Negative bill amounts (credit balances)", "3,932 statements", "Kept (legitimate overpayment) and flagged with IsCreditBalance"],
   ["Status code 1 absent Apr–Aug, 3,688 rows in Sep", "Coding break", "Loaded as-is; documented as a caveat on every delinquency trend"],
   ["Non-numeric amounts (defensive)", "0 rows", "TRY_CAST; rejected rows counted in the audit log"]], [0.38, 0.17, 0.45]),
 H2("5.4 Reconciliation results"),
 T(["Check", "Source", "Warehouse", "Result"], [
   ["Statement rows", "180,000", "180,000", "PASS"], ["Total bill amount (NT$)", "8,095,850,136", "8,095,850,136", "PASS"],
   ["Total payment amount (NT$)", "949,541,777", "949,541,777", "PASS"], ["Outcome rows", "30,000", "30,000", "PASS"],
   ["Defaulters", "6,636", "6,636", "PASS"], ["Fact rows with unknown customer", "0", "0", "PASS"],
   ["Current customer versions", "30,000", "30,000", "PASS"]], [0.4, 0.22, 0.22, 0.16],
   "Table – Reconciliation produced by the prototype pipeline; `usp_Run_Reconciliation` performs the same checks in SQL Server."),
 P("Further integrity checks (script 08) confirm that the grain has no duplicates, that every customer has exactly one current version, and that no SCD validity windows overlap."),

 H1("6. Operational & Diagnostic Reporting (SSRS)"),
 P("Each report is backed by a parameterised stored procedure, which keeps the logic in the database, allows execution plans to be reused, and lets the same queries be tested in SSMS. Rates are always recalculated from their parts at every grouping level instead of being averaged."),
 H2("Report 1 – Portfolio Monthly Summary (descriptive; Q1, Q2)"),
 img("05_SSRS_Reports/expected_output_preview/report1_preview.png", "Figure 3 – Expected output of Report 1", 6.2),
 P("Parameters: from/to month. Content: KPI tiles, a balance column chart, delinquency and utilisation lines, and a monthly table with traffic-light formatting. **Insight:** the delinquency rate rose from 10.3% in April to 22.7% in September while utilisation rose from 23.2% to 30.6%, so customers are drawing more credit and paying later. Part of the September jump reflects the status-coding break noted in 5.3, and the report footnotes this."),
 H2("Report 2 – Delinquency by Segment (diagnostic; Q3, Q4)"),
 img("05_SSRS_Reports/expected_output_preview/report2_preview.png", "Figure 4 – Expected output of Report 2 (heat-map view of the drill-down matrix)", 5.4),
 P("Parameters: statement month and gender. A matrix grouped by Education, which drills down to Age Band, shows accounts, delinquency rate, severe delinquency, outstanding balance and **balance at risk**, with indicator icons. A drill-through action opens the customer history report. **Insight:** delinquency is highest for high-school-educated and younger customers, while the small 'Other' education group is consistently low."),
 H2("Report 3 – Default Driver Analysis (diagnostic; Q5, Q6)"),
 img("05_SSRS_Reports/expected_output_preview/report3_preview.png", "Figure 5 – Expected output of Report 3 for three of the six drivers", 6.4),
 P("A single *Driver* parameter switches the analysis between six candidate drivers. Bars above the portfolio default rate (22.1%) are coloured red, and a lift column quantifies each effect. **Insight:** repayment behaviour is by far the strongest driver: customers 3+ months late in September default at 71.9%, those 1–2 months late at 48.7%, and revolvers at only 12.8%. Credit limit has a clear inverse relationship (36.1% for limits under NT$50K vs 11.2% for NT$500K+), and customers over their limit default at 30.1%. This diagnosis motivates the predictive features used in Part B."),

 H1("7. BI Dashboard & Interactive Visualisation (Tableau)"),
 img("06_Tableau_Dashboard/dashboard_layout_preview.png", "Figure 6 – Dashboard layout, rendered from the prototype warehouse", 6.4),
 P("The *Credit Card Portfolio Risk Monitor* connects **live** to CreditRiskDW. It uses Tableau relationships rather than physical joins, so the two facts keep their own grain and are never double counted. It contains four KPI tiles with month-on-month change, a trend chart driven by a metric-switcher parameter, an education × age delinquency heat-map, default rate by repayment status, and default rate by a segment-switcher parameter. Interactivity includes global filters (month range, gender, limit band), a filter action from the heat-map to a customer detail table, highlight actions and contextual tooltips. Colour carries one consistent meaning (red = above the portfolio average), and chart titles state the insight rather than describe the chart."),

 H1("8. Technical Challenges"),
 B("**Wide source, monthly grain.** The public file stores six months as columns. Reshaping it into a normalised source (180,000 statement rows) was needed before a periodic-snapshot fact could be loaded, and the Part B view pivots it back with conditional aggregation.",
   "**Point-in-time SCD2 lookups.** A simple equality join on CustomerID would attach every statement to the *current* customer version. The fact load therefore uses a BETWEEN predicate on the validity window, and validation query 4 proves that no windows overlap.",
   "**Semi-additive measures in BI tools.** Tableau and SSRS sum by default, which would add balances across months. Ratios are built from summed parts, and a fixed level-of-detail calculation restricts balance KPIs to the latest month.",
   "**Status-coding inconsistency.** The September spike in code 1 was only found by profiling the fact table by month. It was documented rather than 'fixed', because altering source codes would hide a genuine data-lineage issue.",
   "**Re-runnability.** Early versions duplicated customers on a second run. The customer load now inserts only new business keys, SCD processing compares against current versions, and the facts use truncate-and-reload.",
   "**Environment constraints.** To test without SQL Server, the same logic was implemented as a Python/SQLite prototype. Keeping the two implementations aligned was extra work, but it gave independently verified expected results."),

 H1("9. Critical Evaluation of Design Trade-offs"),
 T(["Decision", "Alternative", "Why chosen", "Cost / risk"], [
   ["Star schema (denormalised dimensions)", "Snowflake (e.g. separate Education table)", "Fewer joins, simpler for BI users, faster aggregations", "Some redundancy in DimCustomer; acceptable at 30k rows"],
   ["Two fact tables at different grains", "One wide customer-level fact", "Keeps the atomic monthly grain; avoids repeating the default flag six times", "Users must understand drilling across facts"],
   ["Mixed SCD (0/1/2) on DimCustomer", "Type 1 everywhere", "Preserves the limit history needed for policy analysis", "More rows and more complex lookups"],
   ["Full refresh of facts", "Incremental (CDC/watermark) load", "The source is a closed six-month extract; full refresh is simpler and guarantees consistency", "Would not scale to a live system with years of history"],
   ["Set-based T-SQL called from SSIS (ELT)", "Native SSIS Lookup / SCD components", "Much faster; testable in SSMS; logic version-controlled", "Less visual; the SSIS SCD wizard is shown only as an optional variant"],
   ["Smart date key YYYYMMDD", "Pure surrogate integer", "Human-readable and easy to partition", "Embeds meaning in a key (a minor Kimball purist concern)"],
   ["All-VARCHAR staging", "Typed staging", "Never rejects raw rows; typing errors handled centrally with TRY_CAST", "Type issues surface later in the pipeline"],
   ["Simulated change feed for SCD demo", "No SCD demonstration", "Shows the SCD mechanics end to end", "Not real behaviour; clearly labelled and excluded from analysis"]],
   [0.22, 0.22, 0.3, 0.26]),
 P("The main limitation of the PoC is the data itself: six months of one issuer in 2005 is too narrow for trend forecasting, and the anonymised dataset has no product, channel or geography dimensions, which a production warehouse would need. Performance tuning (columnstore indexes, partitioning by month) was unnecessary at 180,000 rows, but would be the first step at production scale."),

 H1("10. Conclusion and Future Work"),
 P("The PoC shows that a compact star schema can answer every analytical question raised by the stakeholders, from monthly portfolio KPIs to the diagnosis of default drivers. The data is reconciled exactly to source, and it is served through parameterised SSRS reports and an interactive Tableau dashboard. The diagnostic findings (repayment delay, low limits and high utilisation as the main risk drivers) feed directly into the predictive modelling of Part B."),
 P("Future work: incremental loading with change data capture; an accumulating-snapshot fact for the collections workflow; additional dimensions (product, branch, channel); columnstore indexes and monthly partitioning; data-quality rules monitored in the audit log with alerting; and writing the Part B model scores back into the warehouse as a FactRiskScore table for the dashboard."),

 H1("References"),
 B("Kimball, R. and Ross, M. (2013) *The Data Warehouse Toolkit: The Definitive Guide to Dimensional Modeling*. 3rd edn. Indianapolis: Wiley.",
   "Yeh, I-C. and Lien, C-H. (2009) 'The comparisons of data mining techniques for the predictive accuracy of probability of default of credit card clients', *Expert Systems with Applications*, 36(2), pp. 2473–2480.",
   "Yeh, I-C. (2016) *Default of Credit Card Clients* [Dataset]. UCI Machine Learning Repository. Licence: CC BY 4.0.",
   "Microsoft (2024) *SQL Server Integration Services documentation*. Microsoft Learn.",
   "Microsoft (2024) *SQL Server Reporting Services documentation*. Microsoft Learn.",
   "Tableau Software (2024) *Relationships and the data model*. Tableau Help."),
 H1("Appendix – Note on authorship"),
 P("This is a personal portfolio project and is not submitted for academic credit. The design, code and this report were produced with the help of an AI assistant (Claude, Anthropic). All figures and numbers were generated by running the included code against the dataset. Before presenting this work as your own anywhere, review and understand every component and disclose the AI assistance."),
]
spec = {"footer": "Credit Card Portfolio Risk DW – Part A Milestone Report", "blocks": blocks}
(HERE / "spec.json").write_text(json.dumps(spec))
subprocess.run(["node", "/home/claude/P/tools/build_docx.js", str(HERE / "spec.json"), str(HERE / "PartA_Milestone_Report.docx")], check=True)
(HERE / "spec.json").unlink()
