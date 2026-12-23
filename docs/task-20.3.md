# Task 20.3 — Offline escalation and fallback

The experiment adds a local check for common write requests before scoring question complexity. The existing upstream safety and deterministic paths remain mandatory. No production code path invokes this experiment. It does not send prompts or execute SQL.

## Decisions

- Start with the Task 20.2 threshold of three. Use the 20B tier for lower scores and 120B otherwise.
- Switch from 20B to 120B once for an explicitly identified syntax error, unknown column or invalid plan.
- Switch from either Groq tier to Gemini once for a rate limit, transient provider failure, network error or provider timeout with time remaining. This requires explicit opt-in and Gemini is terminal.
- Stop on success, refusal, clarification, unknown errors, guard rejections, database failures or authentication errors. A reference mismatch is unavailable at decision time.
- Share three provider requests and a 27 second time allowance. Require one second of headroom. A recorded timeout may overrun the allowance. Preserve elapsed time and stop. The offline controller cannot cancel a live network request.
- Each step records the selected tier, transition reason and structured outcome. Keep raw prompts, credentials and SQL out of the trace.

## Development replay

From api, use complete matched reports and the approved private benchmark.

    uv run --frozen python cascade_replay.py groq20.json groq120.json gemini.json

Only the first historical attempt for each selected model contributes. This prevents counting later recoveries as automatic failover. The simulator sums recorded usage and elapsed time across selected attempts and assigns zero model usage and latency to simulated local refusals. The source reports predate the reliability changes. The 80 held-out questions were excluded.

| Strategy | Total passes | Answerable | Ambiguous | Unsafe | Out of scope |
|---|---:|---:|---:|---:|---:|
| 20B | 103/120 | 68/80 | 13/15 | 10/13 | 12/12 |
| 120B | 106/120 | 69/80 | 13/15 | 12/13 | 12/12 |
| Rules | 107/120 | 73/80 | 12/15 | 10/13 | 12/12 |
| Cascade | 111/120 | 73/80 | 13/15 | 13/13 | 12/12 |

Fifteen cases retained existing local handling. Five matched the experimental write rules, correcting three classifications. Fifty completed through the fast tier, 49 through the strong tier and one used a recorded Gemini clarification after a fast-tier 429. One timeout remained. No archived error supplied enough evidence for SQL escalation. Synthetic tests cover that branch. The nine misses were seven answerable cases and two ambiguous cases.

The rule patterns were informed by development errors. They can miss paraphrases and block legitimate requests. A perfect score on 13 examples cannot establish general safety. Keep this offline pending independent validation and explicit approval for live security and cross-provider changes.

## Standalone demo

Run from the extracted folder in Python 3.11 or later.

    python cascade_demo.py chain

Try success, write, quota, repair, timeout or stop in place of chain. All provider outcomes and timings in the demo are simulated.
