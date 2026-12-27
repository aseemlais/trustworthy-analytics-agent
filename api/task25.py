"""Task 25. Scripted evaluation or opt-in Groq planning."""

import argparse
import asyncio
import json
import os
from contextlib import AsyncExitStack
from functools import partial
from getpass import getpass
from time import perf_counter

import httpx

from app import hybrid, llm, parallel
from check_mcp import READER, session

REF = {
    "stores": 40,
    "regions": 4,
    "customers": 8000,
    "missing_segment": 400,
    "products": 300,
    "orders": 50000,
    "order_items": 120000,
    "returns": 6000,
    "promotions": 30,
}
CASES = [
    "stores regions -36",
    "customers missing_segment -7600",
    "products promotions -270",
    "orders customers -42000",
    "order_items orders -70000",
    "orders returns",
    "customers stores",
    "order_items returns",
    "stores products",
    "regions promotions",
    "customers orders returns",
    "stores regions products",
    "orders order_items returns",
    "customers missing_segment orders",
    "products promotions order_items",
    "stores regions products promotions",
    "customers orders order_items returns",
    "stores customers orders products",
    "regions stores customers missing_segment",
    "orders returns products promotions",
]


def case(line):
    names = line.split()
    ops = []
    expected = {}
    if names[-1].startswith("-"):
        expected["gap"] = -int(names.pop())
        ops = [{"id": "gap", "op": "subtract", "left": names[0], "right": names[1]}]
    expected.update({n: REF[n] for n in names})
    q = "Count " + ", ".join(
        n.replace("_", " ") if n != "missing_segment" else "customers with NULL segment"
        for n in names
    )
    if ops:
        q += " and subtract the second count from the first"
    return q + ".", parallel.Plan(reads=names, calculations=ops), expected


def log_event(event):
    with open("task25.jsonl", "a", encoding="utf8") as out:
        print(json.dumps(event), file=out)


async def benchmark(clients):
    scenarios = [(case(line), "combined") for line in CASES]
    for prefix, mode in [
        ("Use separate queries. ", "dag"),
        ("Run sequentially. ", "sequential"),
    ]:
        for line in (CASES[0], CASES[10], CASES[-1]):
            q, p, expected = case(line)
            scenarios.append(((prefix + q, p, expected), mode))
    scenarios.append((case("stores"), "single"))
    for (q, p, expected), mode in scenarios:
        result = await hybrid.execute(p, clients, q, trace=log_event)
        if result["values"] != expected or result["trace"]["strategy"] != mode:
            raise RuntimeError("Mismatch")
        print("PASS", mode, q, result["trace"]["execution_ms"], "ms")
    print(len(scenarios), "checks passed")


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
        for _ in range(1 if target and hybrid.strategy(plan, question) != "dag" else 2):
            client, schema = await stack.enter_async_context(session(url))
            if set(schema["tables"]) != set(parallel.sql_guard.COLUMNS):
                raise RuntimeError("Schema mismatch")
            clients.append(client)
        if target:
            print(
                json.dumps(
                    await hybrid.execute(plan, clients, question, trace=log_event)
                )
            )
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
