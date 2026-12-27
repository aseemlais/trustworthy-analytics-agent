# Task 24B — Parallel planning pilot

This local pilot tests dependency-aware execution of retail counts. It leaves the website and the sequential client unchanged. The optional planner uses Groq JSON actions. Only the synthetic question and a fixed count vocabulary go to the planner. The model returns a plan before any database work. It never receives the results.

## Windows setup

Extract into Downloads/Task 24B. In Git Bash run

```bash
cd "$HOME/Downloads/Task 24B/api"
export UV_LINK_MODE=copy
uv run --frozen --no-dev --extra mcp python task24b.py
```

Use the hidden reader prompt. This runs five scripted plans without provider calls. Then try one live plan.

```bash
uv run --frozen --no-dev --extra mcp python task24b.py --groq "First execute a separate SQL query to count stores. Then execute a second independent SQL query to count regions. Do not combine these queries. Use the difference tool to subtract the second result from the first."
```

Use the free Groq key at the hidden prompt. Existing RETAIL_READER_DATABASE_URL and GROQ_API_KEY values skip those prompts. ROUTER_STRONG_MODEL defaults to openai/gpt-oss-120b. Never paste credentials into chat. Only ask synthetic questions.

Look for two reads, 40 stores, 4 regions and a subtraction yielding 36. Compare planning calls and reported tokens with the earlier six-turn 7,423-token observation. The pilot uses a narrower vocabulary, so a difference cannot be attributed to concurrency alone. If the planner declines, inspect the question. HTTP 429 means wait for quota recovery.

## Execution contract

A plan names one to four unique table counts or missing_segment (customers with NULL segment) and up to three local additions or subtractions. Example:

```json
{"reads":["stores","regions"],"calculations":[{"id":"gap","op":"subtract","left":"stores","right":"regions"}]}
```

The client checks references, uniqueness, cycles and depth before execution. A malformed plan structure gets one correction opportunity. Each read uses locally compiled SQL, the shared SQL guard, MCP validation and a separately guarded read-only execution. Two local stdio sessions allow two independent branches. Dependent arithmetic waits for both operands. Failure cancels sibling tasks and withholds the combined answer. Already issued reads may finish. Limits are depth four, two planning calls, five seconds per SQL statement and a 60-second overall cancellation budget.

This design assumes a static dataset. Separate connections do not guarantee a shared snapshot. A valid plan can still misunderstand a question. Inspect the selected counts and operand order. Arbitrary joins, monetary metrics and custom filters remain outside this pilot.

## Isolated PostgreSQL run

| Scripted check | Result | Reads | Execution ms |
|---|---|---:|---:|
| Stores minus regions | 36 | 2 | 182.6 |
| Customers with a segment | 7,600 | 2 | 100.8 |
| Orders and products | 50,000 and 300 | 2 | 113.5 |
| Three counts added | 74 | 3 | 138.0 |
| Difference of two sums | 286 | 4 | 159.2 |

The final two cases exercise arithmetic dependencies only. All five passed with zero model calls. Each reached two in-flight branches including validation time. Total elapsed time including starting and closing both sessions was 4,887.7 ms. These single observations do not measure simultaneous PostgreSQL execution, production latency or model accuracy.
