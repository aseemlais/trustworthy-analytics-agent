# Task 30 · Continuous regression checks

[Evaluations](https://trustworthy-retail.vercel.app/evaluations) · [CI runs](https://github.com/aseemlais/trustworthy-analytics-agent/actions/workflows/ci.yml)

## What runs automatically

On pull requests to main and pushes to main, GitHub Actions builds an isolated PostgreSQL database from synthetic data and exercises the in-process agent with provider credentials removed. It runs the 40 original questions, compares answerable results with reference query rows and checks the expected response type for other cases. It checks the benchmark fingerprint and matches IDs, splits and types against the pinned Task 13 rules report.

The initial Task 30 local run retained all 15 baseline passes. The remaining 25 cases require model assistance. Zero tokens were used. This measures local rule coverage. The private 200-case benchmark and deployed model router need separate live evaluation.

A lost pass fails CI even if a new pass offsets it. A failed case with an unexpected status, nonzero token usage or changed case set also fails. Latency is informational because runners differ. New passes remain visible until a maintainer deliberately updates the baseline. A passing check cannot detect every change in SQL semantics or explain the cause of a failure.

## Compare two versions

1. Open two runs in CI history. Download and unzip each **offline-regression** artifact within 30 days. The Actions summary also lists changes by case ID.
2. Open **Evaluations → Regression tracking**. The initial comparison is a fixed local snapshot. It does not poll GitHub.
3. Choose the earlier JSON as **Baseline** and the newer one as **Candidate**. Select **Compare**. A gain is a failed case that now passes. A regression is the reverse. Mean milliseconds and total tokens include every matched case.
4. Investigate changed IDs privately. Use **Reset** to clear the comparison. The browser sends no files to the server.

## Optional manual live comparison

From the api directory on each revision, run the same command with the same model and dataset. Use a fresh terminal without preconfigured model or reader variables to get prompts for the Neon reader URL, Groq model ID and hidden key. This consumes provider quota.

```bash
uv run --frozen --no-dev python evaluate.py --split dev --pause 12
```

Save baseline-live-dev.json under a distinct name after each run to avoid overwriting it. This evaluates 24 development cases through the in-process single-model evaluator. For the full approved edition, place the private questions-200.jsonl in evals locally and add `--approved-200 --split all` in place of `--split dev`. Check availability before interpreting differences. A timeout can look like a regression. Use two reports with matching fingerprints, mode and case sets. Legacy files without a fingerprint belong in the earlier reports view.

Feedback remains subject to owner review. CI never edits prompts, examples, benchmark answers or deployments. The report includes case metadata and measurements only. No questions, generated SQL, answer rows or feedback are included.
