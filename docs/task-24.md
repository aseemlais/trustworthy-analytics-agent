# Task 24 — Local model-driven tool calling

## Purpose

Test whether a model can choose a sequence of actions for a retail question. The hosted application and Task 23 MCP server are unchanged. The pilot works with the synthetic training database and a local stdio session. No public endpoint is added.

## Run in Git Bash

Extract the ZIP into Downloads/Task 24 so api is directly under that folder.

```bash
cd "$HOME/Downloads/Task 24/api"
export UV_LINK_MODE=copy
uv run --frozen --no-dev --extra mcp python task24.py
```

Enter the retail_reader URL at the hidden prompt. The demo uses scripted tool choices against the real reader and consumes no model tokens. It checks 40 stores, 400 customers with NULL segment, 40 stores minus 4 regions and a blocked write. Those expectations apply to the original synthetic dataset.

To test the model choosing tools, run one question first.

```bash
uv run --frozen --no-dev --extra mcp python task24.py --groq "Count stores and regions separately. How many more stores than regions are there?"
```

Enter the reader URL and a free Groq key privately. Existing RETAIL_READER_DATABASE_URL and GROQ_API_KEY values skip their prompts. ROUTER_STRONG_MODEL overrides the default openai/gpt-oss-120b. Only use synthetic questions. The question is visible in shell history. Keep keys and connection strings out of chat.

## How to read the output

For the intended two-query solution look for status ok, two results containing 40 and 4, and difference 36. A one-query answer can be numerically right without demonstrating two separate actions. Review the steps as well as the numbers. A successful tool call cannot certify business correctness.

The scripted experiment passed four checks on temporary PostgreSQL. The real model can choose differently. HTTP 429 means stop and respect retry_after if supplied. Each retry of the command starts a new session. No automatic provider retries occur. For connection issues run the included check_mcp.py --reader using the same uv options.

## Tool contracts and limits

| Function | What the application permits |
|---|---|
| retail_schema | Reveal the already verified eight-table schema and business definitions once |
| validate_retail_sql | Check one original SELECT locally and require the same normalized preview from MCP |
| run_retail_sql | Accept no arguments. Execute only the pending SQL, revalidated by MCP under the retail_reader role |
| finish | Return actual local result sets after at least one successful read |
| difference | Compute first minus second locally for two single numeric cells |
| refuse | Stop for unsafe, ambiguous or out-of-scope requests |

The first three functions use MCP capabilities. The last three are local controls. The client advertises only actions valid at the current step. Unknown actions, repeated queries, SQL rejections and reader errors stop execution. One malformed JSON or field-set error may be corrected. No parallel calls. At most two reads and seven model turns with 1,024 completion tokens per turn. The loop timeout is 60 seconds after MCP initialization. The server still caps each read at 500 rows and sets a five-second statement timeout.

Groq sees the question, authorized schema guidance, its previous calls including proposed SQL and limited metadata such as row counts. No database result rows, reader credentials or raw database exceptions enter the model messages. Keep the displayed results private. Since rows remain local, the model cannot directly reason about individual returned values. This pilot supports local arithmetic and ordered result sets, with no free-form model-generated final answer.

## Task 24A — Sequential calls and HTTP 400

The live loop requests one action per Groq turn. It waits for each tool result before requesting another action. The standard comparison uses six sequential decisions. A successful database read followed by HTTP 400 means the next model request failed. The existing status alone cannot identify the reason. Token totals cover only successful model responses processed by the client.

Native mode now reports a safe error category, failed turn and offered tools on provider errors. No raw provider messages, keys or failed generations are printed. If native calling fails, try the following compatibility mode once.

```bash
uv run --frozen --no-dev --extra mcp python task24.py --json-actions --groq "Count stores and regions separately. How many more stores than regions are there?"
```

Here Groq chooses a function and arguments in a JSON object. The same local controller checks each choice. Database calls still use MCP. This tests model-directed sequencing independently of native function-call formatting. A new command starts from scratch. Avoid repeated retries on HTTP 400.
