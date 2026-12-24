# Task 21.2A — Feature extraction audit

## Decision

Keep version 1 for the rule-based router and existing experiments. Version 2 is an offline candidate for a larger paired dataset. No deployment, provider calls, label edits or held-out cases were needed.

## Coverage

Counts show questions with a nonzero value, not the sum of mentions. The 120 development cases include 91 comparable model pairs, 26 locally handled cases and three interrupted first attempts.

| Signal | All 120, v1 | All 120, v2 | Paired 91, v1 | Paired 91, v2 |
|---|---:|---:|---:|---:|
| Explicit full date | 6 | 6 | 0 | 0 |
| Window | 0 | 0 | 0 | 0 |
| Period comparison | 6 | 7 | 0 | 1 |
| Calendar period | — | 31 | — | 27 |
| Elapsed time | — | 3 | — | 3 |
| Return date basis | — | 1 | — | 1 |
| Time breakdown | — | 3 | — | 3 |

All six questions with full dates and all six original period comparisons took the local path. No development question requested a clear window calculation. Synthetic unit tests exercise that code without creating artificial labelled observations. The additional comparison is a before-and-after request. One observation is insufficient to establish predictive value.

Version 2 distinguishes full date mentions from month, year, quarter and relative periods. It recognizes named dates, duration and same-day phrases, return-based date filters and requested time grouping. It narrows window cues such as running totals and avoids treating a comparison between stores in one year as a comparison between years. These are wording cues. They do not establish SQL intent, resolve ambiguous dates or authorize queries. Numeric dates are detected by shape without calendar validation.

## Paired comparison

We reused Task 21.2's three-fold partitions and checked for duplicate v2 vectors crossing folds. Only question-derived inputs reach the classifier. Scalers and weights are fit within each training split. The 88 labelled rows supply training and validation subsets. The three neither-pass cases count only in policy replay.

| Validation grouping | Weighted version | Passes / 91 | 120B-only wins caught / 9 | 120B selections |
|---|---|---:|---:|---:|
| Identical inputs | v1 | 80 | 4 | 25 |
| Identical inputs | v2 | 80 | 4 | 23 |
| Whole topics and identical inputs | v1 | 77 | 0 | 10 |
| Whole topics and identical inputs | v2 | 77 | 0 | 8 |

Unweighted logistic regression always selected 20B and passed 79/91 in both versions and splits. The selections are historical simulations. No real cost or latency saving has been measured. The fixed rule selector still achieved 83/91 in Task 21.2. The separate live benchmark remains 113/120.

## Reproduce

From api, use the private Task 21.1 export and the unchanged dev204.jsonl development pack.

    uv run --script feature_audit.py Task21.1.json dev204.jsonl > ../../feature-audit.json

The private JSON contains before-and-after coverage, classifier comparisons and a 19-column matrix keyed by separate audit IDs. Join labels by ID only. Never use IDs as model inputs. The v1 training loader deliberately does not accept this experimental schema.

## Task 21.2B priorities

Collect fresh model-dependent questions across multiple topics. Include running totals, moving averages and per-group rankings, explicit date ranges, before-and-after comparisons, elapsed time and return versus sale dates. Pair them with single-period region comparisons and single totals versus time breakdowns. Keep related variants together during validation. Check local routing before spending provider quota. Keep the five positive finance examples from dominating decisions by collecting more independent paired evidence outside finance.
