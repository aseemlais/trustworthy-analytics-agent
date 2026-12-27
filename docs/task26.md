# Task 26 • Regional rankings and store drill-down

Task 25 passed 27 scripted checks on the owner's Neon snapshot. Its three live Groq examples returned 40 stores and four regions, with a difference of 36 when requested. Peak overlapping reads were one for combined SQL, two for the DAG and one for sequential. These are functional checks. Session setup affects the elapsed times.

## Run locally

Extract the ZIP and open Git Bash in api. Use Python 3.11 and uv.

    uv run --frozen --no-dev --extra mcp python task26.py

Enter the retail_reader URL at the hidden prompt, or use RETAIL_READER_DATABASE_URL. The six fixed checks use the synthetic snapshot. No Groq key is needed.

    uv run --frozen --no-dev --extra mcp python task26.py "Rank regions by net revenue in November 2026 versus October 2026 and show the top store in the leading region"

Use net revenue, sales (net revenue), gross sales or gross margin. Use versus, vs or compared with. Remove the words starting at “and show” for regional results only. Other phrasings or periods are rejected. This command runs locally and leaves the web app unchanged.

## How it works

1. One guarded read aggregates October and November for all regions. Existing project definitions use completed orders and attribute returns to the order date.
2. Rank by November amount, highest first. Change is November minus October in the same monetary units. A tie selects the alphabetically first region.
3. When requested, the first result determines the allowlisted region for a second guarded store query. This dependency prevents parallel execution. Check that store amounts sum to the selected region for each month. Select the highest November amount, breaking ties by lowest store ID.
4. Return exact decimal strings and local step metadata. Missing monthly values, unexpected groups, row caps and reconciliation failures stop the analysis. Two reads can observe different database snapshots. Use the static dataset for verification.

## Evidence

The six scripted cases cover three metrics, with and without a store request. The reference generator in data/task26_reference.py uses Python decimal arithmetic directly on the source CSVs, independently of the SQL. These are regression fixtures outside the official 200-question benchmark.

For net revenue, West led November with 6,729,901.20, up 535,094.10 from October. Store 31 led West with 753,293.90, up 11,052.20. This ranking describes results and does not establish causes.
