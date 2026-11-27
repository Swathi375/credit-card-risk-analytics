/* =====================================================================
   02 Staging tables - landing zone for the four source files.
   All columns are loose VARCHARs: staging must never reject a raw row.
   Typing and cleansing happen in the DW load procedures.
   ===================================================================== */
USE CreditRisk_Staging;
GO
DROP TABLE IF EXISTS dbo.stg_Customer;
CREATE TABLE dbo.stg_Customer (
    customer_id     VARCHAR(20)  NULL,
    gender          VARCHAR(20)  NULL,
    education       VARCHAR(20)  NULL,
    marital_status  VARCHAR(20)  NULL,
    age             VARCHAR(10)  NULL,
    credit_limit    VARCHAR(20)  NULL
);
GO
DROP TABLE IF EXISTS dbo.stg_MonthlyStatement;
CREATE TABLE dbo.stg_MonthlyStatement (
    customer_id      VARCHAR(20)  NULL,
    statement_date   VARCHAR(10)  NULL,
    repayment_status VARCHAR(10)  NULL,
    bill_amount      VARCHAR(20)  NULL,
    payment_amount   VARCHAR(20)  NULL
);
GO
DROP TABLE IF EXISTS dbo.stg_DefaultOutcome;
CREATE TABLE dbo.stg_DefaultOutcome (
    customer_id        VARCHAR(20)  NULL,
    observation_date   VARCHAR(10)  NULL,
    default_next_month VARCHAR(5)   NULL
);
GO
DROP TABLE IF EXISTS dbo.stg_CustomerChange;
CREATE TABLE dbo.stg_CustomerChange (
    customer_id           VARCHAR(20)  NULL,
    gender                VARCHAR(20)  NULL,
    education             VARCHAR(20)  NULL,
    marital_status        VARCHAR(20)  NULL,
    age                   VARCHAR(10)  NULL,
    credit_limit          VARCHAR(20)  NULL,
    change_effective_date VARCHAR(10)  NULL
);
GO
