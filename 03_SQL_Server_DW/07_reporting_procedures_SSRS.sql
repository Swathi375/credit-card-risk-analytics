/* =====================================================================
   07 Reporting layer for SSRS (stored procedures = SSRS datasets)
   Report 1  rpt_PortfolioMonthlySummary    DESCRIPTIVE  - what happened each month?
   Report 2  rpt_DelinquencyBySegment        DIAGNOSTIC   - where is delinquency concentrated?
   Report 3  rpt_DefaultDriverAnalysis       DIAGNOSTIC   - why do customers default?
   Drill-through  rpt_CustomerStatementHistory (target of Report 2 & 3 drill-through)
   Parameter lists: rpt_param_StatementMonths, rpt_param_Drivers
   ===================================================================== */
USE CreditRiskDW;
GO

/* ---------- Parameter lists ---------- */
CREATE OR ALTER PROCEDURE dbo.rpt_param_StatementMonths
AS
SELECT DISTINCT d.DateKey, d.YearMonth, CONCAT(d.MonthName, ' ', d.[Year]) AS MonthLabel
FROM dbo.FactMonthlyStatement f
JOIN dbo.DimDate d ON d.DateKey = f.DateKey
ORDER BY d.DateKey;
GO
CREATE OR ALTER PROCEDURE dbo.rpt_param_Drivers
AS
SELECT v.DriverName FROM (VALUES ('Repayment Status (Sep-2005)'), ('Max Months Past Due (6M)'),
                                 ('Credit Limit Band'), ('Utilisation Band'), ('Education'), ('Age Band')) v(DriverName);
GO

/* ---------- Report 1: Portfolio Monthly Summary (descriptive) ----------
   NOTE: BillAmount is semi-additive. It is summed ACROSS CUSTOMERS within a month
   (valid) and never across months. Utilisation is computed from the parts.      */
CREATE OR ALTER PROCEDURE dbo.rpt_PortfolioMonthlySummary
    @FromDateKey INT = 20050430,
    @ToDateKey   INT = 20050930
AS
BEGIN
    SET NOCOUNT ON;
    SELECT d.DateKey, d.YearMonth, d.MonthShort,
           SUM(f.StatementCount)                                                AS Accounts,
           SUM(CASE WHEN rs.StatusCode <> -2 THEN 1 ELSE 0 END)                 AS ActiveAccounts,
           SUM(f.BillAmount)                                                    AS TotalOutstandingBalance,
           SUM(f.PaymentAmount)                                                 AS TotalPayments,
           SUM(f.CreditLimitAmount)                                             AS TotalCreditLimit,
           CAST(SUM(f.BillAmount) / NULLIF(SUM(f.CreditLimitAmount), 0) AS DECIMAL(9,4))       AS UtilisationRate,
           CAST(SUM(f.PaymentAmount) / NULLIF(SUM(CASE WHEN f.BillAmount > 0 THEN f.BillAmount END), 0) AS DECIMAL(9,4)) AS PaymentToBalanceRatio,
           SUM(CAST(f.IsDelinquent AS INT))                                     AS DelinquentAccounts,
           CAST(AVG(CAST(f.IsDelinquent AS DECIMAL(9,4))) AS DECIMAL(9,4))      AS DelinquencyRate,
           SUM(CASE WHEN f.MonthsPastDue >= 3 THEN 1 ELSE 0 END)                AS SevereDelinquentAccounts
    FROM dbo.FactMonthlyStatement f
    JOIN dbo.DimDate d             ON d.DateKey = f.DateKey
    JOIN dbo.DimRepaymentStatus rs ON rs.RepaymentStatusKey = f.RepaymentStatusKey
    WHERE f.DateKey BETWEEN @FromDateKey AND @ToDateKey
    GROUP BY d.DateKey, d.YearMonth, d.MonthShort
    ORDER BY d.DateKey;
END;
GO

/* ---------- Report 2: Delinquency by Segment (diagnostic, drill-down Education > Age Band) ---------- */
CREATE OR ALTER PROCEDURE dbo.rpt_DelinquencyBySegment
    @StatementDateKey INT = 20050930,
    @Gender           VARCHAR(10) = 'All'
AS
BEGIN
    SET NOCOUNT ON;
    SELECT c.Education, c.AgeBand, c.Gender,
           SUM(f.StatementCount)                                            AS Accounts,
           SUM(CAST(f.IsDelinquent AS INT))                                 AS DelinquentAccounts,
           SUM(CASE WHEN f.MonthsPastDue >= 3 THEN 1 ELSE 0 END)            AS SevereDelinquent,
           SUM(f.BillAmount)                                                AS OutstandingBalance,
           SUM(CASE WHEN f.IsDelinquent = 1 THEN f.BillAmount ELSE 0 END)   AS BalanceAtRisk,
           SUM(f.CreditLimitAmount)                                         AS CreditLimit
    FROM dbo.FactMonthlyStatement f
    JOIN dbo.DimCustomer c ON c.CustomerKey = f.CustomerKey
    WHERE f.DateKey = @StatementDateKey
      AND (@Gender = 'All' OR c.Gender = @Gender)
    GROUP BY c.Education, c.AgeBand, c.Gender;
    -- Rates (DelinquentAccounts / Accounts) are computed in SSRS at every group level,
    -- because a ratio must be recalculated from its parts, not averaged.
END;
GO

/* ---------- Report 3: Default Driver Analysis (diagnostic) ---------- */
CREATE OR ALTER PROCEDURE dbo.rpt_DefaultDriverAnalysis
    @Driver VARCHAR(40) = 'Repayment Status (Sep-2005)'
AS
BEGIN
    SET NOCOUNT ON;
    ;WITH base AS (
        SELECT o.CustomerKey, o.DefaultFlag, o.LatestBillAmount, o.CreditLimitAmount,
               o.MaxMonthsPastDue6M, c.Education, c.AgeBand, c.CreditLimitBand,
               rs.StatusGroup, rs.StatusCode,
               CASE WHEN o.LatestBillAmount / NULLIF(o.CreditLimitAmount, 0) <  0.10 THEN '1. < 10%'
                    WHEN o.LatestBillAmount / NULLIF(o.CreditLimitAmount, 0) <  0.50 THEN '2. 10-49%'
                    WHEN o.LatestBillAmount / NULLIF(o.CreditLimitAmount, 0) <  0.80 THEN '3. 50-79%'
                    WHEN o.LatestBillAmount / NULLIF(o.CreditLimitAmount, 0) <= 1.00 THEN '4. 80-100%'
                    ELSE '5. Over limit' END AS UtilisationBand
        FROM dbo.FactCreditOutcome o
        JOIN dbo.DimCustomer c ON c.CustomerKey = o.CustomerKey
        JOIN dbo.FactMonthlyStatement f ON f.CustomerKey = o.CustomerKey AND f.DateKey = 20050930
        JOIN dbo.DimRepaymentStatus rs ON rs.RepaymentStatusKey = f.RepaymentStatusKey
    )
    SELECT CASE @Driver
               WHEN 'Repayment Status (Sep-2005)' THEN StatusGroup
               WHEN 'Max Months Past Due (6M)'    THEN CASE WHEN MaxMonthsPastDue6M >= 3 THEN '3+ months'
                                                            ELSE CONCAT(MaxMonthsPastDue6M, ' month(s)') END
               WHEN 'Credit Limit Band'           THEN CreditLimitBand
               WHEN 'Utilisation Band'            THEN UtilisationBand
               WHEN 'Education'                   THEN Education
               WHEN 'Age Band'                    THEN AgeBand
           END                                          AS DriverValue,
           COUNT(*)                                     AS Customers,
           SUM(CAST(DefaultFlag AS INT))                AS Defaulters,
           CAST(AVG(CAST(DefaultFlag AS DECIMAL(9,4))) AS DECIMAL(9,4)) AS DefaultRate,
           CAST((SELECT AVG(CAST(DefaultFlag AS DECIMAL(9,4))) FROM dbo.FactCreditOutcome) AS DECIMAL(9,4)) AS PortfolioDefaultRate,
           SUM(CASE WHEN DefaultFlag = 1 THEN LatestBillAmount ELSE 0 END) AS ExposureOfDefaulters
    FROM base
    GROUP BY CASE @Driver
               WHEN 'Repayment Status (Sep-2005)' THEN StatusGroup
               WHEN 'Max Months Past Due (6M)'    THEN CASE WHEN MaxMonthsPastDue6M >= 3 THEN '3+ months'
                                                            ELSE CONCAT(MaxMonthsPastDue6M, ' month(s)') END
               WHEN 'Credit Limit Band'           THEN CreditLimitBand
               WHEN 'Utilisation Band'            THEN UtilisationBand
               WHEN 'Education'                   THEN Education
               WHEN 'Age Band'                    THEN AgeBand
             END
    ORDER BY DriverValue;
END;
GO

/* ---------- Drill-through: one customer's six-month history ---------- */
CREATE OR ALTER PROCEDURE dbo.rpt_CustomerStatementHistory
    @CustomerID VARCHAR(20)
AS
BEGIN
    SET NOCOUNT ON;
    SELECT c.CustomerID, c.Gender, c.Education, c.MaritalStatus, c.Age,
           c.CustomerKey, c.EffectiveFrom, c.EffectiveTo, c.IsCurrent,
           d.YearMonth, rs.StatusDescription, f.BillAmount, f.PaymentAmount,
           f.CreditLimitAmount, f.MonthsPastDue
    FROM dbo.FactMonthlyStatement f
    JOIN dbo.DimCustomer c         ON c.CustomerKey = f.CustomerKey
    JOIN dbo.DimDate d             ON d.DateKey = f.DateKey
    JOIN dbo.DimRepaymentStatus rs ON rs.RepaymentStatusKey = f.RepaymentStatusKey
    WHERE c.CustomerID = @CustomerID
    ORDER BY d.DateKey;
END;
GO

/* ---------- Flattened view for ad-hoc analysis (optional for Tableau) ---------- */
CREATE OR ALTER VIEW dbo.vw_StatementAnalysis AS
SELECT f.StatementFactID, d.FullDate AS StatementDate, d.YearMonth, d.MonthShort, d.[Quarter],
       c.CustomerID, c.Gender, c.Education, c.MaritalStatus, c.Age, c.AgeBand, c.CreditLimitBand,
       rs.StatusCode, rs.StatusDescription, rs.StatusGroup,
       f.BillAmount, f.PaymentAmount, f.CreditLimitAmount, f.MonthsPastDue,
       f.IsDelinquent, f.IsCreditBalance, f.StatementCount
FROM dbo.FactMonthlyStatement f
JOIN dbo.DimDate d             ON d.DateKey = f.DateKey
JOIN dbo.DimCustomer c         ON c.CustomerKey = f.CustomerKey
JOIN dbo.DimRepaymentStatus rs ON rs.RepaymentStatusKey = f.RepaymentStatusKey;
GO
