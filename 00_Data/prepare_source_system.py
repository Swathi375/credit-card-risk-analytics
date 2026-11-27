"""
Step 0 - Simulate the bank's OPERATIONAL source system.

The public UCI 'Default of Credit Card Clients' dataset (Yeh & Lien, 2009) is a single
wide file (one row per customer, 6 months side by side). A real card platform would store
this as normalised operational tables. This script reshapes the raw file into that form so
the ETL has a realistic source to extract from:

  source_system/customers.csv              one row per customer (raw codes kept as-is)
  source_system/monthly_statements.csv     one row per customer per statement month (180,000 rows)
  source_system/default_outcomes.csv       one row per customer (observed Oct-2005 outcome)
  source_system/customer_changes_2005_10.csv  SIMULATED change feed used ONLY to demonstrate
                                              SCD Type 2 processing (clearly synthetic)

Raw data quality issues are deliberately preserved (undocumented education codes,
'na' marital status, negative bill amounts) so the ETL must handle them.
"""
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
raw = pd.read_csv(HERE / "raw" / "credit_card_clients_raw.csv")

raw.insert(0, "customer_id", [f"C{i:05d}" for i in range(1, len(raw) + 1)])

# In the UCI documentation index 1 = September 2005 ... index 6 = April 2005
MONTH_END = {1: "2005-09-30", 2: "2005-08-31", 3: "2005-07-31",
             4: "2005-06-30", 5: "2005-05-31", 6: "2005-04-30"}

out = HERE / "source_system"
out.mkdir(exist_ok=True)

customers = raw[["customer_id", "gender", "education", "marital_status", "age", "credit_limit"]]
customers.to_csv(out / "customers.csv", index=False)

rows = []
for i, month_end in MONTH_END.items():
    part = raw[["customer_id", f"timeliness_{i}", f"balance_{i}", f"payment_{i}"]].copy()
    part.columns = ["customer_id", "repayment_status", "bill_amount", "payment_amount"]
    part.insert(1, "statement_date", month_end)
    rows.append(part)
statements = pd.concat(rows).sort_values(["customer_id", "statement_date"])
statements.to_csv(out / "monthly_statements.csv", index=False)

outcomes = raw[["customer_id", "default"]].rename(columns={"default": "default_next_month"})
outcomes.insert(1, "observation_date", "2005-10-31")
outcomes.to_csv(out / "default_outcomes.csv", index=False)

# --- Simulated change feed (SCD2 demonstration only) --------------------------------
rng = np.random.default_rng(42)
sample = customers.sample(600, random_state=42).copy()
factor = rng.choice([1.2, 1.5, 2.0, 0.8], size=len(sample), p=[0.45, 0.3, 0.1, 0.15])
sample["credit_limit"] = (sample["credit_limit"] * factor / 10000).round() * 10000
flip = rng.random(len(sample)) < 0.15
sample.loc[flip & (sample["marital_status"] == "single"), "marital_status"] = "married"
# a few education corrections (handled as SCD Type 1 overwrites)
fix = (rng.random(len(sample)) < 0.05) & (sample["education"] != "grad")
sample.loc[fix, "education"] = "grad"
sample["change_effective_date"] = "2005-10-01"
sample.to_csv(out / "customer_changes_2005_10.csv", index=False)

print("customers:", len(customers), "| statements:", len(statements),
      "| outcomes:", len(outcomes), "| simulated changes:", len(sample))
