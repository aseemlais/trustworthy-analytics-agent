"""Task 24B. Scripted evaluation or opt-in Groq planning."""

import argparse
import asyncio
import json
import os
from contextlib import AsyncExitStack
from functools import partial
from getpass import getpass
from time import perf_counter

import httpx

from app import llm, parallel
from check_mcp import READER, session

CASES = [
    (
        "Stores minus regions",
        ["stores", "regions"],
        [("gap", "subtract", "stores", "regions")],
        [40, 4, 36],
    ),
    (
        "Customers with a segment",
        ["customers", "missing_segment"],
        [("known", "subtract", "customers", "missing_segment")],
        [8000, 400, 7600],
    ),
    ("Orders and products", ["orders", "products"], [], [50000, 300]),
    (
        "Stores plus regions plus promotions",
        ["stores", "regions", "promotions"],
        [
            ("all_three", "add", "pair", "promotions"),
            ("pair", "add", "stores", "regions"),
        ],
        [40, 4, 30, 74, 44],
    ),
    (
        "Difference between two sums",
        ["products", "promotions", "stores", "regions"],
        [
            ("a", "add", "products", "promotions"),
            ("b", "add", "stores", "regions"),
            ("gap", "subtract", "a", "b"),
        ],
        [300, 30, 40, 4, 330, 44, 286],
    ),
]


async def benchmark(clients):
    for title, reads, ops, expected in CASES:
        plan = parallel.Plan(
            reads=reads,
            calculations=[
                dict(zip(("id", "op", "left", "right"), row, strict=True))
                for row in ops
            ],
        )
        report = await parallel.execute(plan, clients)
        keys = reads + [o[0] for o in ops]
        if report["values"] != dict(zip(keys, expected, strict=True)):
            raise RuntimeError("Answer mismatch")
        print(title, "PASS", json.dumps(report))


async def main(url, question, target):
    start = perf_counter()
    async with asyncio.timeout(60), AsyncExitStack() as stack:
        if target:
            http = await stack.enter_async_context(httpx.AsyncClient())
            choose = partial(llm.tool_turn, http, target, json_actions=True)
            plan, calls, tokens = await parallel.plan_question(question, choose)
            print("Planning calls", calls, "tokens", tokens)
            if not plan:
                print("Request declined or plan invalid. No reads.")
                return 1
            print(plan.model_dump_json())
        clients = []
        for _ in range(min(2, len(plan.reads)) if target else 2):
            client, schema = await stack.enter_async_context(session(url))
            if set(schema["tables"]) != set(parallel.sql_guard.COLUMNS):
                raise RuntimeError("Schema mismatch")
            clients.append(client)
        if target:
            print(json.dumps(await parallel.execute(plan, clients)))
        else:
            print("Scripted plans. Zero model calls and tokens.")
            await benchmark(clients)
    print("Total ms including sessions", round((perf_counter() - start) * 1000, 1))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groq", metavar="QUESTION")
    args = parser.parse_args()
    url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
    if not url:
        parser.error("Reader URL required")
    try:
        target = None
        if args.groq is not None:
            target = llm.Target(
                "groq",
                os.getenv("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b"),
                os.getenv("GROQ_API_KEY")
                or getpass("Free Groq key (hidden): ").strip(),
            )
        raise SystemExit(asyncio.run(main(url, args.groq, target)))
    except llm.ModelUnavailable as exc:
        parser.exit(1, exc.reason + "\n")
    except (ExceptionGroup, ValueError, TimeoutError, RuntimeError):
        parser.exit(1, "Stopped. Check reader, configuration and time budget.\n")
