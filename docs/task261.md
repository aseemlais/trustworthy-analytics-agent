# Task 26.1 • Natural-language regional analysis

Task 26 passed six owner-run Neon checks. The November net revenue leader was West and its highest-revenue store was 31. The next experiment separates amount rankings from rankings by change.

## Local checks

Extract the package, open api in Git Bash and use Python 3.11 with uv.

    uv run --frozen --no-dev --extra mcp python task261.py
    uv run --frozen --no-dev --extra mcp python task261.py --groq

The first command checks four fixed plans on the synthetic Neon snapshot. The second asks Groq to plan those four questions with eight seconds between requests. It checks each plan before running SQL and matches every returned group, amount and ranking to the fixtures. Both runs should report four passing checks. The second run is a live experiment and may fail. Keep the terminal summary and individual plan lines. Do not share keys or URLs.

The CLI uses RETAIL_READER_DATABASE_URL and, in live mode, GROQ_API_KEY when available. Otherwise it prompts privately. ROUTER_STRONG_MODEL defaults to openai/gpt-oss-120b. Send only synthetic questions. Groq receives the question and action instructions. Database values, reference answers and SQL remain local to the client and database.

## Explore one question

    uv run --frozen --no-dev --extra mcp python task261.py --groq "Which region had the largest sales decline and which three stores contributed most to that decline?"

Compare November 2026 against October 2026. Those periods also apply when omitted. Sales means net revenue. Gross sales and gross margin are available. Highest amount sorts November totals. Decline and increase use signed monetary differences, exclude flat or opposite movements and return all qualifying regions in rank order. Region name and store ID break ties. Up to three stores follow the same ranking inside the first region. Store totals reconcile before filtering. Opposite movements can offset declines, so individual losses can exceed the regional net decline. The figures describe changes and cannot prove causation.

The model selects a metric, ranking and store count. It cannot supply SQL. Guarded MCP reads use the existing templates. The client skips a second read when no region qualifies. Live custom questions have no reference answer. Check the displayed plan because valid plans can misinterpret intent. Other periods, custom filters, percentages, follow-up conversation and causal explanations are outside scope. The public app and official evaluation remain unchanged.

From the source repository, verify the fixtures against the generated CSVs with python -c "from data.task26_reference import verify_planner_cases; verify_planner_cases()".
