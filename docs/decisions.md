# Week 1 · Repository setup

| Decision | Reason | Alternative considered |
| --- | --- | --- |
| uv with a lockfile | Reproduce the Python environment in CI and development | Manually pinned pip requirements |
| Ruff for lint and formatting | Keep both checks in one configuration | Flake8 and Black |
| npm with a lockfile | Ships with Node.js and supports clean installs | pnpm |
| Next.js App Router | Shared layouts and generated route types | Pages Router |
| Independent API and web jobs | Surface failures in either component even if the other fails | One sequential job |
| Native development tools | The skeleton needs no supporting services | Docker Compose |
| Process-only health check | Verify that the API can serve requests without credentials | Database readiness probe |

## Task 2

- Use embedded DuckDB for local schema checks and reporting. SQLite numeric affinity can convert fractional prices to binary floats. DuckDB preserves fixed-point columns without a server.
- Allocate the fixed order total with cumulative integer weights. Independent random draws could obscure the two-store decline. Randomize dates, baskets and customers within the allocation.
- Use integer-rupee list prices and percentage discounts so the paid price fits two decimal places without intermediate rounding.

## Task 3

- Replace whole-rupee pricing with 20-paise increments. Unlike arbitrary paise endings, these keep every five-point discount and cost percentage exact at two decimals.
- Weight each store by open days and vary festive demand by store and month instead of doubling every store's volume. Restrict pending status to the final week to model outstanding orders at the cutoff.
- Randomly partition the fixed item total instead of repeating four basket sizes. Split some multi-unit refunds across dates to exercise return aggregation without changing the quantity limit.

## Task 4

- Generate seed 42 in a temporary directory to avoid stale local CSVs. Use transactional PostgreSQL COPY and reject nonempty targets instead of replacing data.
- Grant SELECT explicitly on the eight retail tables. A schema-wide grant could expose future application tables. Keep logging permissions separate.
- Test a fresh reader login and require PostgreSQL error 42501 on a zero-row UPDATE. A connection failure or a read-only transaction would not prove table permissions.

## Week 1, Task 5 — SQL guard

- Use SQLGlot's PostgreSQL parser and an allowlist of syntax, tables and columns. Keyword matching can misread quoted text and miss operations inside nested queries. Resolve aliases and expand stars before executing only the regenerated SQL. A schema test flags drift so new columns require review.
- Use `app.sql_guard.execute_sql` for model queries. It requires `RETAIL_READER_DATABASE_URL` for a direct `retail_reader` connection. The API can still start without a database. Reject an owner connection because its privileges exceed the analytics role's grants.
- Apply a five-second PostgreSQL statement timeout inside a read-only transaction. A client deadline alone can leave a query running on the server. Cap the outer result at 500 rows and preserve smaller limits. Aggregations can still scan many rows, which is why the timeout matters.

## Week 1, Task 6 — Basic retail agent

- Use fixed SQL expressions for a narrow grammar of common metrics and one configured Groq model for other questions. This keeps the most common calculations reproducible and saves free-tier calls. A phrase with extra filters must go through the model so the templates cannot silently discard filters.
- Render answers directly from returned cells. A second model call to write the answer could introduce unsupported numbers. This approach checks the origin of displayed values but cannot establish that generated SQL answers the intended question.
- Keep the last 50 responses, plan cache and per-client request counters in process for this single-worker prototype. This avoids using the reader for writes. Durable cross-worker logging requires a separate application writer and schema.

## Week 1, Task 7 — Evaluation

- Call the same agent as /ask in process so the public request limit does not distort scores. Measure agent latency separately from reference execution and pacing.
- Match rows one to one by value. Sorting and rounding independently can mispair duplicates or values near the tolerance boundary.
- Keep the rules-only comparison separate from live reports. Count unavailable runs as misses and surface them separately so missing coverage stays visible.

## Task 8

- Route questions through a Next.js server endpoint. Browser clients use a same-origin URL and only the API needs database and model credentials. This avoids configuring cross-origin access. The API can see a shared proxy address, so visitors can share its rate limit.
- Show an explicitly labeled, reproducible example on first load. When the API URL is unset only four exact examples are available. When configured, every submission calls the API and errors stay visible.
- Keep history and bookmarks in page memory to avoid retaining questions across sessions on shared devices.

## Reader diagnostics

Render runs a read-only sales-by-region check at startup. The process health endpoint remains independent of database availability. Log only the row count or an error category because raw database exceptions can contain credentials. Allow 15 seconds for a sleeping database to connect while keeping the five-second SQL timeout.

## Task 9 — Private diagnostics

- Store run metadata and ordered steps in a single transaction. Keep rows and answers transient to limit exposure. A writer outage leaves the answer available and sets X-Run-Storage to memory.
- Use a separate app_writer login with column-level inserts and two fixed SQL functions. Grant no table reads to the writer. A random HttpOnly browser cookie binds lookup to the originating browser because the demo has no accounts. The owner inspects diagnostics in Neon.
- Expire runs on startup and writes, cascading to steps and reviews. This avoids a paid scheduler. A sleeping service may physically retain expired records until it wakes. Summary lookup always applies the age limit.
- Agent timings exclude storage and HTTP overhead for comparability with evaluation. Offline evaluation stays outside public request logging.

- Apply the writer timeout inside its transaction for compatibility with hosted proxies. Startup reports only allowlisted failure categories or SQLSTATE, never the connection error text.

## Task 10 — Metadata-only Langfuse traces

- Reuse the agent's existing timing events and send an explicit OTLP protobuf message to the configured Langfuse Cloud origin. Automatic instrumentation risks collecting request content and adds memory overhead on Render Free.
- Derive the trace ID from the existing run UUID to correlate incidents without exporting visitor identifiers. Send one batch after each response. Prefer dropping a trace on failure over blocking the answer or repeatedly spending the free quota.
- Confirm delivery with a fixed read-only synthetic startup trace. Read back only that trace and check its stages. A successful HTTP upload alone cannot establish that the trace was indexed.

- A startup check now names malformed Langfuse settings without printing their values. Normalize pasted assignments, quotes and project links, then use only the two approved HTTPS origins to prevent credentials reaching arbitrary URLs.

- Accept both binary and JSON acknowledgements for OTLP uploads. Check the synthetic trace by ID even if the success response has an unfamiliar format. Only a matching trace with all required observations confirms delivery. Log the failure stage and exception class without provider text.

- Use Langfuse v2 observations filtered by traceId for readback. The former trace endpoint returned HTTP 410. Fetch only core and basic fields and verify that all four stage names belong to the probe.

## Task 11 — Control Room

- Scope every query to the digest of the existing HttpOnly browser cookie. A public cross-browser dashboard would expose private questions. The API derives the digest server-side and the database function uses a fixed search path. The writer still has no direct table reads.
- Use one bounded Neon read for the latest 100 runs within 30 days and their ordered steps. A composite index supports the lookup. Compute filters and metrics over that same snapshot so the visible counts and timeline agree. Avoid querying Langfuse during page loads because indexing can lag and API keys must stay server-side.
- Use the approved success definition of ok responses divided by all filtered runs. Show unavailable, error and timeout as failures. Correct refusal and clarification outcomes remain distinct. Accuracy requires the evaluation dataset.

## Task 12 — Reliability and guardrails

- Share three provider calls across SQL planning, repairs and retries. Independent retry loops previously allowed nine calls. Use a monotonic 27-second scheduling budget to leave time for the reader, diagnostics and the web proxy.
- Respect numeric and HTTP-date Retry-After hints. Stop when the wait is over eight seconds or leaves too little budget. Use exponential backoff with jitter for short transient failures. Keep authentication and malformed responses out of the retry loop.
- Normalize Unicode for local safety checks. Keep the separate SQL parser and restricted reader because text filters cannot guarantee safe execution. Limit tree complexity and require a physical retail reference for agent plans. Reject cross joins and joins without a column condition or USING.

## Store count and cold starts

- Check the API health endpoint on submission before sending a question. Retry only readiness for up to about 90 seconds. The question then has its own response window. Replaying a timed-out POST could duplicate model charges or run records.
- Count stores with a guarded read-only aggregate for exact unfiltered wording. Keep qualified questions on the model path. The result comes from the current database and does not require Groq. Use a qualified question for provider failure tests.

## Task 13 — Evaluations

- Publish a field-limited snapshot from the existing evaluator. A live dashboard request never calls the model or exposes reference SQL. Keep imports in browser memory for private comparisons without new infrastructure.
- Align unique case IDs, types and splits before computing changes. Separate Task 7 first attempts from the two retries. Combining them would hide availability failures and mix latency and token denominators.
- Count all selected cases in accuracy. Exclude unavailable and timeout from conditional correctness. A missing response counts against availability. Rules-only misses can represent unsupported questions. Keep these scores separate from Control Room delivery statistics.

## Task 14.1 — Reference review

- Use separate private development and test files with public SHA-256 digests. Embedding the cases in the deployed bundle would reveal held-out material. The digest identifies the exact pack and cannot authenticate the reviewer.
- Keep notes in tab memory with explicit export and restore. Automatic browser storage could expose comments on a shared device. A server inbox would require additional access controls.
- Retain the verified Neon references and flag regenerated local differences. Silently substituting local values would change the baseline before the owner reviews it.

## Task 14.2 — Benchmark approval

- Record owner decisions on the official question records. Keep original run reports intact because rewriting them would blur the distinction between review time and evaluation time.
- Preserve the original version 1 review packs and digests so prior exports can still be restored. Their embedded verification flag describes the blank worksheet at generation time. The official flag lives in evals/questions.jsonl.
- Keep q020 and q021 as out-of-scope checks after explicit owner confirmation. Changing them to answerable would reward unsupported claims.

## Task 15 — Dataset versions

- Pin benchmark generation to the algorithm whose eight table fingerprints match Neon. Preserve the newer generator for the notebook because reverting it would invalidate exploratory results. Keep the two CSV destinations separate.
- Verify ordered table contents and replay approved SQL in disposable PostgreSQL. Row counts alone missed drift. Gather planner statistics immediately after bulk loading to avoid increasing the existing query timeout.

## Task 16 — Private benchmark expansion

- Stage new cases outside the approved evaluator until owner decisions arrive. The repository is public, so only expansion file digests, validation code and synthetic test fixtures are published. Store the private source separately for reproducibility.
- Keep baseline and expansion exports distinct by digest and filename. A split name alone cannot distinguish two development packs.
- Rebuild the review files from a disposable verified reader. Sort unordered results before serialization to avoid changes from PostgreSQL row order while retaining duplicates and meaningful ranking order.

## Tasks 17 and 18 — Approved private edition

- Record the owner's explicit approval once. Browser exports are optional copies of that decision. Keep the 200-case file private with its digest in the evaluator to protect held-out questions and reject accidental edits.
- Select the new edition explicitly and use separate output filenames. Preserve the historical 40-case results and distinguish the offline rule check from live model performance.

## Task 18 recovery

- Preserve first attempts and store retries separately. Skip completed cases even when they failed scoring. Replaying all failed questions would bias the score.
- Use bounded batches and stop on unresolved service failures. A fixed delay alone cannot prevent daily quota exhaustion. Bind the checkpoint to the source report and replace it atomically after each case.

## Task 18 — Reporting completed recovery

- Show the first available result for each case alongside a separate first-attempt view. Include errors as misses. Repeating incorrect answers until correct would bias evaluation.
- Preserve the 40-case historical reports. The public expansion snapshot contains selected outcome metadata only. Do not infer specific SQL mistakes from a mismatch status.

## Task 18.5 — Private diagnostic replay

- Require the frozen development selection digest and opt in through the local runner. Keep the HTTP path and historical reports on the existing policy. A full retry would mix diagnosis with benchmark scoring.
- Use fixed feedback for guard rejections and PostgreSQL error codes. Raw exception messages can contain sensitive data. Capture diagnostic rows locally for synthetic cases only, outside application storage and tracing.
- Clarify geography and ranking criteria before SQL generation and classify schema changes locally. Check these targeted fixes separately from fresh generalization tests.

## Private replay checks after Task 18.5

A row match on one snapshot can hide incorrect arithmetic. A disposable PostgreSQL
fixture demonstrates that subtracting a missing return sum can erase a sale.
The private replay now requests a bounded repair for direct subtraction of a
nullable return sum after a left join. Repeated bad SQL stops before execution.
A targeted hint preserves the normal SQL guard and avoids silently rewriting
a model query. The guide also distinguishes missing periods from sales without
returns and scopes groups to qualifying dates. Broader interpretations of missing
groups depend on the question. Keep the approved scorer and public behavior
unchanged. Treat alternate-data checks as diagnostics and keep examples private.

## Task 18.7 • Development robustness

Replay saved SQL on isolated PostgreSQL fixtures instead of spending model quota
on repeated generation. This separates data sensitivity from model variability.
The suite selects approved answerable development cases, uses the normal reader
guard and scorer, and separates reference errors from candidate failures.
A reference that executes may still have incorrect semantics. Keep local SQL,
previous model attempts and human edits separate. A display check compares
rendered summaries and chart fields with returned cells, independent of score.

From api on Linux with PostgreSQL binaries on PATH and the private approved
benchmark in evals, run

```sh
PYTHONPATH=.. uv run --frozen python robustness.py /tmp/diagnostic.json
```

An optional `--candidates /private/path.json` accepts a JSON object with
`saved` and/or `manual` maps from development IDs to SQL strings. Keep both files
outside source control. The script generates a new socket-only local cluster.
The empty scenario has dimensions and no transactions. Other scenarios cover
missing returns, repeated lines and split refunds, date boundaries, ties, and a
fully returned sale alongside excluded statuses. These checks never replace
the frozen live benchmark.

## Task 18.7 • Owner-approved reference revision

Two development percentages now use NULLIF on the denominator. An empty
population gives NULL because the percentage is undefined. A nonempty population
with no matching events still gives zero. The private file digest in evaluate.py
pins this revision. Only the two SQL fields changed. Keep historical Task 18
results paired with the original edition and its original runner. Start new
runs with the updated file and runner together to avoid mixing checkpoints.
The scorer, held-out examples and production behavior remain unchanged.

## Task 18.8 • Local provider pilot

The owner approved NVIDIA trial and Gemini free-tier exploration. Use fixed
provider endpoints and a hidden prompt per provider. Discover Gemini Flash Lite
IDs at runtime because availability depends on the project. The operator checks
free-tier eligibility before invoking a model. Keep this path outside the HTTP
app. Use one attempt per case, with six seconds between responses and subsequent
calls. A checkpoint permits a manual resume after provider interruptions.
No SQL repairs or local routes are used so model format failures stay visible.
Compare answerable rows through the existing read-only guard and scorer. Only
check classification for the other cases. Store status, timing, numeric usage
and selected quota headers. Discard model output, reasoning and database rows.
Five calls cannot establish sustained throughput, daily quota or benchmark
accuracy. The full benchmark remains separate.

## Task 18.8 • NVIDIA 404 diagnostic

A 404 on the first chat request left every case pending. Check the authenticated
catalog separately before trying a minimal chat without optional thinking
parameters. A listing alone does not guarantee inference access. If catalog
discovery itself returns 404 or 405, probe chat separately. Never substitute
another model or save raw response bodies. This diagnostic needs no database.

## Task 19.1 • Explicit evaluation provider

Pass a validated provider and model into the local agent. Keep the public
endpoint and historical runner on their existing Groq path. A single comparison
case must never switch providers or reuse a cached plan because either would
confound latency and attribution. All selected providers use the private replay
policy, the same prompt, a 4096-token generation cap and the existing read-only
guard. Provider-specific JSON and reasoning options reflect their APIs.

Use the same 27-second planning budget for each provider. Slow replies are
recorded and rejected before execution even if a provider eventually succeeds.
Network retries and SQL repairs share three attempts. Return quota errors to the
caller immediately so a future batch runner can apply its own cooldown. Keep
numeric request metadata separate from private SQL and raw reasoning.

## Task 19.2 • Matched batch evaluation

Use one directory per benchmark digest, provider, model and reasoning option.
Store one atomic checkpoint after every scored agent invocation. Keep the
original and later outcomes together so a recovery cannot erase an outage.
Retry only interrupted cases, never valid mismatches or model format errors.
Pause on quota, access and reader interruptions. Retry the blocked case before
new cases on restart. Bound ordinary transient recovery to one additional pass.
Charge spacing for each provider call outside measured agent latency.

Save only development SQL candidates in the private checkpoint and replay file.
Keep report exports free of prompts, SQL, rows and credentials. Use separate
first and latest views of the existing score. Require identical case membership
and recomputed totals before comparing complete reports. Exclude partial runs
rather than ranking models on different subsets. No automatic provider fallback.

## Task 19.3A — SQL reliability

Use an explicit local grammar for two bounded sale periods. Filter the union
before grouping to prevent activity in the gap from creating extra groups.
Keep missing periods NULL and missing returns on retained lines at zero.
Constrain automatic arithmetic changes to count divisors and simple direct
returned-value totals. Validate both the original and changed query. Avoid
general outer-join rewrites because some requests require inactive groups.
Keep generated prompts separate from replay evidence. Start a new batch
version so existing checkpoints cannot blend different agent policies.

## Task 19.4 — Separate live and replay evidence

Publish aggregate slices from the matched version 1 reports. Keep version 2
as the default for new batches. Offline replay includes local replacements
and selected prior passes, so it has a separate view. Preserve the historical
report browser and local imports without shipping new per-case records.

## Task 20.1 — Shared question features

Use a dependency-free, versioned representation with named fields for rules and
a fixed numeric order for training. Infer table relationships from the schema
because SQL is unavailable at routing time. Keep private development IDs separate
from predictors. Defer model choice, thresholds and embeddings until the rule
baseline can be evaluated. Leave the existing request path untouched.

## Task 20.2 — Offline routing baseline

Use a question-feature protocol and return weighted contributions so the
selection can be inspected without logging prompts. A threshold of three
routes an explicit period comparison or window cue to the strong model.
Compare fixed choices on paired development runs before live integration.
Keep the policy offline because the small aggregate gain hides weaker unsafe
and ambiguous classification. No new security rules or scoring changes.

## Task 20.3 — Bounded offline cascade

Use first recorded development attempts and runtime failure reasons to prevent
hindsight routing. Treat untyped errors as terminal because a guard rejection
must never be retried through a different model. Share the request and time
allowances across transitions. Keep experimental write detection and Gemini
failover isolated from production until independently validated.

## Task 20.4 — Private live evaluation

Give each routed tier a single planning attempt so nested retries cannot
exhaust the shared budget. Keep conventional agent calls unchanged. Preserve
first attempts and interruptions alongside completed outcomes. Use a pinned
development-only export to avoid exposing held-out cases in the runner.

## Task 20.4B — Semantic checks in the private cascade

A query can be safe and still answer a different question. Only the private routed runner gets the additional guidance and checks. Normalize case for known single-table category equality predicates after the guard and validate again. Withhold suspect rows before summarization. A fast-tier semantic mismatch can use the existing strong attempt, within the original budget. Guard rejection remains terminal. Gemini still handles transient provider failures only.

We rejected automatic changes to joins, grouping or denominators because the correct business intent can be ambiguous. Neither reference results nor benchmark IDs enter the runtime decision. Version 2 has a separate checkpoint to avoid mixing policies. Offline SQL replay isolates the checks from provider variability. It cannot establish fresh model accuracy or reliability on unseen prompts.

## Task 21.1 — Use paired historical outcomes for exploratory training

Use the first matched Groq development attempts and the later router's local eligibility. Single-route reports lack the other model's outcome and targeted failure replays bias the sample. Preserve four outcomes, prefer the smaller model on successful ties and abstain from assigning a binary target when neither succeeds. Group identical feature vectors for validation. Require separate matched evaluation before promoting any learned router because the historical prompting and repair policies differ.

## Task 21.2 — Isolate imbalance experiments and validation topics

Use a script with isolated dependencies to avoid increasing API deployment size. Compare grouped development folds with a topic holdout because five of nine positive labels share a topic. Keep validation at natural prevalence. Reject ordinary SMOTE as the default because it interpolates binary flags. Keep the existing selector pending evidence on broader paired data.

## Task 21.2A — Version time-related features separately

The development pack already has six full-date comparisons, all local. Broadening full dates to include years would hide this selection effect. Preserve the original router and use a separate candidate with calendar periods, elapsed-time cues, return-date basis and time breakdowns. Reuse existing validation folds to isolate the changes. Historical pass counts stayed flat, so defer adoption until broader paired evidence is available.

## Task 21.2B — Collect independent paired observations on private generated training cases

Use an isolated, digest-checked synthetic training pack. The owner waived independent pandas verification and manual review for this expansion. Keep human verification false. Validate each reference through the existing reader and guard and screen normalized question overlap. These checks cannot prove semantic correctness. Exclude deterministic paths before spending quota. Alternate independent model attempts instead of selectively replaying only failures, which would bias labels. Preserve interruptions separately and retain template families for grouped validation. No benchmark, deployment, security or scoring changes.

## Private paired evaluation — unsupported PostgreSQL feature

A valid model plan rejected with PostgreSQL 0A000 on generated SQL was being retried as an outage. Treat this as a terminal query error for routed model attempts only. Keep reference, connection and quota failures separate. Older checkpoints lack the database code. Require explicit confirmation of the last diagnosed ID and tier, preserve the interruption history and back up the original file before copying the failed observation into results. Count that observation once and keep the affected pair excluded from clean labels. Do not infer the cause from HTTP 200 alone.

## Task 21.3 — Offline supervised routing

Keep the runtime unchanged. Compare first choices on identical uninterrupted pairs with grouped validation because related templates and duplicate feature vectors could otherwise inflate estimates. Train only where a tier passed, preferring fast on ties. Score both-fail cases too. Use SMOTENC for mixed flags and counts inside training folds. Keep research dependencies separate from the deployed API.

## Task 21.4 — Threshold selection

Freeze the balanced logistic model using only grouped training predictions. Maximize existing paired passes, then minimize strong selections, then prefer fewer features. Report both initial and latest stored attempts so provider interruptions remain visible. Retain rules because the learned candidate did not improve overall latest replay accuracy and used more tokens. Avoid further optimization against this benchmark.

## Task 22 — Production routing

Use the tested rules and bounded cascade for live selection. The trained alternative tied the latest rules replay while using more tokens. Use existing guarded planning and a fresh attempt per tier to prevent cross-provider SQL or error sharing. Keep per-attempt metadata in the current tab instead of adding tables or exposing global history. The existing diagnostics summary retains final model and combined tokens.

## Task 23 — Local MCP tools

Use the official MCP Python SDK over stdio with a trusted client. A public SQL endpoint would need its own identity, access and quota controls. Keep the SDK optional outside development and reuse the existing reader guard. Return structured rows with decimal strings to avoid rounding. The server never needs provider or writer credentials.

## Task 23.1 — First-party MCP client

Keep the hosted executor as the default. Inject an MCP executor into the local agent so the browser API gains no new endpoint and the client reuses existing SQL checks and answer formatting. Run the synchronous planner in an AnyIO worker and send tool calls back to the session loop. Default to built-in metrics. Require an explicit Groq flag and disable cross-provider fallback in this command. Keep database failures separate from model errors.

## Task 24 — Local bounded function calling

Keep model-driven tool use opt-in and separate from production. The server validates each read and the model cannot replace validated SQL at execution. Return only metadata to the planner and calculate differences locally to limit exposure and avoid ungrounded numbers. Use deterministic sequences for reproducible protocol tests, and keep live provider evaluation separate.

## Task 24A — Diagnose Groq HTTP 400

Preserve native mode for diagnosis and provide an explicit JSON action mode. Reuse the same allowlist, limits and validation path. Avoid automatic retries on rejected requests because the cause may be persistent and the user has a limited free quota.

## Task 24B — Bounded local graph execution

Use an allowlisted count catalog and local arithmetic so the planner can express dependencies without supplying SQL. Two local MCP sessions avoid serializing all reads behind one server. Limit concurrency to two and suppress partial results on failure. Keep the experiment outside the web request path because session startup takes time and independent reads do not share a snapshot.

## Task 25 — Local adaptive MCP execution

Use a deterministic policy for the approved catalog of counts. The matched live trial favored a single SQL statement for compatible counts. A second model decision would add latency to a choice we can make from the plan and explicit execution instructions. Keep the public FastAPI route unchanged.

One count uses one reader. Multiple counts share one guarded statement by default. Explicit separate reads can use two sessions. Ordered reads and separate reads with only one session use one worker. Arithmetic waits for its inputs and stays local, so model-supplied calculation names never enter SQL. Separate reads may see different snapshots. No automatic rerouting on guard rejection or timeout.

See [the local guide](task25.md) for commands and limitations.

## Task 26 — Result-dependent regional analysis

Use the existing two-period metric templates and one MCP session. The selected region comes from the November ranking, so parallel prefetch would read unnecessary store data. A restricted question grammar keeps the local experiment reproducible without another model decision. The optional region filter accepts only the four snapshot regions. Reconcile both months before returning a drill-down. Keep reference fixtures independent of SQL and separate from the official evaluation. See [Task 26](task26.md).

## Task 26.1 — Bounded regional planning

Use one optional Groq JSON action to select the existing metric, monetary ranking and store count. Reuse Task 26 validation and reconcile all stores before ranking changes. A free-form SQL agent would make it harder to enforce the same periods and group checks. Reference answers are private local fixtures outside the official benchmark. See [the guide](task261.md).

## Task 26.2 — Investigate a regional decline

Reuse Task 26.1 for target selection. Keep the follow-up deterministic, combining counts, gross sales and returned value in one store query and computing weighted average order value locally. A second concurrent query groups by category. Joining these grains directly risks double-counting orders. Verify each view against the regional totals and independent CSVs. Show alternative breakdowns separately and avoid causal claims. See [the results and guide](task262.md).

## Task 26.3 — Grounded reporting

Use a deterministic offline template bound to the reviewed Task 26.2 snapshot. Free-form generation would add a model call and could change numbers or invent causal explanations. Keep the two financial breakdowns separate. Offer an optional guarded reader verification for reproducibility. See [the reporting guide](task263.md).

## Task 27 — Production workspace

Keep standard questions on the original Ask AI route. Use a separate analysis page and limited request schema so the experiments cannot become a public SQL console. In-memory MCP streams avoid launching child interpreters on Render Free. Store results only in the current page and let users choose whether to export them. Curated workflows use known plans and reserve model quota for custom requests. See [the guide](task27.md).

## Task 28 — One place to ask questions

Use a small intent gate in FastAPI and reuse the existing model router. A separate mode selector made users choose an implementation before asking a business question. An extra model call on every request would add latency and consume quota even for fixed answers. Keep the old analysis API for compatibility. The browser now uses the same /ask request, ownership and trace path for reports and answers.

Check the requested region before drilling down. Stop when the premise is false, disclose the default selection and clarify unsupported investigations. A constrained plan keeps the tool set private and allows the server to reconcile figures before presenting them. An open-ended agent cannot guarantee this for arbitrary metrics.

## Task 29 · Production feedback

Use one immutable vote per stored run and a private pending view in Neon. A unique run key and browser ownership check prevent replay and cross-browser submissions. Use the existing database owner session for review instead of creating a public admin endpoint without account authentication. Keep benchmark review and corrections separate. Feedback alone provides no evidence of correctness.

## Task 29.1 · Isolate the memory experiment

Use owner-selected synthetic examples with explicit concept matching and a one-example budget. Copying production reviews into prompts would expose untrusted text across browsers. A fixed catalog lets us inspect every prompt addition and revoke a selection without training. Run paired private replays with a single Groq model before considering any production change. Keep reference SQL and feedback content outside retrieval.

## Task 29.2 · Test when to withhold memory

Record the experimental arm independently of the selected example. Excluding unmatched questions would hide errors on similar requests. Repeat baseline prompts on controls to expose ordinary model variation. Use separate checkpoints for demo and owner-selected runs. Keep production unchanged pending live evidence.

## Task 29.3 · Restrict production memory to return delays

Enable only the owner-approved fixed demonstration on the tested Groq fast model. The two targeted pilots showed repeated recoveries for this pattern. We rejected automatic ingestion of reviews and broad prompt changes across providers because they would expose untrusted text or affect untested routes. Use the existing route reason and a fixed trace stage to show when a prompt includes the example. Preserve the unmodified prompt when disabled or unavailable.

## Task 30 · Pin a deterministic baseline

Use the existing isolated PostgreSQL test and the original 40-case rule report so pull requests can run without secrets, provider quota or private test data. Reject per-case regressions because net pass counts can hide a lost capability. Keep timing informational because hardware varies. Prefer browser-local comparisons and a labeled static snapshot over a public artifact proxy. Keep full model runs manual to preserve quota and distinguish provider availability from rule coverage.

## Task 31 · Show the evidence behind the answer

Use a reproducible local walkthrough with a verified decline and a counterexample. It demonstrates the dependency between reads and the early stop without model quota. Separate hosted page readiness from completed local queries. Label the historical single-model comparisons separately because they cannot establish the current router's accuracy. Keep the production UI unchanged after the responsive review.
