# Part 2 Presentation – Predictive Modelling (target 6 minutes)

| # | Slide | Show | Say (summary) | Time |
|---|---|---|---|---|
| 1 | Title & question | "Who will default next month?" | Binary classification on 30,000 customers, 23 source features + 7 engineered. | 0:20 |
| 2 | Data & pre-processing | Missing values chart, outlier before/after | Extracted from the DW view; hidden missingness recoded, imputed and flagged; winsorised rather than deleted; ordinal / label / one-hot encoding; all inside a Pipeline (no leakage). | 1:00 |
| 3 | Key EDA findings | Default by category, interaction heatmap | Repayment delay dominates; low limit and high utilisation add risk; demographics are weak; informative missingness; coding break in Sep. | 1:00 |
| 4 | Models & tuning | Tuning curve, CV summary table | LR (grid), RF and XGBoost (randomised search), 3-fold stratified CV, ROC-AUC objective, class weighting in the search space. | 0:50 |
| 5 | Results | ROC/PR curves, comparison table | See `08_PartB_ML/data/final_model_comparison.csv` for the numbers to quote. | 1:00 |
| 6 | Business threshold | Cost curve, confusion matrix at the cost threshold | FN cost 5× FP; threshold chosen on out-of-fold predictions; recall rises sharply. | 0:40 |
| 7 | Interpretability & fairness | Permutation importance, PDP, fairness table | Same drivers as the Part A diagnostics; limits of interpretation; similar performance across gender and age. | 0:40 |
| 8 | Recommendations | 3 bullets | Collections prioritisation by score decile; limit policy for low-limit/high-utilisation customers; monitor and recalibrate. | 0:30 |

## Likely questions
- **Why ROC-AUC as the tuning metric?** It is threshold-free and robust to the 22% positive rate. The business threshold is set separately using costs.
- **Why is accuracy not the headline?** Predicting "no default" for everyone already gives 78% accuracy.
- **How did you avoid data leakage?** The split happens first; every imputer, winsoriser, encoder and scaler sits inside the Pipeline, so it is re-fitted within each CV fold; the threshold is chosen on out-of-fold training predictions; the test set is used once.
- **Is the model fair?** Gender and age-band recall and AUC are reported in notebook 4, section 8. Gender is a protected attribute: in production it should be removed and its effect tested.
- **Why did XGBoost/RF only slightly beat LR?** The signal is dominated by a few monotonic behavioural variables that a linear model captures well. Non-linear models add value mainly through interactions (limit × delay).
