# Task 21.2 — Routing data and class imbalance

## Decision

Keep the rule-based selector as the reference. Explore class weighting first and keep SMOTENC as a sensitivity check. Gather more paired examples across topics before choosing a model. Synthetic vectors cannot tell us how either provider would actually answer a new question.

## Reproduction

From api, run the isolated script with Python 3.11 and private inputs. The second input is the unmodified dev204.jsonl from the private development pack. The script checks the pack digest and recomputes each feature vector. No DB or provider access is needed.

    uv run --script imbalance_probe.py Task21.1.json dev204.jsonl > analysis.json

The JSON contains zero-based validation indices into Task 21.1. The correlation matrix uses feature order followed by the binary target. Null denotes an undefined correlation. Feature summaries give minimum, median, maximum, nonzero count and positive-label nonzero count.

## Method

The 91 first-attempt historical pairs include 71 both-pass, eight fast-only, nine strong-only and three neither-pass. Fit on labelled training rows only. Count all validation rows including neither-pass in policy replay. Predicting 120B on a both-pass case costs a strong call but still passes. The rules row applies the existing initial selector, without retries or fallback. This is a retrospective comparison. Rules were previously developed with access to development evidence. The 113/120 live run used a different pipeline and population.

Three deterministic folds group identical vectors. The stricter split also joins all questions sharing a primary topic tag, transitively. Balance groups by positive count then size. Tags and difficulty are used only for analysis and partitioning. Scale the three counts on training rows only. Use default L2 logistic regression at 0.5 with no tuning. Compare balanced weights, random duplication and two synthetic methods (seed 42, two neighbors, minority resampled to parity). SMOTENC treats the last 12 columns as categorical. No resampling or fitting touches validation data. The analysis is exploratory, with one partition per design. Prior development use and possible cross-tag paraphrases limit generalization claims.

## Results

| Strategy | Topic holdout wins caught / 9 | 120B selections / 91 | Historical passes / 91 | Vector split wins caught / 9 | Vector split passes / 91 |
|---|---:|---:|---:|---:|---:|
| Rules | 6 | 42 | 83 | 6 | 83 |
| Unweighted | 0 | 0 | 79 | 0 | 79 |
| Weighted | 0 | 10 | 77 | 4 | 80 |
| Random duplication | 0 | 10 | 77 | 4 | 80 |
| SMOTE | 0 | 9 | 77 | 4 | 80 |
| SMOTENC | 0 | 8 | 78 | 4 | 81 |

In topic holdout, ordinary SMOTE produced fractional binary flags in 114 of 140 synthetic training rows across the three fits. SMOTENC eliminated fractional flags but can still interpolate counts and combine implausible attributes. Five positive examples share one finance topic. Holding that topic out leaves four positive training examples. The remaining positive topics are catalog (2), customers (1) and ambiguous (1).

## Feature audit and next experiment

Six feature vectors repeat, with no conflicting binary labels among identical vectors. Explicit date count, window and period comparison were always zero. Inspect extractor coverage before expanding the feature set. Monetary (r=0.325) and return adjustment (r=0.303) show the largest positive Pearson associations with the label on 88 rows. Finance concentration may explain them. Avoid selecting features or tuning thresholds using the entire sample.

In Task 21.3, retain a fixed reference, inspect errors by topic and evaluate threshold choices within training folds only. Expand with independently reviewed examples spanning date arithmetic, time grouping, joins, clarification and non-financial questions. Run both models under the same current configuration. Reserve fresh topic families for final confirmation.
