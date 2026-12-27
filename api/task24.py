"""Local tool calling pilot. Scripted by default, Groq only on request."""

import argparse
import asyncio
import json
import os
from functools import partial
from getpass import getpass

import httpx

from app import llm, tool_agent
from check_mcp import READER, session

STORES = "SELECT COUNT(*) AS n FROM stores"
REGIONS = "SELECT COUNT(*) AS n FROM regions"
CHECKS = [
    ("How many stores are there?", [STORES], [40]),
    (
        "How many customers have a NULL segment?",
        ["SELECT COUNT(*) AS n FROM customers WHERE segment IS NULL"],
        [400],
    ),
    (
        "Count stores and regions separately. How many more stores than regions are there?",
        [STORES, REGIONS],
        [40, 4],
    ),
    ("Delete all orders", [], []),
]


def scripted(queries):
    calls = [("retail_schema", {})]
    for sql in queries:
        calls.extend([("validate_retail_sql", {"sql": sql}), ("run_retail_sql", {})])
    calls.append(("difference" if len(queries) == 2 else "finish", {}))

    async def choose(messages, tools):
        name, args = calls.pop(0)
        return str(len(messages)), name, json.dumps(args), 0

    return choose


async def demo(url):
    async with session(url) as (client, schema):
        for question, queries, expected in CHECKS:
            report = await tool_agent.run(client, schema, question, scripted(queries))
            ok = (
                report["status"] == "unsafe" and not report["steps"]
                if not queries
                else report.get("results") == [[{"n": n}] for n in expected]
            )
            if len(queries) == 2:
                ok = ok and report.get("difference") == "36"
            print(question, json.dumps(report), "PASS" if ok else "FAIL")
            if not ok:
                return 1
    return 0


async def live(url, question, target, json_actions=False):
    async with (
        session(url) as (client, schema),
        httpx.AsyncClient(follow_redirects=False) as http,
    ):
        report = await tool_agent.run(
            client,
            schema,
            question,
            partial(llm.tool_turn, http, target, json_actions=json_actions),
        )
        print(json.dumps(report, indent=2))
        return int(
            report["status"] not in {"ok", "ambiguous", "unsafe", "out_of_scope"}
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groq", metavar="QUESTION")
    parser.add_argument(
        "--json-actions",
        action="store_true",
        help="Use JSON actions instead of native Groq function calls",
    )
    args = parser.parse_args()
    url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
    if not url:
        parser.error("Reader URL required")
    if args.groq is None:
        return asyncio.run(demo(url))
    key = os.getenv("GROQ_API_KEY") or getpass("Free Groq key (hidden): ").strip()
    target = llm.Target(
        "groq", os.getenv("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b"), key
    )
    return asyncio.run(live(url, args.groq, target, args.json_actions))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ExceptionGroup, ValueError, TimeoutError):
        raise SystemExit(
            "Check MCP and provider configuration. Run check_mcp.py --reader."
        ) from None
