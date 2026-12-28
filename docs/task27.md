# Task 27 · Production analysis workspace

Task 28 moved these tools to [Ask AI](https://trustworthy-retail.vercel.app/). See the [current workflow](task28.md). The following notes describe the original Task 27 release.

1. **Investigate** runs the fixed November 2026 vs October 2026 decline investigation. It selects the region with the largest monetary loss, checks store totals, and reads financial and category data concurrently. The chart views describe the same change. The data cannot establish operational causes.
2. **Compare regions** supports net revenue, gross sales and gross margin for the same months. Select an example or ask for the biggest monetary gains or declines and up to three stores in the first region. Zero changes are excluded from movement rankings. Ties use region name or store ID.
3. **Combine counts** covers up to four unfiltered table counts, customers with missing segments, and bounded sums or differences. Compare combined, parallel and sequential examples. A request for separate queries uses two workers unless it also requires ordering.
4. Check the interpreted plan and execution path. Report data downloads the current question, results and trace as JSON. Print / Save PDF prints the current results. South case study downloads the reviewed, fixed Task 26.3 report.

## Runtime

Next.js forwards only mode and question to POST /analysis on the existing Render API. GET /api/analysis is the fixed model-free investigation. Requests share the existing ten-per-minute host limit. One analysis runs per worker at a time with a 45-second budget. Busy requests can return 429. Allow the free service to wake up before retrying.

Built-in examples use local plans and live database reads. Custom synthetic questions go to Groq using the existing ROUTER_STRONG_MODEL and GROQ_API_KEY settings. No database results are sent to the planner. The planner can misunderstand phrasing. It cannot supply executable SQL. Fixed catalog queries pass through SQL validation and the existing read-only role. No public MCP endpoint or new database role is required.

MCP sessions use private in-memory streams in the API process. Blocking reads run in worker threads. Independent statements may see different database snapshots. The investigation checks both monthly totals before reporting. Local CLI tools remain usable.

This workspace returns execution metadata directly. It does not save analysis results in Ask AI history, Control Room or Langfuse. The existing Ask AI route keeps its original router, monitoring and fallback policy. No new paid plan or service is required.

## Maintenance

Use the existing Render build command uv sync --frozen --no-dev. MCP is now a runtime dependency. Vercel uses the web directory and its existing RETAIL_API_URL. Deploy the API first. To roll back, restore the previous frontend deployment before reverting the API changes. No migration is required.
