# Task 21.3 — Supervised routing study

From api, use a separate Python environment with scikit-learn 1.8.0, imbalanced-learn 0.14.2 and xgboost-cpu 3.2.0. Keep the private files and output outside git.

```bash
python router_study.py /path/to/audit.csv /path/to/training-cases.json /path/to/output
```

Use the Task 21.2C audit with its matching Task 21.2B pack. The script checks feature consistency, coverage and group isolation. GroupKFold holds out each group once across five folds. All preprocessing and sampling fit inside training folds. SMOTENC treats the first three features as numeric and the remaining flags as categorical. Synthetic counts can be fractional, so treat oversampling as exploratory.

Read routes.csv with 0 for fast and 1 for strong. B passes either way, F only on fast, S only on strong and N never. Lowercase interrupted cases and local decisions are excluded. The rules column uses the original question extractor. Only the first choice is evaluated. This replay cannot estimate repair, fallback or end-to-end latency.

In results.json, balanced_pass_drop reports the average change in total passes lost when shuffling each feature within held-out folds ten times for balanced logistic regression. Negative values indicate an improvement after shuffling. Correlated features and small samples limit interpretation.

Compare with fixed tiers before promoting any candidate. Selecting a winner on these folds is exploratory and requires independent validation.
