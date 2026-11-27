/* =====================================================================
   08 Validation & data quality checks (screenshot results for the report)
   ===================================================================== */
USE CreditRiskDW;
GO
-- 1. Row counts per table
SELECT 'DimDate' AS TableName, COUNT(*) AS [Rows] FROM dbo.DimDate
UNION ALL SELECT 'DimCustomer', COUNT(*) FROM dbo.DimCustomer
UNION ALL SELECT 'DimRepaymentStatus', COUNT(*) FROM dbo.DimRepaymentStatus
UNION ALL SELECT 'FactMonthlyStatement', COUNT(*) FROM dbo.FactMonthlyStatement
UNION ALL SELECT 'FactCreditOutcome', COUNT(*) FROM dbo.FactCreditOutcome;

-- 2. Grain check: must return 0 rows
SELECT CustomerKey, DateKey, COUNT(*) AS Dupes
FROM dbo.FactMonthlyStatement GROUP BY CustomerKey, DateKey HAVING COUNT(*) > 1;

-- 3. SCD2 integrity: every customer has exactly one current row (must return 0 rows)
SELECT CustomerID, SUM(CAST(IsCurrent AS INT)) AS CurrentRows
FROM dbo.DimCustomer WHERE CustomerKey > 0 GROUP BY CustomerID HAVING SUM(CAST(IsCurrent AS INT)) <> 1;

-- 4. SCD2 integrity: no overlapping validity windows (must return 0 rows)
SELECT a.CustomerID, a.CustomerKey, b.CustomerKey
FROM dbo.DimCustomer a JOIN dbo.DimCustomer b
  ON a.CustomerID = b.CustomerID AND a.CustomerKey < b.CustomerKey
 AND a.EffectiveFrom <= b.EffectiveTo AND b.EffectiveFrom <= a.EffectiveTo;

-- 5. Example SCD2 history for one changed customer
SELECT TOP (10) CustomerID, CustomerKey, CreditLimit, MaritalStatus, EffectiveFrom, EffectiveTo, IsCurrent
FROM dbo.DimCustomer
WHERE CustomerID IN (SELECT CustomerID FROM dbo.DimCustomer GROUP BY CustomerID HAVING COUNT(*) > 1)
ORDER BY CustomerID, EffectiveFrom;

-- 6. Unknown-member usage (should be 0 for this dataset)
SELECT SUM(CASE WHEN CustomerKey = -1 THEN 1 ELSE 0 END)        AS UnknownCustomer,
       SUM(CASE WHEN RepaymentStatusKey = -1 THEN 1 ELSE 0 END) AS UnknownStatus,
       SUM(CASE WHEN DateKey = -1 THEN 1 ELSE 0 END)            AS UnknownDate
FROM dbo.FactMonthlyStatement;

-- 7. Data quality profile of cleansed attributes
SELECT Education, COUNT(*) AS Customers FROM dbo.DimCustomer WHERE IsCurrent = 1 GROUP BY Education;
SELECT MaritalStatus, COUNT(*) AS Customers FROM dbo.DimCustomer WHERE IsCurrent = 1 GROUP BY MaritalStatus;
SELECT SUM(CAST(IsCreditBalance AS INT)) AS StatementsWithCreditBalance FROM dbo.FactMonthlyStatement;

-- 8. Reconciliation + audit trail
EXEC dbo.usp_Run_Reconciliation;
SELECT * FROM dbo.EtlAuditLog ORDER BY AuditID DESC;
GO
