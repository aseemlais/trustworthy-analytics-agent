# Task 23 — Local retail MCP server

A trusted MCP client can discover retail tables, check SQL and request a read-only result. The client launches a Python child process over standard input and output. This adds no public URL or hosted service. The existing website continues to use its FastAPI agent and router. A client can use its own model, so review that client's data policy before sharing results.

## Quick start on Windows

1. Extract the ZIP to a folder named Task 23 under Downloads. Open that folder in VS Code. The api directory should be immediately inside it.
2. In Git Bash with uv available, run the following commands. The first check uses no credentials. The second prompts for the reader URL unless it is already set in your shell.

```bash
cd "$HOME/Downloads/Task 23/api"
uv run --frozen --no-dev --extra mcp python check_mcp.py
uv run --frozen --no-dev --extra mcp python check_mcp.py --reader
```

3. The original dataset should report 50,000 orders. Use only the retail_reader connection string, never the owner or writer. If a password has been shared in chat, rotate it and update any dependent services before reuse.
4. For VS Code with MCP support, copy docs/examples/mcp.vscode.json to .vscode/mcp.json at the folder root. Create the .vscode folder if needed. Merge the inputs and servers if a configuration already exists. Review the configuration and start trustworthy-retail from the MCP server list. Enter the URL in the masked prompt. Keep credentials out of files and chat.
5. Ask the client to discover the retail schema, validate a count of orders, then run the original query and report the count. Review tool calls before approval. Stop the local server from the same list.

## Tool contract

| Tool | Input | Result |
|---|---|---|
| retail_schema | None | Eight approved tables, columns, metric definitions and row cap |
| validate_retail_sql | sql string | Normalized preview with qualified tables and enforced limit. No database connection |
| run_retail_sql | sql string | Rows, row_count and at_row_cap. Dates and exact decimals use strings |

For either SQL tool use the same original input, for example `SELECT COUNT(*) AS n FROM orders`. The normalized preview is for inspection. The guard qualifies tables internally, so do not resubmit the qualified preview. Validation checks syntax and policy. It cannot guarantee business correctness or successful execution.

## Limits and failure handling

The server rechecks each query independently. Only one permitted SELECT reading retail data is eligible. The executor enforces the retail_reader role, a read-only transaction, a five-second statement timeout and a 500-row cap. A cap hit means additional rows may exist. Serialized row data over 500,000 characters is rejected. Reduce columns or aggregate when needed.

If discovery works but execution fails, check reader credentials, connectivity and the original query. Raw database errors are withheld. No Groq or Gemini key is needed by this server. MCP requests bypass the website's route history and browser controls. Keep this server local and connect only trusted clients.

## Verification

The automated client checks protocol initialization, tool discovery, schema size, limit insertion and rejection of system-independent constants, private app data and multiple statements. The PostgreSQL integration test launches the server against an isolated retail_reader and compares its order count with the generated dataset. The offline check also verifies that a missing reader cannot execute queries.
