# Task 20.4B — Private semantic validation

Use free-tier accounts only. The runner does not check billing. Keep this archive private. It contains 120 approved development questions and reference SQL. The 80 held-out cases are excluded.

## Git Bash on Windows

Extract into Downloads/Task20.4B, then run these commands.

    cd ~/Downloads/Task20.4B/api
    unset SSL_CERT_FILE SSL_CERT_DIR VIRTUAL_ENV
    uv run --frozen python live_router.py --check
    uv run --frozen python live_router.py --limit 5

Check the selected models before starting. The defaults are Groq GPT-OSS 20B, Groq GPT-OSS 120B and Gemini 3.1 Flash Lite. At the hidden prompts enter the current Neon retail_reader URL, Groq key and Gemini key. Rotate any previously exposed credentials first and update dependent services. Never send credentials through chat.

The first five cases exercise routing, classification and local handling. A first uninterrupted pilot should leave 115 cases. A scored miss is a valid observation. If credentials and the reader work, continue in the same folder.

    uv run --frozen python live_router.py

Use the same command after any pause. The --limit option counts additional attempts. Run only one copy. A 429 pauses the batch even if Gemini recovered the case. Respect the printed minimum wait and check quotas if it recurs. For 401 or 403 verify credentials and access. For 404 verify the model. For 402 stop and check free access. An unavailable case stays pending. A timeout or scored miss stays recorded. Keep the checkpoint in place. Check progress without credentials using --check.

Share only task204b-report.json. It contains aggregate summaries and per-case status, route, timing, HTTP codes and token counts. The first field includes the earliest attempt for each tried case. The summary field covers completed cases. Interruptions are preserved separately. No raw prompts, credentials, SQL, answers or rows are exported.

## Interpretation

The runner sends synthetic question and schema context to the selected provider. It uses the guarded read-only agent and compares results locally. An explicit syntax or column error, invalid plan or semantic mismatch on 20B permits one new plan from 120B. A transient Groq error may switch to Gemini. Refusals, guard rejections, ordinary wrong answers and database failures do not trigger a provider switch. No retry is triggered by the reference score.

At most three model requests share a 27-second planning budget. Groq uses at most 12 seconds per HTTP timeout phase to leave room for fallback. Network and database work can overrun the deadline. The runner spaces provider-using cases by ten seconds. Latency covers the agent path, excluding reference execution and pacing. The runner records each transition without manufacturing failures. Unused paths remain unverified live.

The local rehearsal used simulated providers and a temporary PostgreSQL database. Only the completed live report can establish development performance. Historical offline estimates are not directly comparable to a fresh run. Production routing remains unchanged.

## Offline verification

The development-only audit takes two private JSON files. Run from api with a synthetic reader configured and the approved benchmark available.

    uv run --frozen python audit_semantics.py DIAGNOSTICS.json PASSING_SQL.json

The first input contains a results map of diagnostic records with id, tier and sql. The second maps model names to development IDs and SQL. The script bypasses local shortcuts and supplies saved SQL instead of calling providers. It scores the original guarded SQL and the routed single attempt on the same database.

The diagnostic set contained 22 plans for 11 development questions. Eight already matched. One additional result matched after case normalization. The checks withheld eight results for scalar shape (2), missing promotion IDs (2), returned measure (2), a percentage outside the valid range (1) and equality on nullable group keys (1). Five plans remained blocked by the SQL guard. All 170 previously matching historical plans still matched. These are selected samples with repeated questions. Withheld results count as failures unless a subsequent plan succeeds.

These checks use wording, output labels, SQL structure and values. They can miss errors or reject valid results. The new guidance on dates, line counts, grouping and derived measures needs a fresh live run. Compare against the previous 109/120 development result, including latency and provider calls. The held-out set and public agent remain unchanged.
