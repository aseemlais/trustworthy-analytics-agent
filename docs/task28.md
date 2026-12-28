# Task 28 · Unified Ask AI

[Open Ask AI](https://trustworthy-retail.vercel.app/) · [Source](https://github.com/aseemlais/trustworthy-analytics-agent)

Users ask one question in plain English. Ask AI selects the workflow. The old Analysis page redirects home. Reports offer a JSON download, print or PDF export, and an expandable execution plan with the SQL used.

## Interview explanation

“I separated three decisions. FastAPI first determines what the user wants. If we need a model, a rule-based router selects the fast or strong model based on complexity. The executor then chooses how to read the data safely. For example, it can combine counts in one SQL query, run independent reads in parallel, or wait for a regional ranking before looking up its stores. The application checks the figures before displaying them.”

## Demo questions

| Ask AI | What happens |
| --- | --- |
| How many stores are there? | A fixed read returns 40 stores. |
| Show me a business performance overview for November 2026 | One query returns net revenue, gross sales, average order value, gross margin and completed orders. |
| How many customers, orders and products do we have? | One combined query returns 8,000 customers, 50,000 orders and 300 products. |
| Which region led in net revenue and what was its top store? | Rank regions and then look up stores in West. Store 31 led there. |
| Where did sales fall most, and what changed? | Identify South, check stores and categories and reconcile the ₹3,482,478.10 decline. |
| Investigate why sales fell in North | Use North’s figures and show a decline of ₹102,679.60. |
| Why did sales decline in West? | Stop after the first read. Revenue actually increased by ₹535,094.10. |
| Explain the sales decline in March | Clarify the supported comparison period. |

## How it works

1. Next.js sends the question to FastAPI through the existing Ask AI proxy. The API enforces rate limits and browser-private run access.
2. The intent gate checks for unsafe inputs and recognizes supported investigation, regional comparison and count requests. Ordinary questions continue through the existing text-to-SQL flow. Definitions and supported templates can work without a model.
3. Custom analytical plans use Groq and the existing complexity rules. The fast tier uses GPT-OSS-20B and the strong tier uses GPT-OSS-120B when configured that way. The ordinary SQL flow retains its bounded retries and optional Gemini fallback. The specialized planner has no Gemini fallback.
4. Private MCP tools validate read-only SQL and query PostgreSQL. Independent counts normally share one query. Explicit separate reads can run two at a time. Ordered requests run sequentially. No public MCP server is required.
5. A decline investigation ranks regions, reads stores for the selected region, then checks store financials and product categories in parallel. Both breakdowns must match the regional totals for each month. The report separates the change in order volume from the change in average order value. Adding the category and store breakdowns together would double count the decline.
6. Ask AI displays the report. Control Room records the private run when storage is available. Langfuse receives operational metadata only. The detailed report is excluded from persistent diagnostics.

## Limits and future work

Sales means net revenue after returns. The regional workflow compares November with October 2026 and supports net revenue, gross sales and gross margin. It can show up to three stores from the first ranked region. Investigation focuses on regional net revenue declines. Without a named region it selects the largest decline. Up to four full-dataset counts fit one count plan. The free API allows one specialized analysis at a time per worker.

The rules can miss unusual phrasing. Unsupported investigations need clarification. The numbers show where a change occurred and how it breaks down. Confirming operational causes such as closures requires evidence beyond these tables. Future work could add flexible periods and other metrics with reconciliation tests for each.

## Verification

378 Python tests passed locally, including the PostgreSQL integration test. Ruff checks, web lint, TypeScript and the Next.js production build passed. Eight browser queries exercised the local production build against a temporary PostgreSQL database with the seeded synthetic data, across desktop and mobile widths. These checks used built-in plans and required no live model quota. They do not measure general model accuracy.
