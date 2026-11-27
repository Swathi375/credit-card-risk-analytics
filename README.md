# Credit Card Portfolio Risk – End-to-End Analytics Project

A complete data analytics project on a **financial dataset**, covering a dimensional data warehouse, ETL, reporting and dashboarding (Part A), and predictive modelling (Part B). It is structured around the DBS *B9IS107 Data Analytics & Visualisation* assessment brief, as a **personal portfolio project**.

**Dataset:** *Default of Credit Card Clients* (Yeh & Lien, 2009). 30,000 Taiwanese cardholders with six months (Apr–Sep 2005) of repayment status, bills and payments, and whether they defaulted in October 2005. Licence CC BY 4.0 (UCI ML Repository; mirror: github.com/RubixML/Credit).

## What's inside
| Folder | Contents | Status |
|---|---|---|
| `00_Data/` | Raw file + script that builds the simulated operational source system (4 CSVs) | Run and tested |
| `01_Requirements/` | Stakeholders, vision, 9 analytical questions, KPI definitions | Complete |
| `02_Schema_Design/` | `star_schema.drawio` (open in draw.io), `star_schema.png`, `architecture.png` | Complete |
| `03_SQL_Server_DW/` | 10 T-SQL scripts + SQLCMD runner: databases, staging, star schema, ETL procs (SCD 1/2), SSRS procs, validation, ML view | T-SQL syntax-checked; **not executed on SQL Server here** |
| `04_ETL/python_prototype/` | Same ETL in Python/SQLite: builds `warehouse/CreditRiskDW_prototype.sqlite`, reconciliation all PASS | Run and tested |
| `04_ETL/SSIS/` | Step-by-step SSIS package build guide | Build guide (needs Visual Studio) |
| `05_SSRS_Reports/` | Build guide for 3 reports + drill-through; expected outputs (CSV + PNG) from the prototype | Build guide + previews |
| `06_Tableau_Dashboard/` | Build guide (data model, calculated fields, parameters, actions) + layout preview | Build guide + preview |
| `07_PartA_Report/` | `PartA_Milestone_Report.docx` | Complete |
| `08_PartB_ML/` | 4 executed notebooks, shared `credit_features.py`, figures, tuned models, metric tables | Run and tested |
| `09_PartB_Report/` | `PartB_Technical_Report.docx` | Complete |
| `10_Presentations/` | Slide-by-slide scripts with timings and Q&A prep for both parts | Complete |

## Quick start – Python parts (any OS)
```bash
pip install -r requirements.txt
python 00_Data/prepare_source_system.py                       # builds the operational source CSVs
python 04_ETL/python_prototype/etl_prototype.py               # builds the prototype warehouse + reconciliation
python 04_ETL/python_prototype/create_views_and_previews.py   # ML view + SSRS expected outputs
cd 08_PartB_ML/notebooks && jupyter notebook                  # run notebooks 01 → 04 in order
```
Notebook 3 (hyperparameter search) takes roughly 5–15 minutes on a laptop.

## Publish the interactive dashboard
The Streamlit dashboard can be hosted publicly with **Streamlit Community Cloud**:

1. Push this project to a GitHub repository. The `warehouse/CreditRiskDW_prototype.sqlite` file (about 24 MB) must be included because the dashboard reads it at runtime.
2. Make sure the repository does not contain `.venv/`, credentials, or private data. The included sample data is the public UCI dataset documented above; the dashboard is an educational demo, not a live bank system.
3. In Streamlit Community Cloud, create an app from the repository's default branch and set the main file to `dashboard_app.py`.
4. Wait for dependency installation and deployment. Streamlit will provide a public `*.streamlit.app` URL.

The dashboard uses `requirements.txt` for its Python dependencies. Keep the SQLite prototype database in the repository so the deployed app can load its data.

## SQL Server route (Windows)
1. Copy the project to `C:\CreditRisk_Analytics_Project` (or edit the paths in scripts `00` and `05`).
2. SSMS → open `03_SQL_Server_DW/00_RUN_ALL_sqlcmd.sql`, uncomment the `:setvar ScriptDir` line → *Query > SQLCMD Mode* → Execute. This builds everything and loads it via BULK INSERT.
3. Run `08_validation_queries.sql`; every reconciliation row should say PASS and match the prototype numbers (180,000 statements; NT$ 8,095,850,136 billed; 6,636 defaulters).
4. Build SSIS (replacing the BULK INSERT step), SSRS and Tableau following the guides in folders 04–06.
5. To point the notebooks at SQL Server instead of SQLite, see the `pyodbc` snippet in `credit_features.load_from_warehouse()`.

## Honest notes
- `customer_changes_2005_10.csv` is **simulated** (clearly labelled) and exists only to demonstrate SCD Type 1/2 processing. It does not affect any reported Apr–Sep figure.
- The source has a **repayment-status coding break**: code 1 ("1 month late") almost never appears before September. This inflates September delinquency and is documented in both reports.
- The T-SQL was syntax-checked with a T-SQL parser and its logic was validated by the Python prototype, but it was not run against a live SQL Server instance in this build environment. Expect possibly minor fixes.
- This project was produced with AI assistance (Claude). Review and understand every component before presenting it, and disclose that assistance where relevant.
