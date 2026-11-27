# SSIS Build Guide: CreditRisk ETL

The transformation logic lives in T-SQL stored procedures (`06_etl_stored_procedures.sql`). SSIS **orchestrates** the pipeline: it extracts the flat files into staging with Data Flows, then runs the transform and load steps with Execute SQL Tasks. This is a common production pattern (ELT inside SQL Server). It keeps the business rules testable in SSMS and the package simple. Part 5 also shows how to do the dimension load with native SSIS components, if you want to demonstrate them.

**Prerequisites:** SQL Server (2017+), SSMS, Visual Studio 2022 with the **SQL Server Integration Services Projects** extension. Run scripts `01`–`04`, `06`, `07` and `09` first (not `05`, because SSIS replaces the BULK INSERT).

---
## Part 1: Create the project
1. Visual Studio → *Create a new project* → **Integration Services Project** → name it `CreditRisk_ETL`.
2. Solution Explorer → *Connection Managers* → New → **OLE DB**:
   - `CM_Staging`: Server = `localhost`, Database = `CreditRisk_Staging`, Windows auth.
   - `CM_DW`: Server = `localhost`, Database = `CreditRiskDW`.
   (Project-level connection managers are shared by every package.)
3. Add a **project parameter** `SourceFolder` (String) = the full path to `00_Data\source_system`.

## Part 2: Package `01_Extract_To_Staging.dtsx`
**Control Flow**
1. **Execute SQL Task** `SQL Truncate Staging` (connection `CM_Staging`):
   ```sql
   TRUNCATE TABLE dbo.stg_Customer; TRUNCATE TABLE dbo.stg_MonthlyStatement;
   TRUNCATE TABLE dbo.stg_DefaultOutcome; TRUNCATE TABLE dbo.stg_CustomerChange;
   ```
2. Four **Data Flow Tasks**, one per file, all connected from the truncate task (they can run in parallel).

**Each Data Flow** (example: `DFT Customers`)
1. **Flat File Source** → new Flat File Connection Manager `FF_Customers`:
   - File: `customers.csv`; Format *Delimited*; tick *Column names in the first data row*; Text qualifier `"`.
   - *Advanced*: leave every column as `DT_STR` length 50. Staging is all VARCHAR so that raw rows are never rejected.
   - Property **Expressions** → `ConnectionString` = `@[$Project::SourceFolder] + "\\customers.csv"` (portable path).
2. **Row Count** transformation → new package variable `User::RowsCustomers` (Int32).
3. **OLE DB Destination** → `CM_Staging`, table `dbo.stg_Customer`, *Table or view – fast load*, check the mappings.
4. Repeat for `monthly_statements.csv` → `stg_MonthlyStatement`, `default_outcomes.csv` → `stg_DefaultOutcome`, `customer_changes_2005_10.csv` → `stg_CustomerChange`.

**Logging row counts:** after the data flows, add an Execute SQL Task (connection `CM_DW`):
```sql
INSERT dbo.EtlAuditLog (Step, RowsAffected, [Status]) VALUES ('Extract stg_Customer', ?, 'OK');
```
Map parameter 0 → `User::RowsCustomers` on the *Parameter Mapping* page (one task, or one statement per variable).

**Error handling:** on the OLE DB Destination, set *Error Output* to **Redirect row** and send failures to a Flat File Destination `rejects_<file>.csv`. With all-VARCHAR staging this should stay empty, which is good evidence for the report.

## Part 3: Package `02_Transform_Load_DW.dtsx`
A chain of **Execute SQL Tasks** on `CM_DW`, joined by *Success* precedence constraints (green arrows):

| # | Task name | SQLStatement |
|---|---|---|
| 1 | SQL Load DimCustomer | `EXEC dbo.usp_Load_DimCustomer;` |
| 2 | SQL Apply SCD changes | `EXEC dbo.usp_Apply_CustomerChanges;` |
| 3 | SQL Load FactMonthlyStatement | `EXEC dbo.usp_Load_FactMonthlyStatement;` |
| 4 | SQL Load FactCreditOutcome | `EXEC dbo.usp_Load_FactCreditOutcome;` |
| 5 | SQL Reconcile | `EXEC dbo.usp_Run_Reconciliation;` (ResultSet = *Full result set* → Object variable `User::ReconResult`, optional) |

Add a **Failure** precedence constraint (red) from tasks 1–4 to an Execute SQL Task that writes `'FAILED'` to `EtlAuditLog`. Optionally add a Send Mail Task.

DimDate and DimRepaymentStatus are static, loaded once by script `04`, and are not part of the recurring run.

## Part 4: Master package `00_Master.dtsx`
Two **Execute Package Tasks** (Project reference): `01_Extract_To_Staging` → `02_Transform_Load_DW`. Run the master (F5). Every task should show a green tick.

**Evidence to capture:** the control flow of each package, the data flows with row counts on the paths (during debugging, the arrows show `30,000 rows`, `180,000 rows`, and so on), the `EtlAuditLog` contents, and the reconciliation result set with every check showing PASS.

## Part 5 (optional): native SSIS dimension load
To demonstrate SSIS transformations instead of stored procedures for `DimCustomer`:
1. Data Flow: **OLE DB Source** = `SELECT * FROM dbo.vw_stg_CustomerClean` (the cleansing view in the DW database).
2. **Derived Column** (if you prefer to do the cleansing in SSIS instead of the view), e.g. Education:
   `LOWER(education) == "grad" ? "Graduate School" : LOWER(education) == "uni" ? "University" : LOWER(education) == "hs" ? "High School" : LEFT(LOWER(education),5) == "other" ? "Other" : "Unknown"`
3. **Slowly Changing Dimension** wizard → table `DimCustomer`, business key `CustomerID`:
   - `Gender` = *Fixed attribute*, `Education` = *Changing attribute* (Type 1), `CreditLimit` and `MaritalStatus` = *Historical attribute* (Type 2).
   - Historical attributes: *Use start and end dates* → `EffectiveFrom` / `EffectiveTo`, variable `System::StartTime`.
   - The wizard generates the OLE DB Command and Insert paths automatically.
   - Note in the report: the SCD wizard is row-by-row (OLE DB Command) and slow at volume, which is why the main build uses set-based T-SQL. This is a good trade-off to discuss.
4. Fact load the native way: **Lookup** transforms against `DimCustomer` (with a range condition via a partial-cache query), `DimDate` and `DimRepaymentStatus`. Set *Redirect rows to no-match output* and replace with -1 using a Derived Column + Union All, then load with an OLE DB Destination.

## Common problems
| Symptom | Fix |
|---|---|
| "Text was truncated" on the flat file source | Increase the column length on the flat file connection's *Advanced* page |
| Unicode/non-Unicode conversion error | Staging uses VARCHAR, so set flat-file columns to `DT_STR`, not `DT_WSTR` (or add a Data Conversion) |
| Package works in VS but not when deployed | Use project parameters for paths; deploy to the SSIS Catalog (SSISDB) and set the environment variables |
| Fact rows land with CustomerKey = -1 | DimCustomer was not loaded first; check the precedence order |
