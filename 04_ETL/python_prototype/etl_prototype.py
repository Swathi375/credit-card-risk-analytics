"""
Python ETL prototype of the CreditRisk data warehouse.

Purpose: mirror the SQL Server / SSIS ETL logic 1:1 so the dimensional design can be
tested and its outputs checked on any machine (no SQL Server needed). It builds
warehouse/CreditRiskDW_prototype.sqlite with exactly the same star schema as
03_SQL_Server_DW/*.sql.

Steps (same order as the SSIS master package):
  1. Extract source CSVs into staging tables
  2. Build DimDate
  3. Build DimRepaymentStatus (static reference dimension)
  4. Build DimCustomer (cleansing + SCD Type 2 initial load)
  5. Apply customer change feed (SCD Type 1 / Type 2 processing)
  6. Load FactMonthlyStatement (surrogate key lookups, point-in-time customer version)
  7. Load FactCreditOutcome
  8. Reconciliation checks + ETL audit log
"""
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "00_Data" / "source_system"
DB = ROOT / "warehouse" / "CreditRiskDW_prototype.sqlite"
HIGH_DATE = "9999-12-31"
INITIAL_EFFECTIVE = "2005-04-01"
audit = []


def log(step, rows, status="OK", echo=True):
    audit.append({"RunTime": datetime.now().isoformat(timespec="seconds"),
                  "Step": step, "RowsAffected": int(rows), "Status": status})
    if echo:
        print(f"{step:<62}{rows:>9,}  {status}")


# ---------------------------------------------------------------- cleansing rules
EDUCATION = {"grad": "Graduate School", "uni": "University", "hs": "High School",
             "other1": "Other", "other2": "Other", "other3": "Other", "0": "Unknown"}
MARITAL = {"married": "Married", "single": "Single", "other": "Other", "na": "Unknown"}
GENDER = {"female": "Female", "male": "Male"}


def age_band(a):
    if a <= 25: return "21-25"
    if a <= 35: return "26-35"
    if a <= 45: return "36-45"
    if a <= 55: return "46-55"
    return "56+"


def limit_band(x):
    if x < 50_000: return "1. < 50K"
    if x < 100_000: return "2. 50K-99K"
    if x < 200_000: return "3. 100K-199K"
    if x < 500_000: return "4. 200K-499K"
    return "5. 500K+"


def clean_customers(df):
    out = pd.DataFrame({
        "CustomerID": df["customer_id"],
        "Gender": df["gender"].map(GENDER).fillna("Unknown"),
        "Education": df["education"].astype(str).map(EDUCATION).fillna("Unknown"),
        "MaritalStatus": df["marital_status"].map(MARITAL).fillna("Unknown"),
        "Age": df["age"].astype(int),
        "CreditLimit": df["credit_limit"].astype(float),
    })
    out["AgeBand"] = out["Age"].apply(age_band)
    out["CreditLimitBand"] = out["CreditLimit"].apply(limit_band)
    return out


def main():
    DB.parent.mkdir(exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)

    # 1. EXTRACT -> staging
    stg_c = pd.read_csv(SRC / "customers.csv", dtype={"education": str})
    stg_s = pd.read_csv(SRC / "monthly_statements.csv")
    stg_o = pd.read_csv(SRC / "default_outcomes.csv")
    stg_ch = pd.read_csv(SRC / "customer_changes_2005_10.csv", dtype={"education": str})
    for name, df in [("stg_Customer", stg_c), ("stg_MonthlyStatement", stg_s),
                     ("stg_DefaultOutcome", stg_o), ("stg_CustomerChange", stg_ch)]:
        df.to_sql(name, con, index=False)
        log(f"Extract -> {name}", len(df))

    # 2. DimDate (daily calendar 2005-2006, surrogate key = YYYYMMDD)
    d = pd.DataFrame({"FullDate": pd.date_range("2005-01-01", "2006-12-31", freq="D")})
    dim_date = pd.DataFrame({
        "DateKey": d["FullDate"].dt.strftime("%Y%m%d").astype(int),
        "FullDate": d["FullDate"].dt.strftime("%Y-%m-%d"),
        "DayOfMonth": d["FullDate"].dt.day,
        "DayName": d["FullDate"].dt.day_name(),
        "MonthNumber": d["FullDate"].dt.month,
        "MonthName": d["FullDate"].dt.month_name(),
        "MonthShort": d["FullDate"].dt.strftime("%b"),
        "YearMonth": d["FullDate"].dt.strftime("%Y-%m"),
        "Quarter": d["FullDate"].dt.quarter,
        "QuarterName": "Q" + d["FullDate"].dt.quarter.astype(str),
        "Year": d["FullDate"].dt.year,
        "IsMonthEnd": d["FullDate"].dt.is_month_end.astype(int),
        "IsWeekend": (d["FullDate"].dt.dayofweek >= 5).astype(int),
    })
    unknown_date = pd.DataFrame([{"DateKey": -1, "FullDate": None, "DayOfMonth": None,
                                  "DayName": "Unknown", "MonthNumber": None,
                                  "MonthName": "Unknown", "MonthShort": "Unk",
                                  "YearMonth": "Unknown", "Quarter": None,
                                  "QuarterName": "Unknown", "Year": None,
                                  "IsMonthEnd": 0, "IsWeekend": 0}])
    dim_date = pd.concat([unknown_date, dim_date], ignore_index=True)
    dim_date.to_sql("DimDate", con, index=False)
    log("Load DimDate", len(dim_date))

    # 3. DimRepaymentStatus (static reference data, from the UCI data dictionary)
    rs = [(-2, "No consumption (card not used)", "Inactive", 0),
          (-1, "Paid in full", "Paid in Full", 0),
          (0, "Revolving credit (minimum paid)", "Revolving", 0)]
    rs += [(k, f"Payment delayed {k} month{'s' if k > 1 else ''}",
            "Delinquent 1-2 Months" if k <= 2 else "Severely Delinquent 3+ Months", 1)
           for k in range(1, 9)]
    dim_rs = pd.DataFrame(rs, columns=["StatusCode", "StatusDescription", "StatusGroup", "IsDelinquent"])
    dim_rs.insert(0, "RepaymentStatusKey", range(1, len(dim_rs) + 1))
    dim_rs = pd.concat([pd.DataFrame([{"RepaymentStatusKey": -1, "StatusCode": None,
                                       "StatusDescription": "Unknown", "StatusGroup": "Unknown",
                                       "IsDelinquent": 0}]), dim_rs], ignore_index=True)
    dim_rs.to_sql("DimRepaymentStatus", con, index=False)
    log("Load DimRepaymentStatus", len(dim_rs))

    # 4. DimCustomer initial load (SCD2 columns)
    cust = clean_customers(stg_c)
    dq = {"education_recoded": int((~stg_c["education"].isin(["grad", "uni", "hs"])).sum()),
          "marital_unknown": int((stg_c["marital_status"] == "na").sum())}
    log(f"Cleanse customers (edu recoded={dq['education_recoded']}, marital na={dq['marital_unknown']})", len(cust))
    cust["EffectiveFrom"] = INITIAL_EFFECTIVE
    cust["EffectiveTo"] = HIGH_DATE
    cust["IsCurrent"] = 1
    cust.insert(0, "CustomerKey", range(1, len(cust) + 1))
    unknown_c = pd.DataFrame([{"CustomerKey": -1, "CustomerID": "UNKNOWN", "Gender": "Unknown",
                               "Education": "Unknown", "MaritalStatus": "Unknown", "Age": None,
                               "CreditLimit": None, "AgeBand": "Unknown", "CreditLimitBand": "Unknown",
                               "EffectiveFrom": "1900-01-01", "EffectiveTo": HIGH_DATE, "IsCurrent": 1}])
    dim_c = pd.concat([unknown_c, cust], ignore_index=True)
    log("Load DimCustomer (initial, SCD2)", len(cust))

    # 5. Change feed: Type 1 = Education (overwrite all versions); Type 2 = CreditLimit, MaritalStatus
    chg = clean_customers(stg_ch)
    chg["EffectiveDate"] = stg_ch["change_effective_date"].values
    cur = dim_c[dim_c["IsCurrent"] == 1].set_index("CustomerID")
    t1 = t2 = 0
    new_rows = []
    next_key = int(dim_c["CustomerKey"].max()) + 1
    for _, r in chg.iterrows():
        old = cur.loc[r["CustomerID"]]
        if old["Education"] != r["Education"]:                       # SCD Type 1
            dim_c.loc[dim_c["CustomerID"] == r["CustomerID"], "Education"] = r["Education"]
            t1 += 1
        if (old["CreditLimit"] != r["CreditLimit"]) or (old["MaritalStatus"] != r["MaritalStatus"]):
            expire_to = (pd.Timestamp(r["EffectiveDate"]) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            mask = (dim_c["CustomerID"] == r["CustomerID"]) & (dim_c["IsCurrent"] == 1)
            dim_c.loc[mask, ["EffectiveTo", "IsCurrent"]] = [expire_to, 0]
            nr = dim_c[mask].iloc[0].to_dict()
            nr.update({"CustomerKey": next_key, "CreditLimit": r["CreditLimit"],
                       "CreditLimitBand": limit_band(r["CreditLimit"]),
                       "MaritalStatus": r["MaritalStatus"], "EffectiveFrom": r["EffectiveDate"],
                       "EffectiveTo": HIGH_DATE, "IsCurrent": 1})
            new_rows.append(nr)
            next_key += 1
            t2 += 1
    dim_c = pd.concat([dim_c, pd.DataFrame(new_rows)], ignore_index=True)
    dim_c.to_sql("DimCustomer", con, index=False)
    log(f"SCD processing (Type1 updates={t1}, Type2 new versions={t2})", t1 + t2)

    # 6. FactMonthlyStatement
    f = stg_s.copy()
    f["StatusCode"] = f["repayment_status"].str.replace("m", "", regex=False).astype(int)
    f["DateKey"] = pd.to_datetime(f["statement_date"]).dt.strftime("%Y%m%d").astype(int)
    f = f.merge(dim_rs[["RepaymentStatusKey", "StatusCode", "IsDelinquent"]], on="StatusCode", how="left")
    # point-in-time lookup: customer version valid on the statement date
    ver = dim_c[dim_c["CustomerKey"] > 0][["CustomerKey", "CustomerID", "EffectiveFrom", "EffectiveTo", "CreditLimit"]]
    f = f.merge(ver, left_on="customer_id", right_on="CustomerID", how="left")
    f = f[(f["statement_date"] >= f["EffectiveFrom"]) & (f["statement_date"] <= f["EffectiveTo"])]
    fact = pd.DataFrame({
        "DateKey": f["DateKey"],
        "CustomerKey": f["CustomerKey"].fillna(-1).astype(int),
        "RepaymentStatusKey": f["RepaymentStatusKey"].fillna(-1).astype(int),
        "BillAmount": f["bill_amount"].astype(float),
        "PaymentAmount": f["payment_amount"].astype(float),
        "CreditLimitAmount": f["CreditLimit"].astype(float),
        "MonthsPastDue": f["StatusCode"].clip(lower=0),
        "IsDelinquent": f["IsDelinquent"].fillna(0).astype(int),
        "IsCreditBalance": (f["bill_amount"] < 0).astype(int),
        "StatementCount": 1,
    })
    fact.insert(0, "StatementFactID", range(1, len(fact) + 1))
    fact.to_sql("FactMonthlyStatement", con, index=False)
    log("Load FactMonthlyStatement", len(fact))

    # 7. FactCreditOutcome (customer grain, observation Oct-2005)
    o = stg_o.merge(dim_c[dim_c["EffectiveFrom"] <= "2005-09-30"][["CustomerKey", "CustomerID", "EffectiveFrom", "EffectiveTo"]],
                    left_on="customer_id", right_on="CustomerID", how="left")
    o = o[o["EffectiveTo"] >= "2005-09-30"]
    agg = fact.groupby("CustomerKey").agg(MaxMonthsPastDue=("MonthsPastDue", "max"),
                                          DelinquentMonths6M=("IsDelinquent", "sum"),
                                          TotalPayment6M=("PaymentAmount", "sum")).reset_index()
    last_bill = fact[fact["DateKey"] == 20050930][["CustomerKey", "BillAmount", "CreditLimitAmount"]]
    fo = o[["CustomerKey", "default_next_month"]].merge(agg, on="CustomerKey").merge(last_bill, on="CustomerKey")
    fact_o = pd.DataFrame({
        "ObservationDateKey": 20051031,
        "CustomerKey": fo["CustomerKey"].astype(int),
        "DefaultFlag": (fo["default_next_month"] == "yes").astype(int),
        "LatestBillAmount": fo["BillAmount"],
        "CreditLimitAmount": fo["CreditLimitAmount"],
        "MaxMonthsPastDue6M": fo["MaxMonthsPastDue"],
        "DelinquentMonths6M": fo["DelinquentMonths6M"],
        "TotalPayment6M": fo["TotalPayment6M"],
        "CustomerCount": 1,
    })
    fact_o.to_sql("FactCreditOutcome", con, index=False)
    log("Load FactCreditOutcome", len(fact_o))

    # 8. Reconciliation
    checks = {
        "Statement rows source vs fact": (len(stg_s), len(fact)),
        "Bill total source vs fact": (round(stg_s["bill_amount"].sum(), 2), round(fact["BillAmount"].sum(), 2)),
        "Payment total source vs fact": (round(stg_s["payment_amount"].sum(), 2), round(fact["PaymentAmount"].sum(), 2)),
        "Outcome rows source vs fact": (len(stg_o), len(fact_o)),
        "Defaults source vs fact": (int((stg_o["default_next_month"] == "yes").sum()), int(fact_o["DefaultFlag"].sum())),
        "Orphan customer keys in fact": (0, int((fact["CustomerKey"] == -1).sum())),
        "Current customer versions": (len(stg_c), int(dim_c[(dim_c["IsCurrent"] == 1) & (dim_c["CustomerKey"] > 0)].shape[0])),
    }
    print("\nRECONCILIATION")
    for k, (a, b) in checks.items():
        status = "PASS" if a == b else "FAIL"
        print(f"  {k:<36} expected={a:<18} actual={b:<18} {status}")
        log(f"Check: {k}", 0, status, echo=False)
    pd.DataFrame(audit).to_sql("EtlAuditLog", con, index=False)

    # indexes for query performance
    for sql in ["CREATE INDEX ix_fms_date ON FactMonthlyStatement(DateKey)",
                "CREATE INDEX ix_fms_cust ON FactMonthlyStatement(CustomerKey)",
                "CREATE INDEX ix_fms_rs ON FactMonthlyStatement(RepaymentStatusKey)",
                "CREATE INDEX ix_fco_cust ON FactCreditOutcome(CustomerKey)"]:
        con.execute(sql)
    con.commit()
    con.close()
    print(f"\nWarehouse written to {DB.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
