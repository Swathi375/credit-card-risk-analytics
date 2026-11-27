import json, subprocess
from pathlib import Path
from PIL import Image
HERE = Path(__file__).resolve().parent; ROOT = HERE.parent; F = "08_PartB_ML/figures/"
def img(rel, cap, width=6.2):
    w, h = Image.open(ROOT / rel).size
    return {"t": "img", "path": str(ROOT / rel), "ratio": h / w, "width": width, "caption": cap}
P = lambda s: {"t": "p", "text": s}; H1 = lambda s: {"t": "h1", "text": s}; H2 = lambda s: {"t": "h2", "text": s}
B = lambda *xs: {"t": "bullets", "items": list(xs)}
T = lambda header, rows, widths=None, caption=None: {"t": "table", "header": header, "rows": rows, "widths": widths, "caption": caption}

blocks = [
 {"t": "title", "text": "Predicting Credit Card Default"},
 {"t": "subtitle", "text": "Part B – Technical Synthesis Report: Data Pre-processing, EDA, Machine Learning and Model Evaluation"},
 {"t": "kv", "items": [["Author", "[Your name]"], ["Project type", "Personal portfolio project (modelled on DBS B9IS107 Part B)"],
   ["Tools", "Python 3, pandas, NumPy, scikit-learn, XGBoost, Matplotlib, Seaborn, Jupyter"],
   ["Data", "Extracted from the Part A data warehouse (vw_ML_CustomerFeatures): 30,000 customers × 23 features"], ["Date", "November 2026"]]},
 {"t": "pagebreak"}, {"t": "toc"}, {"t": "pagebreak"},

 H1("Executive Summary"),
 P("A card issuer loses the outstanding balance whenever a customer defaults. This project builds a model that predicts, at the end of a statement month, which customers will **default on next month's payment**, so that collections and credit-limit actions can be targeted in advance. Using 30,000 customers and six months of behaviour taken from the Part A warehouse, three classifiers were developed and tuned: Logistic Regression, Random Forest and XGBoost."),
 B("**XGBoost performed best**: test ROC-AUC 0.783, PR-AUC 0.564, 5-fold CV ROC-AUC 0.788 ± 0.005. Its lead over Random Forest is not statistically significant, but both tree ensembles significantly outperform Logistic Regression (McNemar p < 0.001).",
   "**The decision threshold matters more than the algorithm.** At the default 0.5 cut-off, XGBoost finds only 37% of defaulters. A cost-based threshold (0.16, assuming a missed defaulter costs five times a false alarm) raises recall to **76%** and cuts expected misclassification cost by **26%**.",
   "**Targeting value:** reviewing the riskiest 10% of customers captures 32% of all defaulters (lift 3.2×); the riskiest 30% captures 64%.",
   "**Drivers:** recent repayment delay, the number of delinquent months, utilisation and a low credit limit, which matches the diagnostic findings of Part A. Demographics add little.",
   "**Recommendation:** use XGBoost scores to prioritise collections, keep Logistic Regression as a transparent challenger and reason-code model, and recalibrate monthly with drift monitoring."),

 H1("1. Business Problem and Objectives"),
 P("The Part A diagnostics showed that default is concentrated among customers with recent payment delays, high utilisation and low limits, but they describe groups, not individuals. The business needs an **individual probability of default (PD) score** for each customer every month, in order to (1) rank customers for early collections contact, (2) support limit decisions, and (3) give finance a forward-looking exposure estimate."),
 P("This is framed as **supervised binary classification**: target `DefaultNextMonth` (1 = defaulted in October 2005), with features describing April–September behaviour. Success criteria: rank customers well (ROC-AUC, PR-AUC), capture defaulters at an acceptable false-alarm rate (recall and precision at a business threshold), and produce credible probabilities (Brier score, calibration)."),

 H1("2. Data"),
 P("The modelling table was extracted **directly from the Part A warehouse** through `vw_ML_CustomerFeatures`. This view pivots `FactMonthlyStatement` back to one row per customer and joins `DimCustomer` and `FactCreditOutcome`, so the model uses the same cleansed, reconciled data as the reports. The dataset has **30,000 records and 23 feature columns** (credit limit, gender, education, marital status, age, plus six months each of repayment status, bill amount and payment amount), which meets the mandatory criteria of at least 1,000 rows and 15 features. **22.1%** of customers defaulted, so the classes are moderately imbalanced."),
 P("Seven behavioural features were engineered: September utilisation, six-month average utilisation, payment-to-bill ratio, number of delinquent months, worst delay, balance trend relative to the limit, and number of zero-payment months. This gives 30 model inputs."),

 H1("3. Data Pre-processing and Profiling"),
 P("Profiling (data types, cardinality, descriptive statistics, duplicates and value distributions) found no NULL values but several **hidden quality issues**, summarised below. Every fitted transformation is wrapped in a single scikit-learn `ColumnTransformer` inside a `Pipeline`. The data was split 80/20 (stratified) **before** any fitting, so imputers, winsorisers, encoders and scalers are re-learned inside each cross-validation fold and never see test data."),
 T(["Issue", "Finding", "Treatment and rationale"], [
   ["Hidden missingness", "468 customers (1.6%) with undocumented education codes; 54 with unknown marital status", "Recoded to missing; **mode imputation** (small share, categorical) plus a **missing-indicator** for education, because EDA showed missing education has only a 7% default rate (informative missingness)"],
   ["Outliers", "8–10% of bill/payment values are IQR outliers; utilisation up to 6.5× the limit", "Genuine high-value customers, so **winsorised at the 1st/99th percentiles** (learned on the training data) rather than deleted"],
   ["Negative bills", "3,932 statements", "Kept: legitimate credit balances"],
   ["Duplicate profiles", "35 identical feature rows with different IDs", "Kept: mostly inactive cards with identical zero profiles"],
   ["Status coding break", "Code 1 ('1 month late') absent April–August, 3,688 rows in September", "Kept as-is; flagged as a limitation (Section 9)"]], [0.18, 0.37, 0.45]),
 img(F + "01_outliers_before_after.png", "Figure 1 – Outlier handling: raw vs winsorised distributions", 6.0),
 P("**Encoding** follows each variable's measurement scale: Education → **ordinal label encoding** (High School < University < Graduate School); Gender → **binary label encoding**; Marital status → **one-hot encoding**; repayment-status codes stay as ordinal integers. **Scaling:** `StandardScaler` for Logistic Regression (which is scale-sensitive and regularised). Tree models use the same pipeline without scaling, since their splits are scale-invariant."),

 H1("4. Exploratory Data Analysis"),
 P("EDA was performed on the training split only. Univariate analysis showed strongly right-skewed money variables (September payment skewness 15.3) and a 78/22 class split. The bivariate and multivariate findings that shaped the modelling were:"),
 img(F + "02_default_rate_by_category.png", "Figure 2 – Default rate by behavioural and demographic variables (dashed line = 22.1% average)", 6.4),
 B("**Repayment behaviour dominates.** The default rate is 12–16% for customers who are inactive, revolving or paying in full in September, 34% for one month late, and about 70% for two months or more. It rises from 11% with no delinquent month to about 70% with six. The strongest Spearman correlations with default are delinquent months (0.39), worst delay (0.38) and September status (0.30).",
   "**Capacity and discipline.** Defaulters have lower limits (median NT$90k vs 150k), higher utilisation (0.50 vs 0.27) and repay less of their bill (6.5% vs 13.6%); all Mann-Whitney p < 0.001.",
   "**Interaction.** At every level of delay, higher-limit customers default less (Figure 3). The effects add to each other, which favours models that capture interactions.",
   "**Demographics are weak.** Age shows no difference (p = 0.60). Gender, education and marital status are significant but small (men 24% vs women 21%).",
   "**Multicollinearity.** Monthly bills are correlated at 0.80–0.95, so Logistic Regression needs regularisation and its coefficients must be read with care."),
 img(F + "02_interaction_delay_limit.png", "Figure 3 – Default rate by worst delay × credit-limit quintile", 5.0),

 H1("5. Methodology: Models and Hyperparameter Tuning"),
 T(["Model", "Why chosen", "Search", "Best hyperparameters"], [
   ["Logistic Regression", "Interpretable, regulator-friendly scorecard baseline", "Grid: 20 candidates (C, L1/L2, class weight)", "C = 1, L1 penalty, class_weight = balanced"],
   ["Random Forest", "Bagged trees; non-linear; robust to outliers", "Randomised: 8 candidates", "300 trees, max_depth 14, min_samples_leaf 50, max_features sqrt"],
   ["XGBoost", "Gradient boosting; strong on tabular credit data", "Randomised: 20 candidates over 8 parameters", "321 trees, learning rate 0.033, max_depth 4, min_child_weight 10, subsample 0.73, colsample 0.71"]],
   [0.17, 0.28, 0.25, 0.30]),
 P("All searches used **3-fold stratified cross-validation** on the training set, with **ROC-AUC** as the objective. ROC-AUC was chosen because it is threshold-independent and unaffected by the class ratio; the operating threshold is set separately from business costs (Section 7). Imbalance handling (class weights / `scale_pos_weight`) was included in each search space, so the data decided whether re-weighting helped. It helped Logistic Regression but not the tree ensembles. PR-AUC, F1, precision and recall were recorded for every candidate."),
 img(F + "03_lr_tuning_curve.png", "Figure 4 – Logistic Regression tuning curve: too strong regularisation (small C) hurts; beyond C ≈ 0.1 the gains flatten", 4.8),

 H1("6. Results and Comparative Evaluation"),
 T(["Metric (test set, n = 6,000)", "Logistic Regression", "Random Forest", "XGBoost"], [
   ["ROC-AUC", "0.756", "0.778", "**0.783**"], ["PR-AUC (average precision)", "0.502", "0.560", "**0.564**"],
   ["5-fold CV ROC-AUC (train)", "0.767 ± 0.006", "0.787 ± 0.004", "**0.788 ± 0.005**"],
   ["Accuracy @ 0.5", "0.744", "0.817", "**0.820**"], ["Precision @ 0.5", "0.443", "0.658", "**0.671**"],
   ["Recall @ 0.5", "**0.607**", "0.361", "0.366"], ["F1 @ 0.5", "**0.512**", "0.466", "0.473"],
   ["Brier score / probability RMSE", "0.192 / 0.439", "0.135 / 0.368", "**0.134 / 0.366**"]], [0.34, 0.22, 0.22, 0.22]),
 img(F + "04_roc_pr_curves.png", "Figure 5 – ROC and precision-recall curves on the test set", 6.4),
 img(F + "04_confusion_matrices.png", "Figure 6 – Confusion matrices at the default 0.5 threshold", 6.4),
 P("**Interpretation.** XGBoost ranks customers best on every threshold-free metric, and Random Forest is a close second. The test scores sit within about one point of the cross-validated scores, so there is no sign of overfitting. At 0.5, Logistic Regression *appears* to have the best recall and F1, but that is an artefact of its class weighting, which shifts all its probabilities upwards. Comparing models at a common threshold is misleading, which is why Section 7 sets a threshold per model."),
 P("**Significance.** McNemar's test on test predictions finds both ensembles significantly different from Logistic Regression (χ² = 174 and 187, p < 0.001). Random Forest and XGBoost are **not** significantly different (χ² = 2.75, p = 0.097). Paired t-tests on CV fold AUCs agree (XGBoost vs RF p = 0.51; ensembles vs LR p ≈ 0.002), with the caveat that CV folds overlap. The honest conclusion: **tree ensembles beat the linear model, and the choice between RF and XGBoost is a matter of operational preference.** XGBoost trains about 10× faster and is slightly better calibrated."),

 H1("7. Business Threshold, Calibration and Targeting Value"),
 P("A missed defaulter costs the written-off balance, while a false alarm costs a review call or a temporary limit freeze. Assuming a **5 : 1 cost ratio** (to be agreed with Risk), each model's threshold was chosen to minimise expected cost on **out-of-fold training predictions** and then applied once to the test set."),
 img(F + "04_cost_curves.png", "Figure 7 – Expected cost per customer by threshold (out-of-fold training predictions)", 5.0),
 T(["", "Logistic Regression", "Random Forest", "XGBoost"], [
   ["Cost-optimal threshold", "0.40", "0.20", "0.16"], ["Recall", "0.697", "0.665", "**0.759**"], ["Precision", "0.381", "0.416", "0.372"],
   ["Defaulters caught / missed", "925 / 402", "883 / 444", "**1,007 / 320**"], ["Expected cost (test)", "3,512", "3,462", "**3,298**"],
   ["Expected cost at 0.5", "3,622", "4,489", "4,448"]], [0.34, 0.22, 0.22, 0.22]),
 P("For XGBoost, moving the threshold from 0.5 to 0.16 catches **522 more defaulters** (1,007 vs 485) in a 6,000-customer test set and reduces expected cost by **26%**. That is a larger gain than any algorithm change delivered."),
 img(F + "04_gains_lift.png", "Figure 8 – Cumulative gains and lift by risk decile", 6.2),
 P("**Calibration.** XGBoost and Random Forest probabilities track observed default rates closely. The class-weighted Logistic Regression over-predicts (Brier 0.192), so its scores are usable for ranking but must be recalibrated (e.g. Platt or isotonic scaling) before being used as PDs for provisioning."),

 H1("8. Interpretability"),
 img(F + "04_permutation_importance.png", "Figure 9 – Permutation importance (drop in test ROC-AUC when a feature is shuffled)", 5.0),
 P("Permutation importance, which is model-agnostic and measured on the test set, ranks **September repayment status** first by a wide margin, followed by delinquent months, the latest balance, worst delay, utilisation and credit limit. Logistic Regression tells the same story in odds-ratio form: each standard deviation of delinquent months multiplies the odds of default by **1.75**, worst delay by **1.44** and average utilisation by **1.24**, while a higher credit limit lowers them (**0.84**). The missing-education indicator has an odds ratio of **0.39**, which confirms that the missingness is informative. Partial-dependence plots show a sharp step in risk once September status reaches 2 (two months late) and a declining, flattening effect of credit limit."),
 P("**Fairness check.** At the cost threshold, XGBoost's recall is 0.74 for women and 0.79 for men, with AUC 0.785 vs 0.778. Men and younger customers are flagged more often, which largely mirrors their higher actual default rates. Across age bands, AUC stays between 0.776 and 0.785."),

 H1("9. Limitations of the Model and Its Interpretation"),
 B("**Data vintage and scope:** one issuer, Taiwan, six months in 2005, during a period of known card over-issuance. The model would need re-development and validation on current data before any real use, because population drift is almost certain.",
   "**Coding break:** the most important feature (September status) is the month affected by the status-coding change. Some of its predictive power may come from coding, not behaviour, and performance on consistently coded data could be lower.",
   "**Importance ≠ causation:** permutation importance and partial dependence describe the model, not the world. Correlated features (the six bill amounts) share and dilute importance, and dropping one barely changes the AUC because others substitute for it.",
   "**Linear model readability:** with multicollinear inputs, individual LR coefficients can flip sign (e.g. some older-month bills) even though the overall model is sound, so they should not be read in isolation.",
   "**Cost ratio is an assumption:** the 5 : 1 ratio drives the threshold. A different ratio moves the operating point, so the cost curve should be recomputed with the real loss-given-default and contact costs.",
   "**Protected attributes:** gender and age were used as inputs here for analysis. In production, gender should be excluded and the model tested for disparate impact under the relevant lending regulations.",
   "**Single snapshot:** one observation month means there is no out-of-time validation. A real deployment needs back-testing on later months."),

 H1("10. Strategic Recommendations"),
 {"t": "numbers", "id": 1, "items": [
   "**Prioritise collections with the XGBoost score.** Contact the top two risk deciles first: about 20% of customers containing about 51% of next month's defaulters. Use the cost-based threshold (≈ 0.16) to define the early-intervention list.",
   "**Act on early delay, not just arrears.** The risk step-change at two months late, and the high risk of customers who are revolving at high utilisation, support proactive contact (payment plans, reminders) after the *first* missed payment.",
   "**Review limit policy for low-limit / high-utilisation customers.** Default is 36% below NT$50K limits. Combine score and utilisation when approving limit increases, and use the SCD2 limit history in the warehouse to measure the effect of policy changes.",
   "**Keep a transparent challenger.** Run Logistic Regression alongside XGBoost to provide reason codes (e.g. 'two delinquent months', 'high utilisation') for customer communications and model-risk review.",
   "**Operationalise in the warehouse.** Score monthly from `vw_ML_CustomerFeatures`, write the scores to a new `FactRiskScore` table, and show them in the Tableau dashboard. Monitor population stability (PSI), calibration and AUC each month, and retrain quarterly.",
   "**Fix the data at source.** Raise the repayment-status coding inconsistency with the card-platform owners. Consistent coding is a precondition for trustworthy trend reporting and modelling."]},

 H1("11. Conclusion"),
 P("A leakage-safe pipeline turned warehouse data into a reliable default-prediction model. Tree ensembles significantly outperform Logistic Regression, although the gap is modest (about 0.02–0.03 AUC) because a few monotonic behavioural signals carry most of the information. The largest business gain comes from choosing a **cost-aware decision threshold**, which lets the bank catch three-quarters of next month's defaulters. The model's drivers match the Part A diagnostics, which gives a consistent, explainable story from data warehouse to prediction."),

 H1("References"),
 B("Breiman, L. (2001) 'Random forests', *Machine Learning*, 45(1), pp. 5–32.",
   "Chen, T. and Guestrin, C. (2016) 'XGBoost: a scalable tree boosting system', *Proceedings of the 22nd ACM SIGKDD Conference*, pp. 785–794.",
   "Dietterich, T.G. (1998) 'Approximate statistical tests for comparing supervised classification learning algorithms', *Neural Computation*, 10(7), pp. 1895–1923.",
   "Pedregosa, F. et al. (2011) 'Scikit-learn: machine learning in Python', *Journal of Machine Learning Research*, 12, pp. 2825–2830.",
   "Saito, T. and Rehmsmeier, M. (2015) 'The precision-recall plot is more informative than the ROC plot when evaluating binary classifiers on imbalanced datasets', *PLoS ONE*, 10(3), e0118432.",
   "Yeh, I-C. and Lien, C-H. (2009) 'The comparisons of data mining techniques for the predictive accuracy of probability of default of credit card clients', *Expert Systems with Applications*, 36(2), pp. 2473–2480."),
 H1("Appendix – Reproducibility and authorship"),
 P("All results come from the executed notebooks in `08_PartB_ML/notebooks` (random seed 42) and the tables in `08_PartB_ML/data`. This is a personal portfolio project produced with the help of an AI assistant (Claude, Anthropic) and is not submitted for academic credit. Review every component before presenting it as your own work, and disclose the AI assistance."),
]
spec = {"footer": "Predicting Credit Card Default – Part B Technical Report", "blocks": blocks}
(HERE / "spec.json").write_text(json.dumps(spec))
subprocess.run(["node", "/home/claude/P/tools/build_docx.js", str(HERE / "spec.json"), str(HERE / "PartB_Technical_Report.docx")], check=True)
(HERE / "spec.json").unlink()
