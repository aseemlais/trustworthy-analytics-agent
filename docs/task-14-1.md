# Task 14.1 — Private benchmark review

[Open the Review Queue](https://trustworthy-retail.vercel.app/review) from Evaluations. Review the benchmark's expected behavior before interpreting agent scores. This queue covers the existing 40 cases. It does not collect live questions, grade the model again or expand the benchmark.

## Owner walkthrough

1. Download review-dev.json privately and keep the original unchanged. Open **Review Queue → Open review file** and select it. Start with the 24 development cases.
2. Read the question. For an answerable case, expand **Business definitions** and **Reference SQL**. Check the metric, period, filters, joins, grouping and sort order against the question. Check that the expected result is plausible. For example, a returns join should avoid multiplying sales when an item has several returns.
3. For other cases, decide whether the agent should clarify, refuse or explain the limits of the dataset. No query should run for these cases.
4. Choose **Approve** if the reference is correct. For **Request correction**, first enter a comment explaining the issue. **Skip** leaves the case unresolved. Editing a comment reopens the case. Use the status filter to revisit skipped or pending cases.
5. **Export decisions** and check that decisions-dev.json downloaded before switching files, refreshing or leaving. There is no automatic save. To resume, open the original pack, choose **Restore** and select its matching decisions file. Restore replaces the tab's decisions.
6. Repeat separately with review-test.json and save decisions-test.json. Keep the 16 held-out cases out of prompt tuning. Keep files private and leave secrets and personal information out of comments.
7. Return the exported decisions privately for reconciliation in Task 14.2. The owner must explicitly authorize any official changes. Exports are editable records, not proof of reviewer identity.

## Data checks

All 26 saved SQL results matched a read-only check against the existing Neon retail database. A freshly regenerated local seed-42 database differed on 21. The queue flags those cases. Use the Neon snapshot for this review and skip any result you cannot verify. Investigate dataset drift before treating local and Neon runs as equivalent. Reproducing the reference for q030 does not explain the historical model failure.

## Implementation and verification

Run `uv run --frozen python review_pack.py /path/to/private-directory` from api with a destination outside the checkout. The tool checks the frozen source digest and SQL, emits two private files and refreshes the web digest manifest. Changes to the sources require a new database check. Only the manifest belongs in the web build. The browser checks exact file bytes and validates decision IDs, statuses, comments and split on restore. It keeps the review in tab memory.

Local checks covered Python lint and formatting, 114 tests, web lint, TypeScript and production build. Chromium at 1366 and 375 pixels exercised both files, required correction notes, export, reload, restore and file mismatch rejection. No network requests were observed during local review actions. All official cases remain pending owner review.
