# Business Domain & Requirements Analysis

## 1. Business domain
A retail bank's **credit card portfolio**. The bank issues revolving credit cards and earns interest on balances that are carried over, but it loses the outstanding balance when a customer defaults. The data covers **30,000 cardholders** of a Taiwanese issuer over six monthly statement cycles (**April–September 2005**), together with whether each customer defaulted on the **October 2005** payment.

**Dataset:** Yeh, I-C. & Lien, C-H. (2009) *Default of Credit Card Clients*, UCI Machine Learning Repository, CC BY 4.0 (mirror used: github.com/RubixML/Credit). 24 attributes per customer: demographics, credit limit, six months of repayment status, bill amounts and payment amounts, and the default flag.

**Why this dataset fits the brief:** it is a public financial dataset; its monthly structure maps naturally onto a periodic-snapshot fact table; and it gives Part B a well-defined classification target (≥1,000 rows, ≥15 features).

## 2. Stakeholders
| Stakeholder | Role | Decisions supported |
|---|---|---|
| Chief Risk Officer (CRO) | Owns portfolio credit risk and loss appetite | Risk appetite, provisioning, credit policy changes |
| Collections Manager | Runs the arrears and recovery teams | Who to contact first, when to escalate |
| Credit Policy / Underwriting Lead | Sets credit limits and approval rules | Limit increases and decreases, segment-level policy |
| Finance Controller | Expected credit loss (IFRS 9) provisioning | Exposure at risk, loss forecasts |
| Marketing / Customer Value Lead | Cross-sell and limit-increase campaigns | Which segments are safe to target |

## 3. Strategic business vision
> *"Reduce credit losses by detecting deteriorating customers before they default, while keeping credit available to low-risk customers, using a single trusted source of portfolio data."*

Strategic objectives:
1. **One version of the truth** for portfolio KPIs, replacing spreadsheet extracts (the data warehouse).
2. **Early warning:** spot rising delinquency and utilisation month by month (SSRS, Tableau).
3. **Explain risk:** understand which segments and behaviours drive default (diagnostic reporting).
4. **Predict risk:** score each customer's probability of default next month (Part B).

## 4. Analytical questions
| # | Question | Stakeholder | Type | Measures / dimensions | Delivered in |
|---|---|---|---|---|---|
| Q1 | How have total outstanding balance, payments and utilisation changed month by month? | CRO, Finance | Descriptive | BillAmount, PaymentAmount, CreditLimitAmount × DimDate | SSRS Report 1, Tableau |
| Q2 | What share of accounts is delinquent each month, and is it rising? | CRO, Collections | Descriptive | IsDelinquent, StatementCount × DimDate | SSRS Report 1, Tableau |
| Q3 | Which customer segments (education, age, gender) have the highest delinquency in the latest month? | Collections, Credit Policy | Diagnostic | IsDelinquent × DimCustomer | SSRS Report 2 |
| Q4 | How much balance is held by delinquent customers (balance at risk)? | Finance | Descriptive | BillAmount where IsDelinquent = 1 | SSRS Report 2, Tableau |
| Q5 | How does the default rate vary with repayment status, credit limit and utilisation? | CRO, Credit Policy | Diagnostic | DefaultFlag × DimRepaymentStatus, CreditLimitBand, utilisation | SSRS Report 3, Tableau |
| Q6 | Do customers with lower credit limits default more, and does that hold at every level of delay? | Credit Policy | Diagnostic | DefaultFlag × CreditLimitBand × MaxMonthsPastDue6M | SSRS Report 3, Tableau |
| Q7 | What is one customer's full six-month repayment history? | Collections | Operational | All FactMonthlyStatement measures × DimCustomer | SSRS drill-through |
| Q8 | How did customers whose credit limit changed behave before and after? (SCD2 history) | Credit Policy | Diagnostic | DimCustomer versions | SQL / Tableau |
| Q9 | Which customers are most likely to default next month? | Collections | Predictive | vw_ML_CustomerFeatures | Part B |

## 5. KPIs
| KPI | Definition | Formula (warehouse) |
|---|---|---|
| Outstanding Balance | Total billed balance in the month | `SUM(BillAmount)` for one month (semi-additive) |
| Total Payments | Cash received in the month | `SUM(PaymentAmount)` |
| Utilisation Rate | Balance as a share of available credit | `SUM(BillAmount) / SUM(CreditLimitAmount)` |
| Payment-to-Balance Ratio | Repayment discipline | `SUM(PaymentAmount) / SUM(BillAmount where > 0)` |
| Delinquency Rate | Share of accounts at least 1 month late | `SUM(IsDelinquent) / SUM(StatementCount)` |
| Severe Delinquency Rate | Share of accounts 3+ months late | `COUNT(MonthsPastDue >= 3) / SUM(StatementCount)` |
| Balance at Risk | Balance owed by delinquent accounts | `SUM(BillAmount) WHERE IsDelinquent = 1` |
| Default Rate | Share of customers defaulting next month | `AVG(DefaultFlag)` on FactCreditOutcome |

## 6. Traceability: requirement → design
Every analytical question can be answered from the star schema without changing it. Q1–Q4 and Q7 use **FactMonthlyStatement**. Q5, Q6 and Q9 use **FactCreditOutcome**. Q8 relies on the **SCD Type 2** design of DimCustomer.

## 7. Scope and assumptions
- The PoC covers a closed six-month window, so the ETL is a full refresh (see trade-offs in the report).
- `customer_changes_2005_10.csv` is a **simulated** change feed, used only to demonstrate SCD processing. It does not affect any reported Apr–Sep figure.
- Amounts are in New Taiwan Dollars (NT$).
