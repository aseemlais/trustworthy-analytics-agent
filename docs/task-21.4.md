# Task 21.4 — Router threshold study

From api in an isolated scikit-learn 1.8.0 environment run

```bash
python tune_router.py audit.csv training-cases.json questions-200.jsonl fast.json strong.json OUTPUT_DIRECTORY
```

Supply private Task 21.2C and 21.2B files, the matching approved benchmark and complete Task 19.2 Groq reports in 20B then 120B order. Keep outputs private.

Five grouped folds reuse the Task 21.3 labels and leakage checks. Scaling and balanced logistic regression fit on winning pairs within each training fold. Both-fail cases count in scoring. Compare all 19 features against the 16 flags alone at 19 cutoffs from 0.05 through 0.95. A score at or above the cutoff selects 120B. Class weighting means the score is not a calibrated probability of success.

Choose maximum passes, breaking ties by fewer 120B choices then fewer features. Refit on all labeled training examples before benchmark replay. Grid results informed selection and are optimistic. The previously inspected benchmark is a separate historical comparison. It cannot establish prospective performance.

The rules baseline uses the existing first decision. Preserve local cases. Select one stored attempt per case and stage including any repairs within that attempt. Latest totals omit superseded attempts. This cannot simulate a live cascade or measure deployment latency.
