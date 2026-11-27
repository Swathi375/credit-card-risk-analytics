/* =====================================================================
   09 Part B extraction: one row per customer, 24 features + target.
   Pivots the monthly snapshot fact back to a wide modelling table using
   conditional aggregation. Python reads this view (see notebook 01).
   ===================================================================== */
USE CreditRiskDW;
GO
CREATE OR ALTER VIEW dbo.vw_ML_CustomerFeatures AS
SELECT
    c.CustomerID,
    c.CreditLimit,
    c.Gender,
    c.Education,
    c.MaritalStatus,
    c.Age,
    MAX(CASE WHEN f.DateKey = 20050930 THEN rs.StatusCode END) AS PayStatus_Sep,
    MAX(CASE WHEN f.DateKey = 20050831 THEN rs.StatusCode END) AS PayStatus_Aug,
    MAX(CASE WHEN f.DateKey = 20050731 THEN rs.StatusCode END) AS PayStatus_Jul,
    MAX(CASE WHEN f.DateKey = 20050630 THEN rs.StatusCode END) AS PayStatus_Jun,
    MAX(CASE WHEN f.DateKey = 20050531 THEN rs.StatusCode END) AS PayStatus_May,
    MAX(CASE WHEN f.DateKey = 20050430 THEN rs.StatusCode END) AS PayStatus_Apr,
    MAX(CASE WHEN f.DateKey = 20050930 THEN f.BillAmount END)  AS Bill_Sep,
    MAX(CASE WHEN f.DateKey = 20050831 THEN f.BillAmount END)  AS Bill_Aug,
    MAX(CASE WHEN f.DateKey = 20050731 THEN f.BillAmount END)  AS Bill_Jul,
    MAX(CASE WHEN f.DateKey = 20050630 THEN f.BillAmount END)  AS Bill_Jun,
    MAX(CASE WHEN f.DateKey = 20050531 THEN f.BillAmount END)  AS Bill_May,
    MAX(CASE WHEN f.DateKey = 20050430 THEN f.BillAmount END)  AS Bill_Apr,
    MAX(CASE WHEN f.DateKey = 20050930 THEN f.PaymentAmount END) AS Pay_Sep,
    MAX(CASE WHEN f.DateKey = 20050831 THEN f.PaymentAmount END) AS Pay_Aug,
    MAX(CASE WHEN f.DateKey = 20050731 THEN f.PaymentAmount END) AS Pay_Jul,
    MAX(CASE WHEN f.DateKey = 20050630 THEN f.PaymentAmount END) AS Pay_Jun,
    MAX(CASE WHEN f.DateKey = 20050531 THEN f.PaymentAmount END) AS Pay_May,
    MAX(CASE WHEN f.DateKey = 20050430 THEN f.PaymentAmount END) AS Pay_Apr,
    MAX(CAST(o.DefaultFlag AS INT)) AS DefaultNextMonth
FROM dbo.FactCreditOutcome o
JOIN dbo.DimCustomer c          ON c.CustomerKey = o.CustomerKey
JOIN dbo.FactMonthlyStatement f ON f.CustomerKey = o.CustomerKey
JOIN dbo.DimRepaymentStatus rs  ON rs.RepaymentStatusKey = f.RepaymentStatusKey
GROUP BY c.CustomerID, c.CreditLimit, c.Gender, c.Education, c.MaritalStatus, c.Age;
GO
-- SELECT COUNT(*) FROM dbo.vw_ML_CustomerFeatures;   -- expect 30,000
