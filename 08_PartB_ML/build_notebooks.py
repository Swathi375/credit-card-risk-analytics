# Regenerates the notebook SOURCE (cells) from code. NOTE: this overwrites outputs; re-run the notebooks afterwards.
# Usage: python build_notebooks.py [01 02 03 04]
import sys
import nbformat as nbf
from pathlib import Path
NB = Path(__file__).resolve().parent / "notebooks"
def md(s): return nbf.v4.new_markdown_cell(s.strip())
def code(s): return nbf.v4.new_code_cell(s.strip())
SETUP = '''
import sys, warnings
from pathlib import Path
sys.path.insert(0, str(Path.cwd().parent))          # notebooks/ -> 08_PartB_ML/
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, matplotlib.pyplot as plt, seaborn as sns
from credit_features import *
FIG = Path.cwd().parent / "figures"; DATA = Path.cwd().parent / "data"; MODELS = Path.cwd().parent / "models"
for p in (FIG, DATA, MODELS): p.mkdir(exist_ok=True)
sns.set_theme(style="whitegrid", palette="deep"); plt.rcParams["figure.dpi"] = 110
RANDOM_STATE = 42
pd.set_option("display.max_columns", 50); pd.set_option("display.width", 160)
'''

# ===================================================================== NOTEBOOK 1
nb1 = [md("""
# Notebook 1 – Data Extraction, Profiling & Pre-processing
**Project:** Credit card default risk – Part B (Predictive Modelling)

**Objective:** predict whether a credit card customer will **default on next month's payment** (binary classification), using six months of repayment history, balances and payments plus demographics.

**Data source:** extracted directly from the Part A data warehouse (`vw_ML_CustomerFeatures`, which pivots `FactMonthlyStatement` + `FactCreditOutcome` + `DimCustomer`). Original public data: Yeh & Lien (2009), *Default of Credit Card Clients*, UCI Machine Learning Repository (CC BY 4.0).

This notebook covers: dataset criteria check → profiling → data-quality issues → missing-value imputation → feature engineering → outlier detection & handling → categorical encoding → feature scaling → leakage-safe train/test split.
"""), code(SETUP),
md("## 1. Extract from the data warehouse"),
code('''
df_raw = load_from_warehouse()
print("Shape:", df_raw.shape)
n_features = df_raw.shape[1] - 2              # minus CustomerID (identifier) and the target
print(f"Records: {len(df_raw):,}   Feature columns: {n_features}")
assert len(df_raw) >= 1000 and n_features >= 15, "Dataset does not meet the mandatory criteria"
print("Mandatory criteria met: >= 1,000 records and >= 15 features")
df_raw.head()
'''),
md("## 2. Profiling"),
code('''
profile = pd.DataFrame({
    "dtype": df_raw.dtypes.astype(str),
    "non_null": df_raw.notna().sum(),
    "nulls": df_raw.isna().sum(),
    "unique": df_raw.nunique(),
    "example": df_raw.iloc[0].astype(str),
})
profile
'''),
code('''
print("Duplicate CustomerIDs:", df_raw["CustomerID"].duplicated().sum())
print("Fully duplicated feature rows:", df_raw.drop(columns="CustomerID").duplicated().sum())
df_raw.describe().T.round(1)
'''),
code('''
for c in ["Gender", "Education", "MaritalStatus", TARGET]:
    print(f"\\n{c}:\\n", df_raw[c].value_counts(dropna=False).to_string())
'''),
md("## 3. Data-quality issues"),
code('''
dq = {
    "Education = 'Unknown' (undocumented code 0)": (df_raw["Education"] == "Unknown").sum(),
    "Education = 'Other' (undocumented codes 4-6)": (df_raw["Education"] == "Other").sum(),
    "MaritalStatus = 'Unknown'": (df_raw["MaritalStatus"] == "Unknown").sum(),
    "Negative bill amounts (credit balances)": (df_raw[BILLS] < 0).sum().sum(),
    "Bill above credit limit (Sep)": (df_raw["Bill_Sep"] > df_raw["CreditLimit"]).sum(),
    "Customers with zero bills in all 6 months": (df_raw[BILLS] == 0).all(axis=1).sum(),
}
pd.Series(dq, name="count").to_frame()
'''),
code('''
# Repayment-status coding inconsistency: status 1 (1 month late) almost never appears before September
status_by_month = pd.DataFrame({m: df_raw[f"PayStatus_{m}"].value_counts() for m in MONTHS[::-1]}).fillna(0).astype(int)
status_by_month
'''),
md("""
**Findings.** The 35 fully duplicated feature rows belong to different CustomerIDs (mostly inactive cards with identical zero profiles), so they are legitimate and kept. There are no NULLs in the warehouse extract, but there **is** hidden missingness: 468 customers have an undocumented education code (14 coded 0 and 454 coded 4–6, mapped to *Unknown/Other* in the ETL; their meaning is not documented, so both are treated as missing) and 54 have no marital status. Status code **1** is almost absent from April–August yet appears 3,688 times in September, which points to a change in how the issuer coded repayment status rather than a real behavioural shift. This matters for interpretation: the most recent month's status will look disproportionately predictive. Negative bills are legitimate credit balances (overpayment) and are kept.
"""),
md("## 4. Missing values: identification and imputation strategy"),
code('''
df = mark_missing(df_raw)
miss = df.isna().sum().to_frame("missing"); miss["pct"] = (miss["missing"] / len(df) * 100).round(2)
miss = miss[miss["missing"] > 0]; display(miss)
fig, ax = plt.subplots(figsize=(6, 2.6))
miss["pct"].plot.barh(ax=ax, color="#c0392b"); ax.set_xlabel("% missing"); ax.set_title("Hidden missing values after recoding")
plt.tight_layout(); plt.savefig(FIG / "01_missing_values.png"); plt.show()
'''),
md("""
**Strategy.** Both affected columns are categorical with < 2% missing, so **mode imputation** (`SimpleImputer(strategy="most_frequent")`) is proportionate. Dropping rows would discard defaulters, and model-based imputation is unjustified at this rate. In addition, a **binary missing-indicator** for Education is created, because notebook 2 shows that customers with missing education default far less often (about 7% vs 22%). The missingness is *informative*, and imputing alone would erase that signal. Numeric columns have no missing values, but a **median imputer** is still placed in the pipeline so the model is robust to missing values in future scoring data. All imputers are fitted on the **training set only**, inside the sklearn `Pipeline`.
"""),
code('''
# demonstration of the imputer's effect (fitted on the training split later; shown here for transparency)
from sklearn.impute import SimpleImputer
imp = SimpleImputer(strategy="most_frequent")
before = df["Education"].value_counts(dropna=False)
after = pd.Series(imp.fit_transform(df[["Education"]]).ravel()).value_counts()
pd.concat([before.rename("before"), after.rename("after")], axis=1)
'''),
md("## 5. Feature engineering"),
code('''
df = engineer_features(df)
print("Engineered features:", ENGINEERED)
df[ENGINEERED].describe().T.round(3)
'''),
md("""
| Feature | Business meaning |
|---|---|
| `Util_Sep` | Latest balance ÷ credit limit, i.e. how stretched the customer is |
| `AvgUtil_6M` | Average utilisation over six months |
| `PayToBill_6M` | Total paid ÷ total billed, a repayment discipline ratio (capped at 5) |
| `DelinquentMonths_6M` | Number of months with a late payment |
| `MaxDelay_6M` | Worst delay in months |
| `BillTrend_6M` | Change in balance from April to September relative to the limit (rising debt) |
| `ZeroPaymentMonths_6M` | Months with no payment at all |
"""),
md("## 6. Outlier detection and handling"),
code('''
def iqr_outliers(s):
    q1, q3 = s.quantile([.25, .75]); iqr = q3 - q1
    return ((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum()
out_tbl = pd.DataFrame({
    "IQR outliers": {c: iqr_outliers(df[c]) for c in MONEY + ["Age"]},
    "|z| > 3": {c: (np.abs((df[c] - df[c].mean()) / df[c].std()) > 3).sum() for c in MONEY + ["Age"]},
    "max": df[MONEY + ["Age"]].max(),
})
out_tbl["IQR %"] = (out_tbl["IQR outliers"] / len(df) * 100).round(1)
out_tbl
'''),
code('''
w = Winsorizer(0.01, 0.99).fit(df[MONEY])
capped = pd.DataFrame(w.transform(df[MONEY]), columns=MONEY)
cols = ["CreditLimit", "Bill_Sep", "Pay_Sep"]
fig, axes = plt.subplots(2, 3, figsize=(13, 5.5))
for i, c in enumerate(cols):
    sns.boxplot(x=df[c], ax=axes[0, i], color="#e59866"); axes[0, i].set_title(f"{c} – raw")
    sns.boxplot(x=capped[c], ax=axes[1, i], color="#5dade2"); axes[1, i].set_title(f"{c} – winsorised 1st/99th pct")
plt.tight_layout(); plt.savefig(FIG / "01_outliers_before_after.png"); plt.show()
'''),
md("""
**Decision.** Monetary variables are heavily right-skewed: 8–10% of bill and payment values are IQR outliers (credit limit 0.6%), and the engineered ratios have long tails (Sep utilisation reaches 6.5× the limit). These are **genuine** high-value customers, not errors, so deleting them would bias the model against affluent customers. Instead, all monetary columns and engineered ratios are **winsorised at the 1st and 99th percentiles**, with the percentiles learned from the training data only (the custom `Winsorizer` transformer). This limits their leverage on Logistic Regression while keeping every customer. Tree models are largely insensitive to outliers, but use the same capped inputs for comparability.
"""),
md("## 7. Leakage-safe train/test split"),
code('''
from sklearn.model_selection import train_test_split
train, test = train_test_split(df, test_size=0.20, stratify=df[TARGET], random_state=RANDOM_STATE)
print(f"Train {train.shape}  default rate {train[TARGET].mean():.3%}")
print(f"Test  {test.shape}  default rate {test[TARGET].mean():.3%}")
train.to_csv(DATA / "train.csv", index=False); test.to_csv(DATA / "test.csv", index=False)
'''),
md("""
The split is **stratified** to preserve the 22% default rate. The test set (20%) is then held out and not used again until the final evaluation in notebook 4. Every statistic used for imputation, winsorising, encoding and scaling is learned from `train` only.
"""),
md("## 8. Categorical encoding and feature scaling"),
code('''
pre = build_preprocessor(scale=True)
X_train = pre.fit_transform(train[FEATURES]); X_test = pre.transform(test[FEATURES])
names = pre.get_feature_names_out()
print("Processed matrix:", X_train.shape)
enc = pre.named_transformers_
print("Label/ordinal encoding – Education:", dict(enumerate(enc["edu"].named_steps["label"].categories_[0])))
print("Label encoding – Gender:", dict(enumerate(enc["gender"].named_steps["label"].categories_[0])))
print("One-hot encoding – MaritalStatus columns:", [n for n in names if n.startswith("MaritalStatus")])
'''),
code('''
Xtr = pd.DataFrame(X_train, columns=names)
Xtr[["CreditLimit", "Bill_Sep", "Age", "Util_Sep", "Education", "Gender"]].describe().T[["mean", "std", "min", "max"]].round(3)
'''),
md("""
**Encoding choices**
- **Education → ordinal label encoding** (High School < University < Graduate School), because the categories have a natural order that a linear model can use as one monotonic feature.
- **Gender → binary label encoding** (two categories, so one column is enough).
- **MaritalStatus → one-hot encoding** (nominal, with no order).
- **Repayment status codes** are already ordinal integers (-2 … 8) and are kept numeric.

**Scaling.** `StandardScaler` (z-scores) for Logistic Regression, which is scale-sensitive and regularised. Tree models receive the same pipeline with `scale=False`, since splits are scale-invariant.
"""),
code('''
pd.DataFrame(X_train, columns=names).assign(**{TARGET: train[TARGET].values}).to_csv(DATA / "train_processed_reference.csv", index=False)
pd.DataFrame(X_test, columns=names).assign(**{TARGET: test[TARGET].values}).to_csv(DATA / "test_processed_reference.csv", index=False)
print("Saved processed reference matrices (models re-fit the pipeline inside CV)")
'''),
md("""
## Summary
- 30,000 customers × 23 source features (+7 engineered), which meets the dataset criteria.
- Hidden missingness recoded and mode-imputed; numeric median imputers added for robustness.
- Outliers detected (IQR, z-score) and winsorised rather than deleted.
- Ordinal, binary-label and one-hot encoding applied according to each variable's measurement scale.
- All fitted transformations live in one `ColumnTransformer`, which is re-fitted inside every cross-validation fold in notebook 3, so there is no leakage.
""")]

# ===================================================================== NOTEBOOK 2
nb2 = [md("""
# Notebook 2 – Exploratory Data Analysis
EDA is performed on the **training split only**, so that nothing learned from the test set influences modelling decisions.
Sections: univariate → bivariate → multivariate → trends → anomalies → feature relevance.
"""), code(SETUP),
code('''
train = pd.read_csv(DATA / "train.csv")
train["Default"] = train[TARGET].map({0: "No default", 1: "Default"})
PAL = {"No default": "#2e86c1", "Default": "#c0392b"}
print(train.shape)
'''),
md("## 1. Univariate analysis"),
code('''
fig, ax = plt.subplots(1, 4, figsize=(17, 3.6))
vc = train["Default"].value_counts()
ax[0].bar(vc.index, vc.values, color=[PAL[k] for k in vc.index]); ax[0].set_title("Target class balance")
for i, v in enumerate(vc.values): ax[0].text(i, v, f"{v/len(train):.1%}", ha="center", va="bottom")
sns.histplot(train["CreditLimit"] / 1000, bins=40, ax=ax[1], color="#5d6d7e"); ax[1].set_title("Credit limit (NT$ 000s)")
sns.histplot(train["Age"], bins=30, ax=ax[2], color="#5d6d7e"); ax[2].set_title("Age")
sns.histplot(np.sign(train["Bill_Sep"]) * np.log1p(train["Bill_Sep"].abs()), bins=50, ax=ax[3], color="#5d6d7e")
ax[3].set_title("Sep bill (signed log scale)")
plt.tight_layout(); plt.savefig(FIG / "02_univariate.png"); plt.show()
print("Skewness:", train[["CreditLimit", "Bill_Sep", "Pay_Sep", "Age"]].skew().round(2).to_dict())
'''),
code('''
fig, ax = plt.subplots(1, 3, figsize=(15, 3.4))
for a, c in zip(ax, ["Education", "MaritalStatus", "Gender"]):
    train[c].fillna("Missing").value_counts().plot.bar(ax=a, color="#7d3c98"); a.set_title(c); a.tick_params(axis="x", rotation=20)
plt.tight_layout(); plt.savefig(FIG / "02_univariate_categorical.png"); plt.show()
'''),
md("## 2. Bivariate analysis: what separates defaulters?"),
code('''
port = train[TARGET].mean()
fig, ax = plt.subplots(2, 3, figsize=(16, 8))
for a, c in zip(ax.ravel(), ["PayStatus_Sep", "MaxDelay_6M", "DelinquentMonths_6M", "Education", "MaritalStatus", "Gender"]):
    g = train.groupby(train[c].fillna("Missing"))[TARGET].agg(["mean", "size"])
    g = g[g["size"] >= 30]
    a.bar(g.index.astype(str), g["mean"] * 100, color=["#c0392b" if r > port else "#2e86c1" for r in g["mean"]])
    a.axhline(port * 100, ls="--", color="grey"); a.set_title(f"Default rate by {c}"); a.set_ylabel("%")
    a.tick_params(axis="x", rotation=20)
plt.tight_layout(); plt.savefig(FIG / "02_default_rate_by_category.png"); plt.show()
'''),
code('''
fig, ax = plt.subplots(1, 3, figsize=(16, 4))
sns.boxplot(data=train, x="Default", y="CreditLimit", palette=PAL, ax=ax[0], showfliers=False); ax[0].set_title("Credit limit")
sns.violinplot(data=train.assign(U=train["Util_Sep"].clip(-0.2, 1.3)), x="Default", y="U", palette=PAL, ax=ax[1], cut=0)
ax[1].set_title("Utilisation (Sep, clipped)")
sns.boxplot(data=train, x="Default", y="PayToBill_6M", palette=PAL, ax=ax[2], showfliers=False); ax[2].set_title("Payment ÷ bill (6M)")
plt.tight_layout(); plt.savefig(FIG / "02_numeric_by_target.png"); plt.show()
train.groupby("Default")[["CreditLimit", "Util_Sep", "PayToBill_6M", "Age", "DelinquentMonths_6M"]].median().round(3)
'''),
code('''
from scipy import stats
rows = []
for c in ["CreditLimit", "Age", "Util_Sep", "PayToBill_6M", "Bill_Sep", "Pay_Sep"]:
    a, b = train.loc[train[TARGET] == 1, c], train.loc[train[TARGET] == 0, c]
    u, p = stats.mannwhitneyu(a, b)
    rows.append({"feature": c, "median_default": a.median(), "median_no_default": b.median(), "Mann-Whitney p": p})
for c in ["Education", "MaritalStatus", "Gender"]:
    chi2, p, *_ = stats.chi2_contingency(pd.crosstab(train[c].fillna("Missing"), train[TARGET]))
    rows.append({"feature": c, "chi2": chi2, "chi2 p": p})
pd.DataFrame(rows).round(4)
'''),
md("## 3. Multivariate analysis"),
code('''
num_cols = ["CreditLimit", "Age"] + STATUS[:3] + BILLS[:3] + PAYS[:3] + ENGINEERED + [TARGET]
corr = train[num_cols].corr(method="spearman")
plt.figure(figsize=(13, 10))
sns.heatmap(corr, cmap="RdBu_r", center=0, annot=True, fmt=".2f", annot_kws={"size": 7}, square=True, cbar_kws={"shrink": .7})
plt.title("Spearman correlation matrix (robust to skew)"); plt.tight_layout(); plt.savefig(FIG / "02_correlation_heatmap.png"); plt.show()
corr[TARGET].drop(TARGET).sort_values(key=abs, ascending=False).head(10).round(3)
'''),
code('''
print("Bill amount inter-month correlation (multicollinearity):")
train[BILLS].corr().round(2)
'''),
code('''
sample = train.sample(2000, random_state=RANDOM_STATE)
g = sns.pairplot(sample[["PayStatus_Sep", "Util_Sep", "PayToBill_6M", "CreditLimit", "Default"]].assign(
        Util_Sep=lambda d: d.Util_Sep.clip(-0.2, 1.3), PayToBill_6M=lambda d: d.PayToBill_6M.clip(0, 2)),
    hue="Default", palette=PAL, plot_kws={"alpha": .35, "s": 12}, diag_kind="kde", height=2.3)
g.fig.suptitle("Pairwise relationships (2,000-customer sample)", y=1.02); g.savefig(FIG / "02_pairplot.png"); plt.show()
'''),
code('''
train["LimitBand"] = pd.qcut(train["CreditLimit"], 5, labels=["Q1 low", "Q2", "Q3", "Q4", "Q5 high"])
pv = train.pivot_table(index="MaxDelay_6M", columns="LimitBand", values=TARGET, aggfunc="mean", observed=True)
cnt = train.pivot_table(index="MaxDelay_6M", columns="LimitBand", values=TARGET, aggfunc="size", observed=True)
plt.figure(figsize=(8, 4.5))
sns.heatmap(pv.where(cnt >= 30) * 100, annot=True, fmt=".0f", cmap="Reds", cbar_kws={"label": "default rate %"})
plt.title("Default rate: worst delay × credit-limit quintile (cells n≥30)"); plt.tight_layout()
plt.savefig(FIG / "02_interaction_delay_limit.png"); plt.show()
'''),
md("## 4. Trends over the six months"),
code('''
order = MONTHS[::-1]
trend = pd.DataFrame({
    "Mean bill": [train.groupby("Default")[f"Bill_{m}"].mean() for m in order],
    "Mean payment": [train.groupby("Default")[f"Pay_{m}"].mean() for m in order],
    "Delinquent %": [train.groupby("Default")[f"PayStatus_{m}"].apply(lambda s: (s > 0).mean() * 100) for m in order]}, index=order)
fig, ax = plt.subplots(1, 3, figsize=(16, 3.8))
for a, k in zip(ax, trend.columns):
    d = pd.DataFrame(trend[k].tolist(), index=order)
    for grp in d.columns: a.plot(order, d[grp], marker="o", label=grp, color=PAL[grp])
    a.set_title(f"{k} by month"); a.legend(frameon=False)
plt.tight_layout(); plt.savefig(FIG / "02_monthly_trends.png"); plt.show()
'''),
md("## 5. Statistical anomalies"),
code('''
fig, ax = plt.subplots(1, 2, figsize=(14, 3.8))
sbm = pd.DataFrame({m: (train[f"PayStatus_{m}"] == 1).mean() * 100 for m in order}, index=["status=1 %"]).T
sbm.plot.bar(ax=ax[0], legend=False, color="#c0392b"); ax[0].set_title("Share coded '1 month late' – coding break in Sep")
neg = pd.Series({m: (train[f"Bill_{m}"] < 0).mean() * 100 for m in order})
neg.plot.bar(ax=ax[1], color="#7f8c8d"); ax[1].set_title("% of statements with a negative (credit) balance")
plt.tight_layout(); plt.savefig(FIG / "02_anomalies.png"); plt.show()
print("Customers paying more than billed in Sep:", (train["Pay_Sep"] > train["Bill_Aug"].clip(lower=0)).mean().round(3))
print("Customers over limit in Sep:", (train["Util_Sep"] > 1).mean().round(3))
'''),
md("## 6. Feature relevance (mutual information)"),
code('''
from sklearn.feature_selection import mutual_info_classif
Xmi = train[NUMERIC].fillna(0)
mi = pd.Series(mutual_info_classif(Xmi, train[TARGET], random_state=RANDOM_STATE), index=NUMERIC).sort_values(ascending=False)
plt.figure(figsize=(8, 6)); mi.head(15)[::-1].plot.barh(color="#1f618d")
plt.title("Top 15 features by mutual information with default"); plt.tight_layout(); plt.savefig(FIG / "02_mutual_information.png"); plt.show()
mi.head(15).round(4)
'''),
md("""## Key EDA findings
1. **Imbalanced target:** 22.1% of customers default, so accuracy alone is misleading. ROC-AUC, PR-AUC, recall and F1 are used, and class weighting is tuned.
2. **Repayment behaviour dominates.** The default rate rises steeply with September repayment status (about 12–16% for codes −2 to 0, 34% for one month late, and around 70% for two months or more). It also rises with the number of delinquent months (11% with none, about 70% with six). The strongest Spearman correlations with default are `DelinquentMonths_6M` (0.39), `MaxDelay_6M` (0.38) and `PayStatus_Sep` (0.30), and the mutual-information ranking agrees.
3. **Capacity and discipline matter.** Defaulters have lower credit limits (median NT$90k vs NT$150k), higher utilisation (0.50 vs 0.27) and repay a smaller share of their bills (6.5% vs 13.6%). All of these differences are significant (Mann-Whitney p < 0.001).
4. **Interaction:** at every level of delay, higher-limit customers default less often (e.g. with no delay, 17% in the lowest limit quintile vs 9% in the highest). The two effects add to each other rather than duplicate, which supports models that can capture interactions.
5. **Demographics are weak predictors.** Age shows no difference (p = 0.60). Gender, education and marital status are statistically significant but the effects are small (men 24% vs women 21%). They are kept for completeness but checked later for fairness.
6. **Multicollinearity:** monthly bill amounts are correlated at 0.80–0.95. This argues for regularised Logistic Regression and cautious coefficient interpretation.
7. **Anomalies:** there is a status-coding break in September, negative (credit) balances, 7% of customers over their limit, and **informative missingness** (missing education is linked to low default), so a missing-indicator feature was added.
"""),
]

# ===================================================================== NOTEBOOK 3
nb3 = [md("""
# Notebook 3 – Model Development & Hyperparameter Tuning
Three classifiers are compared, each wrapped in a **single sklearn Pipeline** (pre-processing + model) so that imputation, winsorising, encoding and scaling are re-fitted inside every CV fold:

| Model | Why it is included |
|---|---|
| Logistic Regression | Interpretable, regulator-friendly scorecard baseline |
| Random Forest | Non-linear bagged ensemble, robust to outliers and interactions |
| XGBoost | Gradient boosting, typically state-of-the-art on tabular credit data |

**Tuning metric: ROC-AUC.** It is threshold-independent and insensitive to the 78/22 imbalance. The decision threshold is chosen separately in notebook 4 using business costs.
**Imbalance handling:** `class_weight="balanced"` (LR), `"balanced_subsample"` (RF) and `scale_pos_weight` (XGB) are part of the search space.
"""), code(SETUP),
code('''
import time, joblib
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedKFold, GridSearchCV, RandomizedSearchCV
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.dummy import DummyClassifier
from xgboost import XGBClassifier
from scipy.stats import randint, uniform, loguniform

train = pd.read_csv(DATA / "train.csv")
X, y = train[FEATURES], train[TARGET]
cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=RANDOM_STATE)
SCORING = {"roc_auc": "roc_auc", "avg_precision": "average_precision", "f1": "f1", "recall": "recall", "precision": "precision"}
results = {}
print(X.shape, f"positives {y.mean():.3%}")
'''),
md("## 0. Baseline"),
code('''
from sklearn.model_selection import cross_validate
base = cross_validate(Pipeline([("pre", build_preprocessor()), ("clf", DummyClassifier(strategy="stratified", random_state=RANDOM_STATE))]),
                      X, y, cv=cv, scoring=SCORING)
print({k: round(v.mean(), 3) for k, v in base.items() if k.startswith("test_")})
'''),
md("## 1. Logistic Regression (grid search)"),
code('''
lr_pipe = Pipeline([("pre", build_preprocessor(scale=True)),
                    ("clf", LogisticRegression(max_iter=3000, solver="liblinear", random_state=RANDOM_STATE))])
lr_grid = {"clf__C": [0.001, 0.01, 0.1, 1, 10], "clf__penalty": ["l1", "l2"], "clf__class_weight": [None, "balanced"]}
t = time.time()
lr_search = GridSearchCV(lr_pipe, lr_grid, cv=cv, scoring=SCORING, refit="roc_auc", n_jobs=1).fit(X, y)
print(f"{len(lr_search.cv_results_['params'])} candidates in {time.time()-t:.0f}s")
print("Best params:", lr_search.best_params_, "| CV ROC-AUC:", round(lr_search.best_score_, 4))
results["Logistic Regression"] = lr_search
'''),
code('''
r = pd.DataFrame(lr_search.cv_results_)
fig, ax = plt.subplots(figsize=(7, 3.8))
for (pen, cw), g in r.groupby(["param_clf__penalty", r["param_clf__class_weight"].astype(str)]):
    ax.plot(g["param_clf__C"].astype(float), g["mean_test_roc_auc"], marker="o", label=f"{pen}, class_weight={cw}")
ax.set_xscale("log"); ax.set_xlabel("C (inverse regularisation strength)"); ax.set_ylabel("CV ROC-AUC")
ax.set_title("Logistic Regression – tuning curve"); ax.legend(frameon=False, fontsize=8)
plt.tight_layout(); plt.savefig(FIG / "03_lr_tuning_curve.png"); plt.show()
'''),
md("## 2. Random Forest (randomised search)"),
code('''
rf_pipe = Pipeline([("pre", build_preprocessor(scale=False)),
                    ("clf", RandomForestClassifier(n_jobs=-1, random_state=RANDOM_STATE))])
rf_space = {"clf__n_estimators": [200, 300],
            "clf__max_depth": [6, 8, 10, 14, None],
            "clf__min_samples_leaf": [5, 10, 20, 50],
            "clf__max_features": ["sqrt", 0.3],
            "clf__class_weight": [None, "balanced_subsample"]}
t = time.time()
rf_search = RandomizedSearchCV(rf_pipe, rf_space, n_iter=8, cv=cv, scoring=SCORING, refit="roc_auc",
                               random_state=RANDOM_STATE, n_jobs=1).fit(X, y)
print(f"8 candidates x 3 folds in {time.time()-t:.0f}s")
print("Best params:", rf_search.best_params_, "| CV ROC-AUC:", round(rf_search.best_score_, 4))
results["Random Forest"] = rf_search
'''),
md("## 3. XGBoost (randomised search)"),
code('''
spw = (y == 0).sum() / (y == 1).sum()
xgb_pipe = Pipeline([("pre", build_preprocessor(scale=False)),
                     ("clf", XGBClassifier(tree_method="hist", eval_metric="logloss", n_jobs=-1, random_state=RANDOM_STATE))])
xgb_space = {"clf__n_estimators": randint(150, 500),
             "clf__learning_rate": loguniform(0.02, 0.2),
             "clf__max_depth": randint(2, 7),
             "clf__min_child_weight": randint(1, 20),
             "clf__subsample": uniform(0.6, 0.4),
             "clf__colsample_bytree": uniform(0.5, 0.5),
             "clf__reg_lambda": loguniform(0.1, 20),
             "clf__scale_pos_weight": [1, spw]}
t = time.time()
xgb_search = RandomizedSearchCV(xgb_pipe, xgb_space, n_iter=20, cv=cv, scoring=SCORING, refit="roc_auc",
                                random_state=RANDOM_STATE, n_jobs=1).fit(X, y)
print(f"20 candidates x 3 folds in {time.time()-t:.0f}s")
print("Best params:", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in xgb_search.best_params_.items()})
print("CV ROC-AUC:", round(xgb_search.best_score_, 4))
results["XGBoost"] = xgb_search
'''),
md("## 4. Tuning summary"),
code('''
rows = []
for name, s in results.items():
    i = s.best_index_; r = s.cv_results_
    rows.append({"model": name, **{m: f"{r['mean_test_'+m][i]:.4f} ± {r['std_test_'+m][i]:.4f}" for m in SCORING},
                 "fit_time_s": round(r["mean_fit_time"][i], 1), "candidates": len(r["params"])})
summary = pd.DataFrame(rows).set_index("model"); summary.to_csv(DATA / "cv_tuning_summary.csv"); summary
'''),
code('''
fig, ax = plt.subplots(figsize=(8, 3.8))
data = [pd.DataFrame(s.cv_results_)["mean_test_roc_auc"] for s in results.values()]
ax.boxplot(data, tick_labels=list(results)); ax.set_ylabel("Mean CV ROC-AUC per candidate")
ax.set_title("Sensitivity to hyperparameters (spread across all tried candidates)")
plt.tight_layout(); plt.savefig(FIG / "03_tuning_sensitivity.png"); plt.show()
'''),
code('''
for name, s in results.items():
    joblib.dump(s.best_estimator_, MODELS / f"{name.lower().replace(' ', '_')}.joblib")
    pd.Series(s.best_params_).astype(str).to_csv(MODELS / f"{name.lower().replace(' ', '_')}_best_params.csv")
print("Saved tuned pipelines:", sorted(p.name for p in MODELS.glob("*.joblib")))
'''),
]

# ===================================================================== NOTEBOOK 4
nb4 = [md("""
# Notebook 4 – Comparative Evaluation & Model Diagnostics
The tuned pipelines are evaluated on the **untouched 20% test set** (6,000 customers) and compared using:
confusion matrices · precision / recall / F1 · ROC-AUC · precision-recall AUC · Brier score & probability RMSE · 5-fold cross-validation · McNemar significance test · cost-based threshold selection · calibration · gains/lift · interpretability (coefficients, permutation importance, partial dependence).
"""), code(SETUP),
code('''
import joblib
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, average_precision_score,
                             brier_score_loss, log_loss, confusion_matrix, ConfusionMatrixDisplay, RocCurveDisplay,
                             PrecisionRecallDisplay, roc_curve)
from sklearn.model_selection import StratifiedKFold, cross_validate, cross_val_predict
from sklearn.calibration import calibration_curve
from sklearn.inspection import permutation_importance, PartialDependenceDisplay
from scipy.stats import chi2

train, test = pd.read_csv(DATA / "train.csv"), pd.read_csv(DATA / "test.csv")
Xtr, ytr, Xte, yte = train[FEATURES], train[TARGET], test[FEATURES], test[TARGET]
models = {n: joblib.load(MODELS / f"{n.lower().replace(' ', '_')}.joblib") for n in ["Logistic Regression", "Random Forest", "XGBoost"]}
COL = {"Logistic Regression": "#2874a6", "Random Forest": "#239b56", "XGBoost": "#c0392b"}
proba = {n: m.predict_proba(Xte)[:, 1] for n, m in models.items()}
print("Test set:", Xte.shape, f"default rate {yte.mean():.3%}")
'''),
md("## 1. Test-set metrics at the default 0.5 threshold"),
code('''
def metrics(y, p, thr=0.5):
    yhat = (p >= thr).astype(int)
    return {"accuracy": accuracy_score(y, yhat), "precision": precision_score(y, yhat), "recall": recall_score(y, yhat),
            "f1": f1_score(y, yhat), "roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
            "brier": brier_score_loss(y, p), "rmse_proba": np.sqrt(brier_score_loss(y, p)), "log_loss": log_loss(y, p)}
test_tbl = pd.DataFrame({n: metrics(yte, p) for n, p in proba.items()}).T.round(4)
test_tbl.to_csv(DATA / "test_metrics_threshold_0.5.csv"); test_tbl
'''),
code('''
fig, ax = plt.subplots(1, 3, figsize=(15, 4))
for a, (n, p) in zip(ax, proba.items()):
    ConfusionMatrixDisplay(confusion_matrix(yte, (p >= .5).astype(int)), display_labels=["No default", "Default"]).plot(ax=a, cmap="Blues", colorbar=False, values_format=",")
    a.set_title(n)
plt.suptitle("Confusion matrices – test set, threshold 0.5"); plt.tight_layout(); plt.savefig(FIG / "04_confusion_matrices.png"); plt.show()
'''),
code('''
fig, ax = plt.subplots(1, 2, figsize=(13, 5))
from sklearn.metrics import precision_recall_curve
for n, p in proba.items():
    fpr, tpr, _ = roc_curve(yte, p); pr, rc, _ = precision_recall_curve(yte, p)
    ax[0].plot(fpr, tpr, color=COL[n], label=f"{n} (AUC = {roc_auc_score(yte, p):.3f})")
    ax[1].plot(rc, pr, color=COL[n], label=f"{n} (AP = {average_precision_score(yte, p):.3f})")
ax[0].set_xlabel("False positive rate"); ax[0].set_ylabel("True positive rate")
ax[1].set_xlabel("Recall"); ax[1].set_ylabel("Precision")
ax[0].plot([0, 1], [0, 1], "k--", lw=1, label="Chance"); ax[0].set_title("ROC curves"); ax[0].legend(loc="lower right")
ax[1].axhline(yte.mean(), ls="--", color="grey", label=f"Baseline ({yte.mean():.2f})"); ax[1].set_title("Precision-Recall curves"); ax[1].legend()
plt.tight_layout(); plt.savefig(FIG / "04_roc_pr_curves.png"); plt.show()
'''),
md("## 2. Robustness: 5-fold stratified cross-validation on the training data"),
code('''
cv5 = StratifiedKFold(5, shuffle=True, random_state=RANDOM_STATE)
cv_scores = {n: cross_validate(m, Xtr, ytr, cv=cv5, scoring=["roc_auc", "average_precision", "f1"], n_jobs=1) for n, m in models.items()}
cv_tbl = pd.DataFrame({n: {k.replace("test_", ""): f"{v.mean():.4f} ± {v.std():.4f}" for k, v in s.items() if k.startswith("test_")}
                       for n, s in cv_scores.items()}).T
cv_tbl.to_csv(DATA / "cv5_summary.csv"); display(cv_tbl)
plt.figure(figsize=(7, 3.6))
plt.boxplot([s["test_roc_auc"] for s in cv_scores.values()], tick_labels=list(cv_scores)); plt.ylabel("ROC-AUC per fold")
plt.title("5-fold CV ROC-AUC distribution"); plt.tight_layout(); plt.savefig(FIG / "04_cv5_boxplot.png"); plt.show()
'''),
md("## 3. Are the differences statistically significant? (McNemar test on test predictions)"),
code('''
def mcnemar(y, a, b):
    ca, cb = (a == y), (b == y)
    n01, n10 = int((ca & ~cb).sum()), int((~ca & cb).sum())
    stat = (abs(n01 - n10) - 1) ** 2 / max(n01 + n10, 1)
    return n01, n10, stat, 1 - chi2.cdf(stat, 1)
pred = {n: (p >= .5).astype(int) for n, p in proba.items()}
names = list(pred); rows = []
for i in range(3):
    for j in range(i + 1, 3):
        n01, n10, s, p = mcnemar(yte.values, pred[names[i]], pred[names[j]])
        rows.append({"A": names[i], "B": names[j], "A right/B wrong": n01, "A wrong/B right": n10, "chi2": round(s, 2), "p-value": round(p, 4)})
pd.DataFrame(rows)
'''),
code('''
from scipy.stats import ttest_rel
for a_, b_ in [("XGBoost", "Random Forest"), ("XGBoost", "Logistic Regression"), ("Random Forest", "Logistic Regression")]:
    t, p = ttest_rel(cv_scores[a_]["test_roc_auc"], cv_scores[b_]["test_roc_auc"])
    print(f"Paired t-test on fold AUCs {a_} vs {b_}: t={t:.2f}, p={p:.4f}")
print("(Caveat: CV folds overlap, so fold scores are not independent; treat p-values as indicative.)")
'''),
md("""
## 4. Business-driven decision threshold
A threshold of 0.5 is arbitrary. For a card issuer, **missing a defaulter (false negative)** costs far more (the written-off balance) than **wrongly flagging a good customer** (a review call, or a temporary limit freeze). This analysis *assumes* FN : FP cost = **5 : 1**, and that ratio should be agreed with the risk team. The threshold is chosen on **out-of-fold training predictions**, never on the test set, and then applied once to the test set.
"""),
code('''
COST_FN, COST_FP = 5, 1
thr_grid = np.linspace(0.05, 0.9, 86); chosen = {}
fig, ax = plt.subplots(figsize=(8, 4))
for n, m in models.items():
    oof = cross_val_predict(m, Xtr, ytr, cv=cv5, method="predict_proba", n_jobs=1)[:, 1]
    cost = [COST_FN * ((oof < t) & (ytr == 1)).sum() + COST_FP * ((oof >= t) & (ytr == 0)).sum() for t in thr_grid]
    chosen[n] = thr_grid[int(np.argmin(cost))]
    ax.plot(thr_grid, np.array(cost) / len(ytr), label=f"{n} (best t={chosen[n]:.2f})", color=COL[n])
ax.set_xlabel("Decision threshold"); ax.set_ylabel("Expected cost per customer"); ax.set_title("Cost curve (FN=5, FP=1) – out-of-fold training predictions")
ax.legend(frameon=False); plt.tight_layout(); plt.savefig(FIG / "04_cost_curves.png"); plt.show()
'''),
code('''
rows = {}
for n, p in proba.items():
    t = chosen[n]; yhat = (p >= t).astype(int)
    tn, fp, fn, tp = confusion_matrix(yte, yhat).ravel()
    rows[n] = {"threshold": round(t, 2), **{k: round(v, 4) for k, v in metrics(yte, p, t).items() if k in ["precision", "recall", "f1"]},
               "TP": tp, "FP": fp, "FN": fn, "TN": tn, "cost": COST_FN * fn + COST_FP * fp,
               "cost vs 0.5": COST_FN * ((p < .5) & (yte == 1)).sum() + COST_FP * ((p >= .5) & (yte == 0)).sum()}
thr_tbl = pd.DataFrame(rows).T; thr_tbl.to_csv(DATA / "test_metrics_cost_threshold.csv"); thr_tbl
'''),
md("## 5. Calibration: can the probabilities be trusted as PDs?"),
code('''
fig, ax = plt.subplots(figsize=(6, 5))
for n, p in proba.items():
    fp_, mp = calibration_curve(yte, p, n_bins=10, strategy="quantile"); ax.plot(mp, fp_, marker="o", label=n, color=COL[n])
ax.plot([0, 1], [0, 1], "k--", label="Perfect"); ax.set_xlabel("Predicted probability"); ax.set_ylabel("Observed default rate")
ax.set_title("Reliability diagram (test)"); ax.legend(frameon=False); plt.tight_layout(); plt.savefig(FIG / "04_calibration.png"); plt.show()
'''),
md("## 6. Gains / lift: value of ranking customers by risk"),
code('''
def gains(y, p, bins=10):
    d = pd.DataFrame({"y": y.values, "p": p}).sort_values("p", ascending=False).reset_index(drop=True)
    d["decile"] = pd.qcut(d.index, bins, labels=range(1, bins + 1))
    g = d.groupby("decile", observed=True)["y"].agg(["size", "sum", "mean"])
    g["cum_capture"] = g["sum"].cumsum() / d["y"].sum(); g["lift"] = g["mean"] / d["y"].mean(); return g
gtab = {n: gains(yte, p) for n, p in proba.items()}
fig, ax = plt.subplots(1, 2, figsize=(13, 4))
for n, g in gtab.items():
    ax[0].plot(np.r_[0, np.arange(10, 101, 10)], np.r_[0, g["cum_capture"] * 100], marker="o", label=n, color=COL[n])
    ax[1].plot(range(1, 11), g["lift"], marker="o", label=n, color=COL[n])
ax[0].plot([0, 100], [0, 100], "k--", label="Random"); ax[0].set_xlabel("% customers reviewed (highest risk first)"); ax[0].set_ylabel("% defaulters captured"); ax[0].set_title("Cumulative gains"); ax[0].legend(frameon=False)
ax[1].axhline(1, ls="--", color="grey"); ax[1].set_xlabel("Risk decile"); ax[1].set_ylabel("Lift"); ax[1].set_title("Lift by decile")
plt.tight_layout(); plt.savefig(FIG / "04_gains_lift.png"); plt.show()
best = test_tbl["roc_auc"].idxmax()
print(f"{best}: top 10% captures {gtab[best]['cum_capture'].iloc[0]:.1%} of defaulters; top 30% captures {gtab[best]['cum_capture'].iloc[2]:.1%}")
gtab[best].round(3)
'''),
md("## 7. Interpretability"),
code('''
lr = models["Logistic Regression"]
coef = pd.Series(lr.named_steps["clf"].coef_[0], index=lr.named_steps["pre"].get_feature_names_out())
top = coef[coef.abs().sort_values(ascending=False).index[:15]]
plt.figure(figsize=(8, 5.5)); top[::-1].plot.barh(color=["#c0392b" if v > 0 else "#2874a6" for v in top[::-1]])
plt.title("Logistic Regression – standardised coefficients (red = raises default odds)"); plt.tight_layout()
plt.savefig(FIG / "04_lr_coefficients.png"); plt.show()
print("Odds ratios per +1 SD:"); np.exp(top).round(3)
'''),
code('''
perm = {}
for n in ["XGBoost", "Random Forest"]:
    r = permutation_importance(models[n], Xte, yte, scoring="roc_auc", n_repeats=5, random_state=RANDOM_STATE, n_jobs=1)
    perm[n] = pd.Series(r.importances_mean, index=FEATURES)
pi = pd.DataFrame(perm).sort_values("XGBoost", ascending=False)
pi.head(12)[::-1].plot.barh(figsize=(8, 5.5), color=[COL["XGBoost"], COL["Random Forest"]])
plt.xlabel("Drop in test ROC-AUC when shuffled"); plt.title("Permutation importance (model-agnostic)")
plt.tight_layout(); plt.savefig(FIG / "04_permutation_importance.png"); plt.show()
pi.head(12).round(4)
'''),
code('''
fig, ax = plt.subplots(1, 3, figsize=(15, 3.8))
pdp_X = Xtr.sample(3000, random_state=RANDOM_STATE).copy()
int_cols = pdp_X.select_dtypes("integer").columns; pdp_X[int_cols] = pdp_X[int_cols].astype(float)
PartialDependenceDisplay.from_estimator(models["XGBoost"], pdp_X,
                                        ["PayStatus_Sep", "CreditLimit", "PayToBill_6M"], ax=ax, kind="average")
plt.suptitle("XGBoost – partial dependence of default probability"); plt.tight_layout()
plt.savefig(FIG / "04_partial_dependence.png"); plt.show()
'''),
md("## 8. Fairness check: performance by gender and age band"),
code('''
p = proba[best]; t = chosen[best]
grp = test.assign(pred=(p >= t).astype(int), proba=p, AgeBand=pd.cut(test["Age"], [20, 25, 35, 45, 55, 80]))
rows = []
for col in ["Gender", "AgeBand"]:
    for k, g in grp.groupby(col, observed=True):
        rows.append({"group": f"{col}={k}", "n": len(g), "actual default rate": g[TARGET].mean(), "flag rate": g["pred"].mean(),
                     "recall": recall_score(g[TARGET], g["pred"]), "roc_auc": roc_auc_score(g[TARGET], g["proba"])})
pd.DataFrame(rows).round(3)
'''),
md("## 9. Comparative synthesis"),
code('''
final = test_tbl[["roc_auc", "pr_auc", "f1", "recall", "precision", "brier"]].join(
    pd.Series({n: cv_scores[n]["test_roc_auc"].mean() for n in models}, name="cv5_roc_auc")).join(
    thr_tbl[["threshold", "recall", "precision", "cost"]].add_suffix("@cost_thr"))
final.to_csv(DATA / "final_model_comparison.csv"); final
'''),
md("""### Synthesis
| | Logistic Regression | Random Forest | XGBoost |
|---|---|---|---|
| Test ROC-AUC | 0.756 | 0.778 | **0.783** |
| Test PR-AUC | 0.502 | 0.560 | **0.564** |
| 5-fold CV ROC-AUC | 0.767 ± 0.006 | 0.787 ± 0.004 | **0.788 ± 0.005** |
| Brier score (lower is better) | 0.192 | 0.135 | **0.134** |
| Recall @ cost-optimal threshold | 0.697 (t = 0.40) | 0.665 (t = 0.20) | **0.759** (t = 0.16) |
| Expected cost @ cost threshold (FN = 5, FP = 1) | 3,512 | 3,462 | **3,298** |

1. **XGBoost is the best model on every ranking and cost metric**, but its lead over Random Forest is **not statistically significant**: McNemar p = 0.097, and the paired t-test on CV folds gives p = 0.51. Both tree ensembles are **significantly better than Logistic Regression** (McNemar p < 0.001; fold t-tests p ≈ 0.002).
2. **The default 0.5 threshold is wrong for this business.** At 0.5, XGBoost catches only 37% of defaulters. With the 5:1 cost assumption, a threshold of 0.16 (chosen on out-of-fold training predictions) raises recall to **76%** and cuts expected cost by **26%** (4,448 → 3,298) on the test set.
3. **Ranking value:** reviewing the riskiest **10%** of customers finds **32%** of all defaulters (lift 3.2×); the riskiest 30% find **64%**.
4. **Calibration:** the class-weighted LR inflates its probabilities (Brier 0.192). Its scores rank customers reasonably but cannot be read as probabilities of default without recalibration. XGBoost (trained without re-weighting) is much better calibrated.
5. **Drivers agree with the Part A diagnostics:** September repayment status dominates the permutation importance, followed by the number of delinquent months, the latest balance, worst delay and utilisation. In LR, each extra SD of delinquent months multiplies the odds of default by 1.75, while a higher credit limit lowers them (OR 0.84). Missing education has OR 0.39, which confirms the informative-missingness finding.
6. **Fairness:** recall (0.74 vs 0.79) and AUC (0.785 vs 0.778) are similar for women and men. Men and younger customers are flagged more often, which mostly reflects their higher actual default rates. Gender should still be removed in production and the impact re-tested.
7. **Caveat:** September status is the single most important input, and it is also the month affected by the source coding break. Performance on a dataset with consistent coding could differ.

**Recommendation:** deploy **XGBoost** with the cost-based threshold for collections prioritisation. Keep **Logistic Regression** as the transparent challenger model and use it for reason codes in customer communications.
"""),
]
ONLY = sys.argv[1:]
for name, cells in [("01_extraction_profiling_preprocessing", nb1), ("02_exploratory_data_analysis", nb2),
                    ("03_model_training_tuning", nb3), ("04_evaluation_diagnostics", nb4)]:
    if ONLY and not any(name.startswith(o) for o in ONLY): continue
    nb = nbf.v4.new_notebook(); nb.cells = cells
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nbf.write(nb, NB / f"{name}.ipynb")
print("notebooks written")
