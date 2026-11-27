# Part 1 Presentation – Data Warehouse PoC (target 6 minutes)

| # | Slide | Show | Say (summary) | Time |
|---|---|---|---|---|
| 1 | Title | Project name, your name | "A proof-of-concept warehouse for a credit card portfolio, built to help a bank catch customers before they default." | 0:15 |
| 2 | Business problem & stakeholders | Stakeholder table, vision statement | Losses come from defaults; the CRO, Collections and Credit Policy need one trusted view of portfolio risk. | 0:40 |
| 3 | Data & analytical questions | 30,000 customers × 6 months; Q1–Q9 | Public UCI dataset reshaped into an operational source; nine questions drive the design. | 0:35 |
| 4 | Architecture | architecture.png | Source → all-VARCHAR staging → star schema → SSRS / Tableau / Python. SSIS orchestrates, T-SQL transforms. | 0:40 |
| 5 | Star schema | star_schema.png | Grain = customer × month; second fact for the default outcome; additive vs semi-additive; SCD 0/1/2 on DimCustomer. | 1:00 |
| 6 | ETL & data quality | SSIS control flow screenshot + DQ table | Four data flows, five SQL tasks, audit log, reconciliation all PASS; status-coding break found during profiling. | 0:50 |
| 7 | SSRS reports | Screenshots of Reports 1–3 | Descriptive monthly trend; diagnostic segment drill-down; driver report: 3+ months late gives 72% default vs 13% for revolvers. | 1:00 |
| 8 | Tableau live demo | Dashboard | Click a heat-map cell → customer list; switch the metric parameter. | 0:45 |
| 9 | Trade-offs & next steps | Trade-off table (3 rows) | Full refresh vs incremental, ELT vs SSIS components, star vs snowflake; next: CDC, columnstore, write back model scores. | 0:30 |

## Likely questions and model answers
- **Why is BillAmount semi-additive?** It is a balance at a point in time. Summing September and August balances double counts the same debt. It is summed across customers within one month only.
- **Why two fact tables?** Default happens once per customer, after the statements. On the monthly fact it would repeat six times and inflate default counts.
- **How do you know the load is correct?** Seven reconciliation checks (row counts, NT$ totals, defaulters, orphan keys, current versions) plus grain and SCD integrity queries. All pass.
- **Why SCD Type 2 on credit limit?** Limit changes are risk decisions. To judge them you need to know which limit applied when each statement was produced, so the fact uses a point-in-time lookup.
- **What would change in production?** Incremental CDC loads, monthly partitioning, columnstore indexes, a scheduled SQL Agent job, alerting on FAIL rows in the audit log.
