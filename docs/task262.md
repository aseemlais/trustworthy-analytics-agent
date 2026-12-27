# Task 26.2 • Investigating the South revenue decline

## Results from the synthetic snapshot

South's completed order count fell from 1,021 in October 2026 to 619 in November. Stores 11 and 12 went from 430 orders to 25 combined. The other eight stores together gained three orders. Average order value across South rose from 8,842.71 to 8,959.49.

| Net revenue breakdown | Change |
|---|---:|
| Volume at October's average order value | −3,554,767.88 |
| Change in average value at November's order count | +72,289.78 |
| Net revenue | −3,482,478.10 |

The first component uses the unrounded October average and rounds to cents. The second takes the remainder. Changing the baseline can shift the allocation between components.

Gross sales fell 3,647,570.90. Returned merchandise value fell 165,092.80, cushioning the net decline. Returns are valued at paid prices against the original completed order date. This is a second way to reconcile the same change. Do not add it to the volume breakdown.

| Product category | Net revenue change |
|---|---:|
| Home | −840,968.90 |
| Sports | −838,109.80 |
| Stationery | −754,190.60 |
| Apparel | −541,957.80 |
| Kitchen | −507,251.00 |

All five categories declined. The data identifies where the loss occurred. To investigate why orders fell, check order capture, cancellations and operational records for stores 11 and 12 before attributing a cause.

## Reproduce

Extract the ZIP, open api in Git Bash and use uv with Python 3.11.

    uv run --frozen --no-dev --extra mcp python task262.py

Enter the Neon retail_reader URL privately. Expect PASS independent CSV checks followed by the findings. To exercise the same investigation with one optional Groq planning call, run

    uv run --frozen --no-dev --extra mcp python task262.py --groq

Enter the Groq key and reader URL privately if prompted. The runner recognizes GROQ_API_KEY and RETAIL_READER_DATABASE_URL. ROUTER_STRONG_MODEL defaults to openai/gpt-oss-120b. Only the fixed synthetic ranking question and planning instructions go to Groq. The model selects the metric, ranking and store count. A plan mismatch stops execution.

## Execution and limits

This local investigation always targets the largest absolute net revenue decline among the four regions. It first ranks regions and then reads store results for the selected region. Two independent MCP sessions concurrently fetch store financials and regional category totals. Monthly store, category and regional net revenue must agree. The client checks all store counts, amounts, average order values and category amounts against independent CSV calculations before printing results.

The investigation uses the fixed October–November 2026 dataset. Different snapshots may fail the check. Each read uses the existing SQL guard. The 35-second execution budget excludes startup and planning. The script makes no changes to the public application, official benchmark or database. The source repository can rebuild the reference with python -m data.task262_reference from the project root after generating the benchmark CSVs.
