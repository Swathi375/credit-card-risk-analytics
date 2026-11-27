"""
Shared, reusable feature engineering and pre-processing for Part B.
Keeping this in one module guarantees the EDA, modelling and evaluation notebooks
use identical transformations, and lets every sklearn Pipeline fit its
pre-processing INSIDE cross-validation folds (no data leakage).
"""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import MissingIndicator, SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DW_PATH = PROJECT_ROOT / "warehouse" / "CreditRiskDW_prototype.sqlite"
MONTHS = ["Sep", "Aug", "Jul", "Jun", "May", "Apr"]          # most recent first
STATUS = [f"PayStatus_{m}" for m in MONTHS]
BILLS = [f"Bill_{m}" for m in MONTHS]
PAYS = [f"Pay_{m}" for m in MONTHS]
TARGET = "DefaultNextMonth"


def load_from_warehouse(path=DW_PATH):
    """Extract the modelling table from the data warehouse view built in Part A.
    SQL Server equivalent (pyodbc):
        conn = pyodbc.connect('DRIVER={ODBC Driver 18 for SQL Server};SERVER=localhost;'
                              'DATABASE=CreditRiskDW;Trusted_Connection=yes;TrustServerCertificate=yes')
        df = pd.read_sql('SELECT * FROM dbo.vw_ML_CustomerFeatures', conn)
    """
    with sqlite3.connect(path) as con:
        return pd.read_sql("SELECT * FROM vw_ML_CustomerFeatures ORDER BY CustomerID", con)


def engineer_features(df):
    """Row-wise derived features (no statistics learned from data, so safe before the split)."""
    out = df.copy()
    lim = out["CreditLimit"].replace(0, np.nan)
    out["Util_Sep"] = out["Bill_Sep"] / lim
    out["AvgUtil_6M"] = out[BILLS].mean(axis=1) / lim
    pos_bills = out[BILLS].clip(lower=0).sum(axis=1)
    out["PayToBill_6M"] = np.where(pos_bills > 0, out[PAYS].sum(axis=1) / pos_bills.replace(0, np.nan), 1.0)
    out["PayToBill_6M"] = out["PayToBill_6M"].clip(upper=5)        # cap extreme overpayment ratios
    out["DelinquentMonths_6M"] = (out[STATUS] > 0).sum(axis=1)
    out["MaxDelay_6M"] = out[STATUS].clip(lower=0).max(axis=1)
    out["BillTrend_6M"] = (out["Bill_Sep"] - out["Bill_Apr"]) / lim
    out["ZeroPaymentMonths_6M"] = (out[PAYS] == 0).sum(axis=1)
    return out


ENGINEERED = ["Util_Sep", "AvgUtil_6M", "PayToBill_6M", "DelinquentMonths_6M",
              "MaxDelay_6M", "BillTrend_6M", "ZeroPaymentMonths_6M"]
MONEY = ["CreditLimit"] + BILLS + PAYS
NUMERIC = ["Age"] + STATUS + MONEY + ENGINEERED
# continuous, heavy-tailed columns that are winsorised (money + engineered ratios)
WINSOR_COLS = MONEY + ["Util_Sep", "AvgUtil_6M", "PayToBill_6M", "BillTrend_6M"]
EDU_ORDER = [["High School", "University", "Graduate School"]]


def mark_missing(df):
    """'Unknown' (undocumented codes) and 'Other' education are treated as missing values."""
    out = df.copy()
    out["Education"] = out["Education"].replace({"Unknown": np.nan, "Other": np.nan})
    out["MaritalStatus"] = out["MaritalStatus"].replace({"Unknown": np.nan})
    return out


class Winsorizer(BaseEstimator, TransformerMixin):
    """Caps each column at percentiles learned on the TRAINING data only."""
    def __init__(self, lower=0.01, upper=0.99):
        self.lower, self.upper = lower, upper

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        self.lo_ = np.nanquantile(X, self.lower, axis=0)
        self.hi_ = np.nanquantile(X, self.upper, axis=0)
        return self

    def transform(self, X):
        return np.clip(np.asarray(X, dtype=float), self.lo_, self.hi_)

    def get_feature_names_out(self, input_features=None):
        return np.asarray(input_features, dtype=object)


def build_preprocessor(scale=True):
    money_pipe = Pipeline([("impute", SimpleImputer(strategy="median")),
                           ("winsor", Winsorizer(0.01, 0.99))] +
                          ([("scale", StandardScaler())] if scale else []))
    other_num = [c for c in NUMERIC if c not in WINSOR_COLS]
    num_pipe = Pipeline([("impute", SimpleImputer(strategy="median"))] +
                        ([("scale", StandardScaler())] if scale else []))
    edu_pipe = Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                         ("label", OrdinalEncoder(categories=EDU_ORDER))] +
                        ([("scale", StandardScaler())] if scale else []))
    gender_pipe = Pipeline([("label", OrdinalEncoder(categories=[["Female", "Male"]]))])
    marital_pipe = Pipeline([("impute", SimpleImputer(strategy="most_frequent")),
                             ("onehot", OneHotEncoder(handle_unknown="ignore", drop="if_binary"))])
    return ColumnTransformer([
        ("money", money_pipe, WINSOR_COLS),
        ("num", num_pipe, other_num),
        ("edu", edu_pipe, ["Education"]),
        ("gender", gender_pipe, ["Gender"]),
        ("marital", marital_pipe, ["MaritalStatus"]),
        # EDA showed missing education is itself predictive (~7% default rate vs 22%),
        # so a binary flag preserves that signal alongside the mode imputation
        ("edu_missing", MissingIndicator(features="all"), ["Education"]),
    ], verbose_feature_names_out=False)


FEATURES = NUMERIC + ["Education", "Gender", "MaritalStatus"]
