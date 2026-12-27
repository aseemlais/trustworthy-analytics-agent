# Task 25 • Adaptive MCP execution

From the extracted api directory with uv and Python 3.11, run the scripted checks against your synthetic snapshot.

    uv run --frozen --no-dev --extra mcp python task25.py

Use the Neon retail_reader URL privately. The script uses RETAIL_READER_DATABASE_URL when available. Expect 27 checks covering the 20 matched questions, three separate-query variants, three ordered variants and one single count. These exercise real SQL with fixed plans and use zero model calls.

For optional live planning, use the free Groq key at the hidden prompt or through GROQ_API_KEY. ROUTER_STRONG_MODEL defaults to openai/gpt-oss-120b.

    uv run --frozen --no-dev --extra mcp python task25.py --groq "Count stores and regions and subtract the second count from the first."
    uv run --frozen --no-dev --extra mcp python task25.py --groq "Count stores and regions using separate queries."
    uv run --frozen --no-dev --extra mcp python task25.py --groq "Count stores and regions sequentially."

Expected strategies are combined, dag and sequential. Check stores = 40 and regions = 4. The first question should also produce 36. Live plans may vary. The executor validates plans and count types but cannot prove the planner understood a question.

The client appends local execution metadata to task25.jsonl. Each execution records strategy, status and elapsed milliseconds. Successful runs include read count and peak overlapping client reads. Planning, setup and requests declined before execution are outside this trace. No SQL, credentials, questions or result rows are included. No telemetry upload.

The planner supports up to four distinct catalog counts and three additions or subtractions. The executor uses at most two MCP sessions, a 25-second execution budget and a 60-second overall CLI budget. Ordered execution follows plan order. English keyword matching can miss paraphrases. Separate queries may observe different snapshots. Arbitrary joins, conditional queries driven by returned values and cross-service planning remain outside this experiment. Public FastAPI behavior is unchanged.
