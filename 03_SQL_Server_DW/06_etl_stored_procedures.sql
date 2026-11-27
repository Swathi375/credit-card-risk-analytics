/* =====================================================================
   06 ETL transform & load procedures (called by SSIS Execute SQL Tasks)
   Order: usp_Load_DimCustomer -> usp_Apply_CustomerChanges
          -> usp_Load_FactMonthlyStatement -> usp_Load_FactCreditOutcome
          -> usp_Run_Reconciliation
   usp_Run_FullETL runs them all (for testing without SSIS).
   ===================================================================== */
USE CreditRiskDW;
GO

/* ---------- Helper: credit limit banding (used by load and change procedures) ---------- */
CREATE OR ALTER FUNCTION dbo.fn_CreditLimitBand (@limit DECIMAL(12,2))
RETURNS VARCHAR(15)
WITH SCHEMABINDING
AS
BEGIN
    RETURN CASE WHEN @limit IS NULL      THEN 'Unknown'
                WHEN @limit <  50000     THEN '1. < 50K'
                WHEN @limit < 100000     THEN '2. 50K-99K'
                WHEN @limit < 200000     THEN '3. 100K-199K'
                WHEN @limit < 500000     THEN '4. 200K-499K'
                ELSE '5. 500K+' END;
END;
GO

/* ---------- Cleansing views: one place for all business rules ---------- */
CREATE OR ALTER VIEW dbo.vw_stg_CustomerClean AS
SELECT
    LTRIM(RTRIM(s.customer_id)) AS CustomerID,
    CASE LOWER(s.gender) WHEN 'female' THEN 'Female' WHEN 'male' THEN 'Male' ELSE 'Unknown' END AS Gender,
    CASE LOWER(s.education)
         WHEN 'grad' THEN 'Graduate School' WHEN 'uni' THEN 'University' WHEN 'hs' THEN 'High School'
         WHEN 'other1' THEN 'Other' WHEN 'other2' THEN 'Other' WHEN 'other3' THEN 'Other'
         ELSE 'Unknown' END AS Education,                 -- undocumented code '0' -> Unknown
    CASE LOWER(s.marital_status)
         WHEN 'married' THEN 'Married' WHEN 'single' THEN 'Single' WHEN 'other' THEN 'Other'
         ELSE 'Unknown' END AS MaritalStatus,             -- 'na' -> Unknown
    TRY_CAST(s.age AS TINYINT) AS Age,
    CASE WHEN TRY_CAST(s.age AS INT) <= 25 THEN '21-25' WHEN TRY_CAST(s.age AS INT) <= 35 THEN '26-35'
         WHEN TRY_CAST(s.age AS INT) <= 45 THEN '36-45' WHEN TRY_CAST(s.age AS INT) <= 55 THEN '46-55'
         WHEN TRY_CAST(s.age AS INT) IS NULL THEN 'Unknown' ELSE '56+' END AS AgeBand,
    TRY_CAST(s.credit_limit AS DECIMAL(12,2)) AS CreditLimit,
    dbo.fn_CreditLimitBand(TRY_CAST(s.credit_limit AS DECIMAL(12,2))) AS CreditLimitBand
FROM CreditRisk_Staging.dbo.stg_Customer AS s;
GO

CREATE OR ALTER VIEW dbo.vw_stg_CustomerChangeClean AS
SELECT
    LTRIM(RTRIM(s.customer_id)) AS CustomerID,
    CASE LOWER(s.education)
         WHEN 'grad' THEN 'Graduate School' WHEN 'uni' THEN 'University' WHEN 'hs' THEN 'High School'
         WHEN 'other1' THEN 'Other' WHEN 'other2' THEN 'Other' WHEN 'other3' THEN 'Other'
         ELSE 'Unknown' END AS Education,
    CASE LOWER(s.marital_status)
         WHEN 'married' THEN 'Married' WHEN 'single' THEN 'Single' WHEN 'other' THEN 'Other'
         ELSE 'Unknown' END AS MaritalStatus,
    TRY_CAST(s.credit_limit AS DECIMAL(12,2)) AS CreditLimit,
    TRY_CAST(s.change_effective_date AS DATE) AS EffectiveDate
FROM CreditRisk_Staging.dbo.stg_CustomerChange AS s;
GO

/* ---------- 1. DimCustomer initial / incremental insert of NEW customers ---------- */
CREATE OR ALTER PROCEDURE dbo.usp_Load_DimCustomer
AS
BEGIN
    SET NOCOUNT ON;
    INSERT dbo.DimCustomer (CustomerID, Gender, Education, MaritalStatus, Age, AgeBand,
                            CreditLimit, CreditLimitBand, EffectiveFrom, EffectiveTo, IsCurrent)
    SELECT c.CustomerID, c.Gender, c.Education, c.MaritalStatus, c.Age, c.AgeBand,
           c.CreditLimit, c.CreditLimitBand, '2005-04-01', '9999-12-31', 1
    FROM dbo.vw_stg_CustomerClean AS c
    WHERE NOT EXISTS (SELECT 1 FROM dbo.DimCustomer d WHERE d.CustomerID = c.CustomerID);  -- re-runnable

    INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status]) VALUES ('Load DimCustomer (new customers)', @@ROWCOUNT, 'OK');
END;
GO

/* ---------- 2. Slowly changing dimension processing ----------
   Type 1 : Education  -> overwrite on ALL versions (it is a correction, history not needed)
   Type 2 : CreditLimit, MaritalStatus -> expire current version, insert new version
   Type 0 : Gender     -> never changes                                                  */
CREATE OR ALTER PROCEDURE dbo.usp_Apply_CustomerChanges
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @t1 INT, @t2 INT;

    BEGIN TRANSACTION;

    -- Type 1
    UPDATE d
       SET d.Education = ch.Education
    FROM dbo.DimCustomer AS d
    JOIN dbo.vw_stg_CustomerChangeClean AS ch ON ch.CustomerID = d.CustomerID
    WHERE d.Education <> ch.Education;
    SET @t1 = @@ROWCOUNT;

    -- Type 2: find changed customers
    SELECT d.CustomerKey, ch.CustomerID, ch.CreditLimit, ch.MaritalStatus, ch.EffectiveDate
    INTO #changed
    FROM dbo.DimCustomer AS d
    JOIN dbo.vw_stg_CustomerChangeClean AS ch ON ch.CustomerID = d.CustomerID
    WHERE d.IsCurrent = 1
      AND (ISNULL(d.CreditLimit, -1) <> ISNULL(ch.CreditLimit, -1) OR d.MaritalStatus <> ch.MaritalStatus);

    -- expire the current version
    UPDATE d
       SET d.EffectiveTo = DATEADD(DAY, -1, c.EffectiveDate),
           d.IsCurrent   = 0
    FROM dbo.DimCustomer AS d
    JOIN #changed AS c ON c.CustomerKey = d.CustomerKey;

    -- insert the new version (copy unchanged attributes from the expired row)
    INSERT dbo.DimCustomer (CustomerID, Gender, Education, MaritalStatus, Age, AgeBand,
                            CreditLimit, CreditLimitBand, EffectiveFrom, EffectiveTo, IsCurrent)
    SELECT d.CustomerID, d.Gender, d.Education, c.MaritalStatus, d.Age, d.AgeBand,
           c.CreditLimit, dbo.fn_CreditLimitBand(c.CreditLimit), c.EffectiveDate, '9999-12-31', 1
    FROM #changed AS c
    JOIN dbo.DimCustomer AS d ON d.CustomerKey = c.CustomerKey;
    SET @t2 = @@ROWCOUNT;

    COMMIT TRANSACTION;

    INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status]) VALUES
        ('SCD Type 1 updates (Education)', @t1, 'OK'),
        ('SCD Type 2 new versions (CreditLimit/Marital)', @t2, 'OK');
END;
GO

/* ---------- 3. FactMonthlyStatement (full refresh) ---------- */
CREATE OR ALTER PROCEDURE dbo.usp_Load_FactMonthlyStatement
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @rejects INT;

    TRUNCATE TABLE dbo.FactMonthlyStatement;   -- full refresh: source is a closed 6-month extract

    ;WITH src AS (
        SELECT LTRIM(RTRIM(s.customer_id))                                        AS CustomerID,
               TRY_CAST(s.statement_date AS DATE)                                 AS StatementDate,
               TRY_CAST(REPLACE(REPLACE(s.repayment_status, 'm', ''), '+', '') AS SMALLINT) AS StatusCode,
               TRY_CAST(s.bill_amount    AS DECIMAL(14,2))                        AS BillAmount,
               TRY_CAST(s.payment_amount AS DECIMAL(14,2))                        AS PaymentAmount
        FROM CreditRisk_Staging.dbo.stg_MonthlyStatement AS s
    )
    INSERT dbo.FactMonthlyStatement (DateKey, CustomerKey, RepaymentStatusKey, BillAmount, PaymentAmount,
                                     CreditLimitAmount, MonthsPastDue, IsDelinquent, IsCreditBalance, StatementCount)
    SELECT ISNULL(dd.DateKey, -1),
           ISNULL(dc.CustomerKey, -1),
           ISNULL(rs.RepaymentStatusKey, -1),
           src.BillAmount,
           src.PaymentAmount,
           dc.CreditLimit,                                                 -- limit in force that month
           CASE WHEN src.StatusCode > 0 THEN src.StatusCode ELSE 0 END,
           ISNULL(rs.IsDelinquent, 0),
           CASE WHEN src.BillAmount < 0 THEN 1 ELSE 0 END,
           1
    FROM src
    LEFT JOIN dbo.DimDate AS dd            ON dd.FullDate = src.StatementDate
    LEFT JOIN dbo.DimRepaymentStatus AS rs ON rs.StatusCode = src.StatusCode
    LEFT JOIN dbo.DimCustomer AS dc        ON dc.CustomerID = src.CustomerID
                                          AND src.StatementDate BETWEEN dc.EffectiveFrom AND dc.EffectiveTo  -- point-in-time SCD2 lookup
    WHERE src.BillAmount IS NOT NULL AND src.PaymentAmount IS NOT NULL;

    INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status]) VALUES ('Load FactMonthlyStatement', @@ROWCOUNT, 'OK');

    SELECT @rejects = COUNT(*) FROM CreditRisk_Staging.dbo.stg_MonthlyStatement
    WHERE TRY_CAST(bill_amount AS DECIMAL(14,2)) IS NULL OR TRY_CAST(payment_amount AS DECIMAL(14,2)) IS NULL;
    INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status])
    VALUES ('Rejected statement rows (non-numeric amounts)', @rejects, CASE WHEN @rejects = 0 THEN 'OK' ELSE 'WARN' END);
END;
GO

/* ---------- 4. FactCreditOutcome (full refresh, depends on FactMonthlyStatement) ---------- */
CREATE OR ALTER PROCEDURE dbo.usp_Load_FactCreditOutcome
AS
BEGIN
    SET NOCOUNT ON;
    TRUNCATE TABLE dbo.FactCreditOutcome;

    ;WITH agg AS (
        SELECT f.CustomerKey,
               MAX(f.MonthsPastDue)                                         AS MaxMonthsPastDue6M,
               SUM(CAST(f.IsDelinquent AS TINYINT))                         AS DelinquentMonths6M,
               SUM(f.PaymentAmount)                                         AS TotalPayment6M,
               MAX(CASE WHEN f.DateKey = 20050930 THEN f.BillAmount END)        AS LatestBillAmount,
               MAX(CASE WHEN f.DateKey = 20050930 THEN f.CreditLimitAmount END) AS CreditLimitAmount
        FROM dbo.FactMonthlyStatement AS f
        GROUP BY f.CustomerKey
    )
    INSERT dbo.FactCreditOutcome (ObservationDateKey, CustomerKey, DefaultFlag, LatestBillAmount, CreditLimitAmount,
                                  MaxMonthsPastDue6M, DelinquentMonths6M, TotalPayment6M, CustomerCount)
    SELECT ISNULL(dd.DateKey, -1),
           dc.CustomerKey,
           CASE WHEN LOWER(o.default_next_month) = 'yes' THEN 1 ELSE 0 END,
           ISNULL(a.LatestBillAmount, 0), a.CreditLimitAmount,
           a.MaxMonthsPastDue6M, a.DelinquentMonths6M, a.TotalPayment6M, 1
    FROM CreditRisk_Staging.dbo.stg_DefaultOutcome AS o
    JOIN dbo.DimCustomer AS dc ON dc.CustomerID = LTRIM(RTRIM(o.customer_id))
                              AND '2005-09-30' BETWEEN dc.EffectiveFrom AND dc.EffectiveTo  -- version at last statement
    JOIN agg AS a ON a.CustomerKey = dc.CustomerKey
    LEFT JOIN dbo.DimDate AS dd ON dd.FullDate = TRY_CAST(o.observation_date AS DATE);

    INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status]) VALUES ('Load FactCreditOutcome', @@ROWCOUNT, 'OK');
END;
GO

/* ---------- 5. Reconciliation: source vs warehouse ---------- */
CREATE OR ALTER PROCEDURE dbo.usp_Run_Reconciliation
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @r TABLE (CheckName VARCHAR(60), Expected DECIMAL(18,2), Actual DECIMAL(18,2));

    INSERT @r SELECT 'Statement rows', (SELECT COUNT(*) FROM CreditRisk_Staging.dbo.stg_MonthlyStatement),
                                       (SELECT COUNT(*) FROM dbo.FactMonthlyStatement);
    INSERT @r SELECT 'Bill amount total', (SELECT SUM(TRY_CAST(bill_amount AS DECIMAL(18,2))) FROM CreditRisk_Staging.dbo.stg_MonthlyStatement),
                                          (SELECT SUM(BillAmount) FROM dbo.FactMonthlyStatement);
    INSERT @r SELECT 'Payment amount total', (SELECT SUM(TRY_CAST(payment_amount AS DECIMAL(18,2))) FROM CreditRisk_Staging.dbo.stg_MonthlyStatement),
                                             (SELECT SUM(PaymentAmount) FROM dbo.FactMonthlyStatement);
    INSERT @r SELECT 'Outcome rows', (SELECT COUNT(*) FROM CreditRisk_Staging.dbo.stg_DefaultOutcome),
                                     (SELECT COUNT(*) FROM dbo.FactCreditOutcome);
    INSERT @r SELECT 'Defaults', (SELECT COUNT(*) FROM CreditRisk_Staging.dbo.stg_DefaultOutcome WHERE default_next_month = 'yes'),
                                 (SELECT SUM(CAST(DefaultFlag AS INT)) FROM dbo.FactCreditOutcome);
    INSERT @r SELECT 'Unknown customer keys in fact', 0, (SELECT COUNT(*) FROM dbo.FactMonthlyStatement WHERE CustomerKey = -1);
    INSERT @r SELECT 'Current customer versions', (SELECT COUNT(DISTINCT customer_id) FROM CreditRisk_Staging.dbo.stg_Customer),
                                                  (SELECT COUNT(*) FROM dbo.DimCustomer WHERE IsCurrent = 1 AND CustomerKey > 0);

    INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status])
    SELECT 'Check: ' + CheckName, NULL, CASE WHEN Expected = Actual THEN 'PASS' ELSE 'FAIL' END FROM @r;

    SELECT CheckName, Expected, Actual, CASE WHEN Expected = Actual THEN 'PASS' ELSE 'FAIL' END AS Result FROM @r;
END;
GO

/* ---------- Master procedure (used when testing without SSIS) ---------- */
CREATE OR ALTER PROCEDURE dbo.usp_Run_FullETL
AS
BEGIN
    SET NOCOUNT ON;
    EXEC dbo.usp_Load_DimCustomer;
    EXEC dbo.usp_Apply_CustomerChanges;
    EXEC dbo.usp_Load_FactMonthlyStatement;
    EXEC dbo.usp_Load_FactCreditOutcome;
    EXEC dbo.usp_Run_Reconciliation;
END;
GO
