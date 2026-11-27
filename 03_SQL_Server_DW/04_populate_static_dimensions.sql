/* =====================================================================
   04 Static dimensions: DimDate (2005-2006 daily calendar) and DimRepaymentStatus
   ===================================================================== */
USE CreditRiskDW;
GO
SET DATEFIRST 1;   -- Monday = 1
DELETE FROM dbo.DimDate WHERE DateKey <> -1;

DECLARE @d DATE = '2005-01-01', @end DATE = '2006-12-31';
WHILE @d <= @end
BEGIN
    INSERT dbo.DimDate (DateKey, FullDate, DayOfMonth, DayName, MonthNumber, MonthName, MonthShort,
                        YearMonth, [Quarter], QuarterName, [Year], IsMonthEnd, IsWeekend)
    VALUES (CONVERT(INT, FORMAT(@d, 'yyyyMMdd')), @d, DAY(@d), DATENAME(WEEKDAY, @d),
            MONTH(@d), DATENAME(MONTH, @d), LEFT(DATENAME(MONTH, @d), 3),
            FORMAT(@d, 'yyyy-MM'), DATEPART(QUARTER, @d), CONCAT('Q', DATEPART(QUARTER, @d)), YEAR(@d),
            CASE WHEN @d = EOMONTH(@d) THEN 1 ELSE 0 END,
            CASE WHEN DATEPART(WEEKDAY, @d) IN (6, 7) THEN 1 ELSE 0 END);
    SET @d = DATEADD(DAY, 1, @d);
END;
GO

DELETE FROM dbo.DimRepaymentStatus WHERE RepaymentStatusKey <> -1;
INSERT dbo.DimRepaymentStatus (RepaymentStatusKey, StatusCode, StatusDescription, StatusGroup, IsDelinquent) VALUES
 ( 1, -2, 'No consumption (card not used)',  'Inactive',                      0),
 ( 2, -1, 'Paid in full',                    'Paid in Full',                  0),
 ( 3,  0, 'Revolving credit (minimum paid)', 'Revolving',                     0),
 ( 4,  1, 'Payment delayed 1 month',         'Delinquent 1-2 Months',         1),
 ( 5,  2, 'Payment delayed 2 months',        'Delinquent 1-2 Months',         1),
 ( 6,  3, 'Payment delayed 3 months',        'Severely Delinquent 3+ Months', 1),
 ( 7,  4, 'Payment delayed 4 months',        'Severely Delinquent 3+ Months', 1),
 ( 8,  5, 'Payment delayed 5 months',        'Severely Delinquent 3+ Months', 1),
 ( 9,  6, 'Payment delayed 6 months',        'Severely Delinquent 3+ Months', 1),
 (10,  7, 'Payment delayed 7 months',        'Severely Delinquent 3+ Months', 1),
 (11,  8, 'Payment delayed 8 months',        'Severely Delinquent 3+ Months', 1);
GO
SELECT COUNT(*) AS DimDateRows FROM dbo.DimDate;
SELECT * FROM dbo.DimRepaymentStatus ORDER BY RepaymentStatusKey;
GO
