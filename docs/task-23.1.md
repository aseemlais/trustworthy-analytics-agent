# Task 23.1 — Ask retail questions through MCP

The local command is an MCP client. It starts the bundled server over stdio, checks the tool list and compares the server schema and metric definitions with the agent's. The agent validates each plan locally, requests an MCP preview, then sends the same original SQL for independent server validation and read-only execution. The client formats returned cells locally.

## Windows quick start

Extract the archive to Downloads/Task 23.1, keeping the api directory immediately inside. Use Git Bash.

```bash
cd "$HOME/Downloads/Task 23.1/api"
export UV_LINK_MODE=copy
uv run --frozen --no-dev --extra mcp python ask_mcp.py
```

The copy setting suppresses the optional hardlink warning. Enter the retail_reader URL at the hidden prompt unless RETAIL_READER_DATABASE_URL is already set. Use a rotated credential if the old URL was shared. No editor plugin, provider key or separate server command is required.

The demo asks for the store count and sales by region last month. With the original dataset expect 40 stores and four regional rows. Sales means net revenue, and last month is November 2026. Expect local routing and zero LLM tokens. A local route still runs SQL through MCP. Decimal values are strings to preserve precision.

## Ask one question

```bash
uv run --frozen --no-dev --extra mcp python ask_mcp.py "Show gross sales by region last month"
```

Without a flag only built-in metrics are accepted. To allow Groq planning for other synthetic questions use

```bash
uv run --frozen --no-dev --extra mcp python ask_mcp.py --groq "How many customers have a NULL segment?"
```

The client reads GROQ_API_KEY or prompts privately. Groq receives the question and schema guidance, never reader credentials or returned rows. The default tiers are GPT-OSS-20B and GPT-OSS-120B with eligible escalation. Gemini is disabled here. Provider quota applies. Use synthetic questions only, since terminal history can retain command arguments.

## Checks and limits

A failed schema check stops the session. A rejected preview prevents execution of that statement. The server enforces the retail reader, 500-row cap and five-second SQL timeout. If connection fails, rerun check_mcp.py --reader with the same uv options. SQL execution alone does not prove that the requested metric was interpreted correctly.

Tests cover the real stdio demo against temporary PostgreSQL, refusal before execution and simulated Groq planning. The hosted website retains its existing direct database path. This local CLI does not publish runs to Control Room or Langfuse.
