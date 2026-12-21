# Task 18.5 — Development diagnostics

The 84% Task 18 benchmark remains frozen. The development split contained eight result mismatches, four answerable processing errors, two clarification errors and two unsafe requests marked out of scope. No test questions are included in this replay.

## Findings

The existing route sent all four non-answerable cases to the provider. The opt-in local policy now distinguishes schema changes, unresolved city geography and unspecified customer value rankings. The four cases matched the expected statuses offline. They were selected from known misses and cannot establish a new accuracy rate.

The twelve reference queries reproduced their saved results on the isolated benchmark reader. Four mismatches involve missing customer segments. In a controlled check, replacing SQL NULL with a display label changed the score on all four. This demonstrates a possible failure mechanism. The original agent queries were not recorded, so historical root causes remain unconfirmed.

## Private replay

Extract Task18.5-private.zip once. Open Git Bash in the folder containing api and run

```sh
cd api
uv run --frozen python diagnose.py
```

The supplied checkpoint includes the four offline results. The runner selects the original GPT-OSS-120B model, asks for the Neon retail_reader URL and Groq key if absent, checks the reference SQL and runs the remaining cases with the experimental policy. Each question can trigger up to three provider calls. No model is given the reference query or expected results. The existing read-only guard, timeout and scoring rules remain active.

Keep the same folder. If a provider or database interruption occurs, wait for availability and run the same command again. The checkpoint retains prior attempts and skips completed outcomes, including errors. At zero remaining, return only api/diagnostics-dev.json privately. It includes synthetic benchmark rows, SQL and answers. Do not publish it. No website action is needed.

Each replay records the prior status, new result, reference, candidate SQL, safe repair hints, stage timing and answer. Never execute candidate SQL directly. This is a diagnostic sample using the revised policy. Differences may reflect model variability. Do not merge these outcomes into Task 18 or tune on the test set.
