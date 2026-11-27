/* =====================================================================
   CreditRisk Analytics - 01 Create databases
   Two databases keep raw landed data separate from the dimensional model:
     CreditRisk_Staging : raw copies of source files (truncated each run)
     CreditRiskDW       : the star schema (dimensions + facts)
   Run in SSMS as a login with CREATE DATABASE permission.
   ===================================================================== */
USE master;
GO
IF DB_ID(N'CreditRisk_Staging') IS NULL
    CREATE DATABASE CreditRisk_Staging;
GO
IF DB_ID(N'CreditRiskDW') IS NULL
    CREATE DATABASE CreditRiskDW;
GO
-- Simple recovery: this is a reloadable analytical PoC, not an OLTP system
ALTER DATABASE CreditRisk_Staging SET RECOVERY SIMPLE;
ALTER DATABASE CreditRiskDW SET RECOVERY SIMPLE;
GO
