# Task 13 — Evaluation Dashboard

[Open Evaluations](https://trustworthy-retail.vercel.app/evaluations)

## Read a report

1. Select a report and choose All, Development or Test. The split selection updates every metric. The case table has separate type and outcome filters.
2. Compare the selected report with the named baseline. Gained and lost refer to changes in pass status for identical case IDs. The comparison shows the baseline value and the selected value minus the baseline. Percentage changes use percentage points.
3. Choose All misses to separate unavailable cases from mismatches. Choose Changed results to inspect individual gains and losses.
4. Choose Task 7 · Retry only to inspect q019 and q024 against their first attempts. Both passed on retry. The original reports remain intact.

## Evidence and interpretation

All scores are provisional while the owner reviews the references. Task 7 live used openai/gpt-oss-120b alongside local rules. Its 24 development and 16 test cases are disjoint. The combined historical result is 37/40 (92.5%). Availability was 38/40 (95%). Of those available, 37/38 passed (97.37%). The two unavailable development cases encountered rate limits. Test case q030 returned an answer that failed the result comparison. The stored metadata cannot establish its root cause. Keep the held-out split separate from prompt development.

The new Task 13 rules-only run used commit 9649506 with Groq disabled and a temporary seed-42 PostgreSQL database. After an initial reference timeout, refreshing local planner statistics with ANALYZE allowed the complete evaluation to run with the original timeout. Both rules-only runs passed 15/40. Unsupported questions contribute to unavailable counts in this mode. No new live model score was measured. Latency across different hosts or modes can reflect environment differences.

Accuracy divides passes by all selected cases. Availability excludes unavailable and timeout statuses. Correct when available divides passes by available cases and shows a dash if none were available. Tokens and latency cover all selected cases, including failures. The Control Room measures individual request delivery separately.

## Compare another report

Run the existing evaluator from api, for example `uv run --frozen python evaluate.py --split dev`. Use the read-only connection and enter credentials only in the local terminal. Save a separate copy of any prior output first. Open JSON accepts one complete split or both from the same benchmark under 1 MB. It compares live imports with Task 7 live and rules imports with Task 7 rules. Refreshing the page clears the import. Matching IDs, types and splits cannot detect altered wording or reference answers under unchanged IDs.

## Maintenance

The source reports live in evals/. Run `uv run --frozen python publish_evals.py` from api to regenerate the field-limited web snapshot. The publisher checks the source totals, IDs, types and splits. No question text, credentials, reference SQL or result rows are included in the public snapshot. Run pytest from api and `node --test tests/evaluations.mjs` from web with Node 24. Deploy the web app after refreshing the snapshot.
