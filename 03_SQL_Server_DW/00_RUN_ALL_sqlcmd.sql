/* =====================================================================
   Run the whole build in one go.
   In SSMS: Query menu > SQLCMD Mode, then Execute (F5).
   SSMS users: uncomment the :setvar line below and set the folder.
   Script 05 (BULK INSERT) is the non-SSIS route; skip it if SSIS loads staging.
   ===================================================================== */
-- From the command line / VS Code task, ScriptDir is passed with:  sqlcmd -v ScriptDir="..."
-- In SSMS (SQLCMD Mode), UNCOMMENT the next line and set your folder.
-- (A :setvar in the script would override -v, so it is commented out by default.)
-- :setvar ScriptDir "C:\CreditRisk_Analytics_Project\03_SQL_Server_DW"
:on error exit
:r $(ScriptDir)\01_create_databases.sql
:r $(ScriptDir)\02_create_staging_tables.sql
:r $(ScriptDir)\03_create_dw_tables.sql
:r $(ScriptDir)\04_populate_static_dimensions.sql
:r $(ScriptDir)\05_bulk_load_staging_TSQL_alternative.sql
:r $(ScriptDir)\06_etl_stored_procedures.sql
:r $(ScriptDir)\07_reporting_procedures_SSRS.sql
:r $(ScriptDir)\09_partB_ml_extract_view.sql
GO
USE CreditRiskDW;
EXEC dbo.usp_Run_FullETL;
GO
:r $(ScriptDir)\08_validation_queries.sql
