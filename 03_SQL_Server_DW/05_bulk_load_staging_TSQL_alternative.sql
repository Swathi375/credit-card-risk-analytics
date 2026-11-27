/* =====================================================================
   05 (ALTERNATIVE to the SSIS extract data flow)
   Loads the four source CSVs into staging with BULK INSERT.
   Use this to test the warehouse without Visual Studio/SSIS.
   Requires SQL Server 2017+ (FORMAT = 'CSV'). Change @path to your folder.
   The SQL Server service account needs read access to that folder.
   ===================================================================== */
USE CreditRisk_Staging;
GO
TRUNCATE TABLE dbo.stg_Customer;
TRUNCATE TABLE dbo.stg_MonthlyStatement;
TRUNCATE TABLE dbo.stg_DefaultOutcome;
TRUNCATE TABLE dbo.stg_CustomerChange;
GO
-- >>> EDIT THIS PATH <<<
BULK INSERT dbo.stg_Customer         FROM 'C:\CreditRisk_Analytics_Project\00_Data\source_system\customers.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dbo.stg_MonthlyStatement FROM 'C:\CreditRisk_Analytics_Project\00_Data\source_system\monthly_statements.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dbo.stg_DefaultOutcome   FROM 'C:\CreditRisk_Analytics_Project\00_Data\source_system\default_outcomes.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', TABLOCK);
BULK INSERT dbo.stg_CustomerChange   FROM 'C:\CreditRisk_Analytics_Project\00_Data\source_system\customer_changes_2005_10.csv'
    WITH (FORMAT = 'CSV', FIRSTROW = 2, FIELDTERMINATOR = ',', ROWTERMINATOR = '0x0a', TABLOCK);
GO
SELECT 'stg_Customer' AS TableName, COUNT(*) AS RowsLoaded FROM dbo.stg_Customer         -- expect 30,000
UNION ALL SELECT 'stg_MonthlyStatement', COUNT(*) FROM dbo.stg_MonthlyStatement          -- expect 180,000
UNION ALL SELECT 'stg_DefaultOutcome',   COUNT(*) FROM dbo.stg_DefaultOutcome            -- expect 30,000
UNION ALL SELECT 'stg_CustomerChange',   COUNT(*) FROM dbo.stg_CustomerChange;           -- expect 600
GO
