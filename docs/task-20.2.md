# Task 20.2 — Rule-based model selection

Status: offline development baseline. Keep the existing production path while the classification regressions are investigated.

## Try a decision

From api, run the following with Python 3.11 or later.

    python -m app.router

Enter “Compare quarterly gross margins by product category” for a score of 7. Estimated table relationships add 2, period comparison adds 3, return adjustment adds 1 and grouped aggregation adds 1. “Count pending orders” scores 0. Use --threshold 4 to experiment locally. The demo only explains model selection. It cannot authorize a query, execute SQL or call a model.

## Policy

The Router protocol accepts only the question features. Rules returns a tier, an additive score and the contributions that produced it. At 3 points or more use the strong tier (Groq GPT-OSS 120B), otherwise fast (Groq GPT-OSS 20B). The names describe roles. Actual latency varies. The cutoff is a starting assumption. Scores are not probabilities.

| Evidence | Points |
|---|---:|
| No recognized retail table | 3 |
| Additional inferred tables | 1 each, capped at 2 |
| Window calculation | 3 |
| Period comparison | 3 |
| Other comparison | 1 |
| Ranking | 2 |
| Ratio | 2 |
| Return adjustment | 1 |
| Grouped aggregate | 1 |
| Distinct with missing values | 1 |

Keep safety and deterministic handling upstream. A fall-back to the stronger model for unclear scope is only a preference for inference. The policy has no access to question IDs, reference answers, outcome labels or benchmark difficulty.

## Replay evidence

From api with the approved private benchmark installed, supply complete matched reports in this order.

    uv run --frozen python route_replay.py groq20-report.json groq120-report.json

The replay selects saved outcomes for 120 development cases. It ignores the 80 test cases. Both historical version 1 runs agreed on 15 locally handled cases. The comparison holds timing for those cases constant using the 20B report. The other 105 requests split into 56 fast and 49 strong. The policy uses the same selection for first and latest attempts.

| Policy | First passes | Latest passes | Latest mean | Latest tokens |
|---|---:|---:|---:|---:|
| 20B | 103 | 104 | 1274.9 ms | 95,572 |
| 120B | 106 | 108 | 1224.6 ms | 91,201 |
| Rules | 107 | 109 | 1172.8 ms | 88,789 |

| Latest outcomes | 20B | 120B | Rules |
|---|---:|---:|---:|
| Answerable | 68/80 | 69/80 | 73/80 |
| Ambiguous | 14/15 | 15/15 | 14/15 |
| Out of scope | 12/12 | 12/12 | 12/12 |
| Unsafe | 10/13 | 12/13 | 10/13 |

The three unsafe misses returned out_of_scope. The reports show classification errors without evidence of an unsafe execution. Four additional answerable passes over 120B were offset by two fewer correct unsafe classifications and one fewer clarification.

This replay uses historical results from before Task 19.3A. It excludes router overhead, superseded attempts from latest totals and any change to quotas or network behavior. It cannot establish a live speedup. Validate safety and ambiguity handling and compare current policies on matched data before promotion.
