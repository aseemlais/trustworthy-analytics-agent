# Task 6.5 — Live setup and verification

**Completed.** The project owner's local terminal run confirmed direct Neon reader access to 50,000 orders. All five live questions passed using Groq's `openai/gpt-oss-120b`. Each answer matched the expected count.

The five questions used 2,957 tokens (591.4 per question). Reported agent latency totaled 6,827 ms and averaged 1,365.4 ms. These timings include SQL generation and database execution. They exclude the initial reader check.

These checks establish connectivity and correctness for five counts. Task 7 will assess broader accuracy, including more complex queries and refusals.

## Repeat the live check

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and open a fresh local terminal in the extracted folder containing check_live.py. In the repository this is the api directory.
2. In [Neon](https://console.neon.tech), select project raspy-violet-86700395 and branch production (br-flat-glade-bim0fc6x). Open Connect, choose neondb and retail_reader, disable connection pooling and copy the PostgreSQL URL with TLS. If no password is available, use the branch Roles page to set a password for retail_reader only. Resetting an existing password affects other clients. Never use neondb_owner.
3. Run `uv run --frozen python check_live.py`. Paste the URL at the hidden prompt. Expect 50,000 orders. The script checks the count and role. Verify the branch yourself in the console.
4. In [Groq Console](https://console.groq.com/keys), create a free-tier key for this project. Enter an active model ID supporting JSON Object mode, then paste the key at the hidden prompt. No credentials are written to disk by the script. It also supports preconfigured RETAIL_READER_DATABASE_URL, GROQ_MODEL and GROQ_API_KEY environment variables.
5. The script sends five synthetic questions through FastAPI's in-process HTTP client. Groq receives the questions, schema, definitions and any SQL needing repair. Calls use your API quota. Data rows stay local to the API. Each question must use the model, consume tokens and return one matching value in both rows and answer.

## Recorded live results

| Check | Verified count | Tokens | Latency (ms) |
| --- | ---: | ---: | ---: |
| Stores | 40 | 620 | 1562 |
| Customers with a NULL segment | 400 | 588 | 1266 |
| Cancelled orders | 5,055 | 590 | 1375 |
| Distinct product categories | 5 | 576 | 1187 |
| Promotions | 30 | 583 | 1437 |

Save the PASS/FAIL lines with tokens and latency. A reader failure occurs before Groq is called. For unavailable after reader success, check Groq key, JSON mode support, quota and network. Never share credentials or screenshots containing them. The prompts configure only this process. To run the API separately, supply all three variables through your server's secret settings.
