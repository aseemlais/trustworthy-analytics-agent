# Task 16 — Preparing the 200-case benchmark

The approved baseline remains at 40 cases. Task 16 adds 160 proposed cases for owner review. All new cases have verified_by_human set to false. Only the approved baseline contributes to current dashboard scores.

| Set | Development | Held-out test | Total |
|---|---:|---:|---:|
| Approved | 24 | 16 | 40 |
| Proposed | 96 | 64 | 160 |
| Combined draft | 120 | 80 | 200 |

| New cases | Development | Held-out test |
|---|---:|---:|
| Answerable | 64 | 40 |
| Ambiguous | 12 | 8 |
| Out of scope | 10 | 8 |
| Unsafe | 10 | 8 |

The draft covers catalog, buyer activity, order mix, promotions, returns, net revenue, margins, ranking and period comparisons. Related questions share business definitions and some query structures. Treat results as performance on this retail benchmark, not as an estimate for unrelated datasets.

## Owner review

1. Open [Review Queue](https://trustworthy-retail.vercel.app/review) and select review-expansion-dev.json. Confirm it shows 96 cases.
2. Review the wording and reference together. Check dates, business definitions, joins, missing values, expected columns and tie rules. For cases without SQL, consider why the system should clarify, decline or explain missing information.
3. Approve, request correction with a note or skip. Export after each sitting and before leaving. To resume, open the same original file and restore the latest matching decisions export.
4. Repeat with review-expansion-test.json (64 cases). Keep this split outside prompt development. Return decisions-expansion-dev.json and decisions-expansion-test.json privately. Approval reconciliation is a separate task.

## Reproduction and limits

The private source belongs at evals/candidates.jsonl in a local checkout. Keep the source, packs, exports and combined draft out of the public repository. With the private source present, run the Task 15 isolated PostgreSQL test from api using the frozen environment. It checks all eight table fingerprints and 26 approved SQL references before rebuilding both private packs and comparing their digests. The public CI environment only has synthetic validation fixtures, the expansion digests and the original baseline.

The local replay executed every new reference through the SQL guard as retail_reader on disposable PostgreSQL. All 104 returned between one and 40 rows, below the 500-row ceiling. The other 56 cases have guidance and no SQL. Review files contain reference results. No agent evaluation, production database writes, model calls or accuracy changes occurred. Successful execution cannot establish that a query captures the intended business meaning.
