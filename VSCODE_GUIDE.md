# Running this project in VS Code

## What runs inside VS Code
| Component | In VS Code? | How |
|---|---|---|
| Python data prep, ETL prototype, notebooks (Part B) | ✅ Fully | Python + Jupyter extensions |
| Star schema diagram (`.drawio`) | ✅ Fully | Draw.io Integration extension (open the file to edit it) |
| SQL Server scripts (build DW, ETL procs, validation) | ✅ Fully | **SQL Server (mssql)** extension to run queries, or the `sqlcmd` tasks |
| Browsing the prototype warehouse | ✅ | SQLite Viewer extension on `warehouse/CreditRiskDW_prototype.sqlite` |
| Reports, guides, CSVs | ✅ | Markdown / Rainbow CSV extensions |
| **SSIS packages** | ❌ | Needs **Visual Studio 2022** (free Community edition) + *SQL Server Integration Services Projects* extension. Windows only |
| **SSRS reports** | ❌ | Needs **Visual Studio 2022** + *Microsoft Reporting Services Projects* extension, plus an SSRS server. Windows only |
| **Tableau dashboard** | ❌ | Tableau Desktop (free licences via *Tableau for Students*). **Tableau Public cannot connect to SQL Server**, so use Desktop for the live connection |

If you can't use SSIS, the T-SQL route already works end to end: script `05` (BULK INSERT) followed by `EXEC dbo.usp_Run_FullETL`.

## Setup (once)
1. Install **Python 3.10+** and **VS Code**, then open the project folder (*File → Open Folder*).
2. Accept the "install recommended extensions" prompt (the list is in `.vscode/extensions.json`).
3. *Terminal → Run Task… → "1. Create venv + install requirements"*. Then *Ctrl+Shift+P → Python: Select Interpreter → .venv*.
4. For SQL Server: install **SQL Server 2022 Developer** (free) and the **sqlcmd** command-line tool.
   - macOS/Linux: run SQL Server in Docker (`mcr.microsoft.com/mssql/server:2022-latest`). Use SQL authentication (`-U sa -P <password>`) instead of `-E` in `tasks.json` and the mssql connection, and change the Windows paths in script `05` to the container path you mount the CSVs into.

## Run order
1. **Run Task → "Run full Python pipeline (2-4)"**. This builds the source CSVs, the SQLite warehouse (reconciliation should show 7 × PASS) and the report previews.
2. Open `08_PartB_ML/notebooks/01_…ipynb` → select the `.venv` kernel → *Run All*. Repeat for 02, 03 (5–15 min) and 04.
3. SQL Server: **Run Task → "SQL Server: build warehouse (sqlcmd)"**, then **"SQL Server: validation queries"**. Or open any `.sql` file, click *Connect* (profile *CreditRiskDW (local)*) and press **Ctrl+Shift+E** to execute.
   - The mssql extension runs one file at a time and doesn't support SQLCMD `:r` includes, so either use the sqlcmd task or run scripts 01 → 09 in order.
4. Optional: point the notebooks at SQL Server instead of SQLite (`pip install pyodbc`; see `load_from_warehouse()` in `08_PartB_ML/credit_features.py`).
5. SSIS, SSRS and Tableau: switch to Visual Studio / Tableau and follow the guides in folders `04_ETL/SSIS`, `05_SSRS_Reports` and `06_Tableau_Dashboard`.

## Troubleshooting
| Problem | Fix |
|---|---|
| Notebook can't import `credit_features` | Make sure `jupyter.notebookFileRoot` is `${fileDirname}` (already set) so notebooks run from their own folder |
| `sqlcmd: command not found` | Install the sqlcmd tool and reopen VS Code so the PATH refreshes |
| BULK INSERT "cannot be opened" | The SQL Server *service account* needs read access to the CSV folder; or copy the CSVs to `C:\Temp` and edit script `05` |
| SSL/certificate error connecting to SQL Server | Keep `trustServerCertificate: true` / the `-C` flag for local development |
