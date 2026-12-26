"""Exercise the real local MCP protocol. Reader credentials are optional."""

import argparse
import asyncio
import os
import sys
from contextlib import asynccontextmanager
from getpass import getpass
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

READER = "RETAIL_READER_DATABASE_URL"
COUNT = "SELECT COUNT(*) AS n FROM orders"


@asynccontextmanager
async def session(url=None):
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server"],
        cwd=str(Path(__file__).parent.resolve()),
        env={READER: url} if url else {},
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = (await client.list_tools()).tools
        if {t.name for t in tools} != {
            "retail_schema",
            "validate_retail_sql",
            "run_retail_sql",
        } or not all(t.annotations.readOnlyHint for t in tools):
            raise RuntimeError("Unexpected MCP tools")
        schema = await client.call_tool("retail_schema", {})
        if schema.isError or len(schema.structuredContent["tables"]) != 8:
            raise RuntimeError("Schema check failed")
        yield client, schema.structuredContent


async def check(url=None):
    async with session(url) as (client, _):
        preview = await client.call_tool("validate_retail_sql", {"sql": COUNT})
        if (
            preview.isError
            or "LIMIT 500" not in preview.structuredContent["normalized_sql"]
        ):
            raise RuntimeError("Missing guard limit")
        for sql in [
            "SELECT 1",
            "SELECT * FROM app.runs",
            "SELECT * FROM orders; SELECT * FROM stores",
        ]:
            rejected = await client.call_tool("run_retail_sql", {"sql": sql})
            if not rejected.isError or "Rejected" not in rejected.content[0].text:
                raise RuntimeError("Expected a guard rejection")
        result = await client.call_tool("run_retail_sql", {"sql": COUNT})
        if not url:
            if not result.isError:
                raise RuntimeError("Unexpected reader access")
            return None
        if result.isError:
            raise RuntimeError("Reader check failed")
        return result.structuredContent["rows"][0]["n"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", action="store_true")
    args = parser.parse_args()
    url = None
    if args.reader:
        url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
        if not url:
            parser.error("Reader URL required")
    count = asyncio.run(asyncio.wait_for(check(url), timeout=45))
    print("MCP checks passed.", f"{count:,} orders." if url else "Offline mode.")
