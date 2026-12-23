# Task 19.3A — SQL reliability

The agent now guards direct count denominators with NULLIF. A zero count gives
an undefined ratio. A simple sum of returned quantity times item price over
a left join now counts missing returns as zero. The SQL guard checks model
input before repair and checks rewritten SQL again before read-only execution.

For explicit, ordered, non-overlapping date windows the local route supports
net revenue, gross sales, gross margin, units kept after returns and returned
value at paid prices. It aggregates returns by item before joining, uses
completed orders and sale dates, omits groups outside both ranges and keeps
an absent period NULL. Unsupported wording falls back to the planner.

Try “Compare net revenue by region for 2026-01-01 to before 2026-04-01 vs
2026-07-01 to before 2026-10-01”. Each upper bound is exclusive.

## Evidence and limitations

The private development replay compares saved plans with revised execution
on the original synthetic data and six variations. It tests the local route
and arithmetic changes without new inference. Prompt changes require separate
live evaluation. No reference answers or historical results were edited.
A remaining review point is whether groups without transactions should
appear. Avoid blanket changes to joins or NULL handling.

On Linux with PostgreSQL tools on PATH and the approved private benchmark
installed, run from api with a private development SQL export outside Git.

    PYTHONPATH=.. uv run --frozen python robustness.py /tmp/replay.json --candidates /path/to/task193-dev.json --replay-model openai/gpt-oss-120b

The saved column holds original outcomes. The manual column holds revised
outcomes. Keep inputs and reports private. Batch evaluation now uses version
2 checkpoints and comparison-v2.csv. Use the original runner for old runs.
