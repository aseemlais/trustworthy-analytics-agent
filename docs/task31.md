# Task 31 · Release validation and interview guide

[Live demo](https://trustworthy-retail.vercel.app/) · [Captioned walkthrough](Trustworthy-demo.mp4) · [Architecture and setup](../README.md) · [CI](https://github.com/aseemlais/trustworthy-analytics-agent/actions/workflows/ci.yml)

## A 30-second introduction

“I built a retail analytics agent that turns questions into read-only PostgreSQL queries and verifiable reports. It can challenge the premise of a question. If someone asks why sales fell, it checks whether they actually fell before drilling into stores and categories. I separated intent detection, model selection and execution so I can explain each decision and test it independently.”

## A two-minute demo

1. **Start simple.** Ask “How many stores are there?” Show the 40-store answer and expand **Why this route?** A built-in query needs zero model tokens.
2. **Show an investigation.** Ask “Where did sales fall most, and what changed?” Open the execution plan. The first read selects South. The second ranks stores. Two independent reads check the financial details and categories. Sales here means net revenue, comparing November with October 2026.
3. **Explain the evidence.** South lost ₹3,482,478.10. Completed orders fell from 1,021 to 619, while average order value rose from ₹8,842.71 to ₹8,959.49. Stores 11 and 12 together lost 405 orders while the other stores gained three. The data supports a volume explanation. A closure would require independent operational evidence.
4. **Challenge an assumption.** Ask “Why did sales decline in West?” The first read shows a ₹535,094.10 increase. The agent stops. Ask “Explain the sales decline in March” to demonstrate clarification.
5. **Show observability.** Open Control Room in the same browser and inspect the steps. Router shows the recent route decisions in this tab. Evaluations shows historical benchmark results. A successful request in Control Room can still have incorrect SQL.
6. **Optional live-model example.** Ask “Count returns received more than 13 days after the original order.” Check the route for the approved demonstration and inspect the date subtraction and threshold. This step depends on live credentials and quota. The recorded walkthrough uses built-in plans.

## Walk through the investigation

```mermaid
flowchart TD
  Q[Question about a sales decline] --> A[Compare monthly revenue by region]
  A --> B{Did the selected region decline?}
  B -->|No| C[Report the observed change and stop]
  B -->|Yes| D[Rank stores in the selected region]
  D --> E[Read store financials]
  D --> F[Read category totals]
  E --> G[Reconcile both months]
  F --> G
  G -->|Checks pass| H[Show decomposition and evidence]
  G -->|Checks fail| J[Withhold unverified report]
```

The volume component uses October's unrounded average order value. The basket component uses November's order count. Their sum equals the change in net revenue. Store and category views each explain the same total. Adding those views together would double count revenue.

## Interview questions

**Why use a model router?** The historical 20B pipeline was faster on average. The 120B pipeline passed more cases overall. Rules use observable signals such as estimated tables, ranking and time comparisons. A fast attempt can escalate on a detected planning problem. A temporary provider failure may use Gemini on the ordinary route. A rejected query stays blocked.

**Why keep rules after trying supervised learning?** The paired training study showed that both models often succeeded or failed together. Only a smaller set distinguished the tiers. We explored balanced logistic regression and tree models with grouped cross-validation. Offline replay estimates a first choice. It cannot prove a better live cascade. Rules remain inspectable. A contextual bandit would need more reliable outcomes and an evaluation plan for exploration.

**How do FastAPI and MCP fit together?** FastAPI is the public application boundary. Specialized workflows use private, in-process MCP tools. Trusted local clients can also use stdio. Ordinary SQL uses the guarded reader directly. A single SQL query usually suits compatible counts. Independent reads can overlap. A drill-down waits for the region before looking up its stores.

**What does a benchmark pass establish?** Answerable cases compare rows against reference SQL on the same dataset, with a 0.01 numeric tolerance and ordered comparison when specified. Clarification and refusal cases check behavior. Different SQL can coincide on one snapshot. Test variations of the data and inspect joins, dates and aggregation before claiming general correctness.

**Does feedback retrain the model?** No. A browser can rate its own stored run. The owner reviews it privately. A separate pilot tests synthetic examples before approval. Only the approved return-delay pattern is eligible for the configured fast route. This is selective few-shot prompting. Model weights stay fixed. The Review Queue handles benchmark files separately.

**What would you improve next?** Extend supported periods with reconciliation tests, add fresh unseen cases for model selection and measure end-to-end latency under concurrency. The demo covers one English-language synthetic retail dataset. Free-tier cold starts and rate limits affect latency. The bounded investigator cannot establish arbitrary causes.

## Release evidence

The application under test was commit 581dc17. Task 31 adds documentation and demonstration media. No production settings, model policies, database permissions or scoring rules changed.

| Check | Observed result |
| --- | --- |
| Hosted application | Vercel returned HTTP 200 for Ask AI, Control Room, Router, Evaluations and Review Queue. GET /api/ask returned ready=true. |
| Hosted query submission | Unverified in this run. The browser network tunnel failed and the Vercel fetch connector supports GET only. Readiness alone cannot verify a database result. |
| Local full stack | Production Next.js build, FastAPI and fresh PostgreSQL with the benchmark data and migrations 009, 011 and 029. Seven answers and one expected clarification across eight prompts. |
| Browser review | Checked pages at 390 and 1,280 pixels. No page-level horizontal overflow observed. The former Analysis route redirected to Ask AI. A positive rating saved to the disposable database. |
| Engineering checks | 393 Python tests passed including isolated PostgreSQL. Ruff lint and formatting, web lint, TypeScript and the production build passed. |
| Demo | 39-second captioned local walkthrough. Playback is edited for pacing. Use the benchmark reports for latency. |

The eight local prompts covered South, North, West, the leading region and store, combined counts, the November overview, store count and an unsupported March investigation. No new model benchmark was run. The recording shows historical model measurements in Evaluations.

Before presenting publicly, check the store count and the South report on the hosted site. Keep the video available if the free services are waking up. Rotate any previously shared credentials if this is still pending and update the dependent service privately.
