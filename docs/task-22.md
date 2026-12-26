# Task 22 — Live router

Open Ask AI, submit a retail question and expand **Why this route?**. Open **Router** in the same tab to inspect the last 20 requests. The tab stores timestamps and route metadata only. Timing covers each agent attempt including database time. The footer reports the final model and total recorded tokens. Langfuse receives additional tier, elapsed time and token metadata.

Built-in metrics and local checks run without provider calls. The rules select the fast tier below three points and strong otherwise. Fast can escalate once for invalid plans, syntax errors, unknown columns and detected semantic mismatches. A guard rejection or database outage cannot trigger provider fallback. Each tier makes at most one planning call. The shared 27-second budget limits further attempts and discards late model results. Network timeouts are per operation.

On Render set ROUTER_FAST_MODEL and ROUTER_STRONG_MODEL alongside GROQ_API_KEY. Keep GROQ_MODEL for rollback. Set ROUTER_FALLBACK_MODEL and GEMINI_API_KEY to enable optional Gemini on Groq 429, 408, network errors, timeouts and 5xx. The fallback receives the question and planning instructions including schema and definitions. It receives no result rows or previous generated SQL. Use a free project and keep credentials server-side.

To disable fallback remove its model setting and redeploy. To restore the original single-model path remove both router tier settings and redeploy. No database migrations are needed.
