"""Ask the local retail agent through a private MCP stdio session."""

import argparse
import asyncio
import json
import os
from functools import partial
from getpass import getpass

import anyio

from app import agent, live, sql_guard
from app.metrics import metric_sql
from check_mcp import READER, session

DEMO = ("How many stores are there?", "What were sales by region last month?")


async def query(client, sql):
    args = {"sql": sql}
    preview = await client.call_tool("validate_retail_sql", args)
    if preview.isError or not preview.structuredContent.get("normalized_sql"):
        raise sql_guard.UnsafeQuery("MCP validation rejected the query")
    # The server qualifies the original SQL itself on both calls.
    result = await client.call_tool("run_retail_sql", args)
    if result.isError:
        raise PermissionError("MCP reader failed")
    return result.structuredContent["rows"]


async def answer(client, question, *, groq=False):
    if not question.strip() or len(question) > 500:
        raise ValueError("Use a question of 1 to 500 characters")
    if not groq and not metric_sql(question):
        raise ValueError("Use a built-in metric or explicitly enable --groq.")

    # Keep the MCP event loop responsive while the synchronous agent plans.
    def execute(sql):
        return anyio.from_thread.run(query, client, sql)

    ask = live.ask if groq else agent.ask
    return await anyio.to_thread.run_sync(partial(ask, question, execute=execute))


async def run(url, questions, groq):
    async with session(url) as (client, schema):
        if (
            schema["tables"] != {k: v.split() for k, v in sql_guard.COLUMNS.items()}
            or schema["definitions"] != agent.DEFINITIONS
        ):
            raise RuntimeError("Schema or definition mismatch")
        print("MCP connected. Retail schema and definitions verified.")
        for question in questions:
            result = await answer(client, question, groq=groq)
            print(question)
            print(
                json.dumps(
                    {
                        "status": result.status,
                        "route": [s.tier for s in result.routing] or ["local"],
                        "answer": result.answer,
                        "rows": result.rows,
                        "tokens": result.tokens,
                    },
                    indent=2,
                )
            )
            if result.status in {"error", "timeout", "unavailable"}:
                return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?")
    parser.add_argument(
        "--groq",
        action="store_true",
        help="Allow Groq planning for questions outside built-in metrics",
    )
    args = parser.parse_args()
    questions = DEMO if args.question is None else (args.question,)
    for q in questions:
        if not q.strip() or len(q) > 500:
            parser.error("Use 1 to 500 characters")
        if not args.groq and not metric_sql(q):
            parser.error("Use a built-in metric or explicitly enable --groq.")
    url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
    if not url:
        parser.error("Reader URL required")
    if args.groq:
        os.environ.pop("ROUTER_FALLBACK_MODEL", None)
        os.environ.setdefault("ROUTER_FAST_MODEL", "openai/gpt-oss-20b")
        os.environ.setdefault("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b")
        if not os.getenv("GROQ_API_KEY"):
            os.environ["GROQ_API_KEY"] = getpass("Groq key (hidden): ").strip()
        if not all(
            live.configured("groq", name)
            for name in ("ROUTER_FAST_MODEL", "ROUTER_STRONG_MODEL")
        ):
            parser.error("Check Groq configuration")
    try:
        return asyncio.run(run(url, questions, args.groq))
    except (ExceptionGroup, RuntimeError, TimeoutError):
        parser.exit(1, "MCP session failed. Run check_mcp.py --reader to diagnose.\n")


if __name__ == "__main__":
    raise SystemExit(main())
