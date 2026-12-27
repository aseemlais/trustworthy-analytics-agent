"""Investigate the October to November 2026 net revenue decline on the fixed snapshot."""

import argparse
import asyncio
import json
import os
from decimal import Decimal
from functools import partial
from getpass import getpass
from pathlib import Path

import httpx

from app import investigate as inv
from app import llm, planner261
from check_mcp import READER, session


async def main(groq):
    plan = inv.decline_plan()
    if groq:
        target = llm.Target(
            "groq",
            os.getenv("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b"),
            os.getenv("GROQ_API_KEY") or getpass("Free Groq key (hidden): ").strip(),
        )
        async with httpx.AsyncClient() as http:
            chosen, tokens = await planner261.plan_question(
                inv.QUESTION, partial(llm.tool_turn, http, target, json_actions=True)
            )
        print("Plan", chosen, "tokens", tokens)
        if chosen != plan:
            raise ValueError("Plan mismatch")
        plan = chosen
    url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
    async with session(url) as (a, _), session(url) as (b, _):
        result = await inv.investigate(plan, a, b)
    if not result:
        raise ValueError("No decline on expected snapshot")
    data, report = result
    fixture = Path(__file__).with_name("task262-reference.json")
    expected = json.loads(
        fixture.read_text(),
        object_hook=lambda d: {
            k: Decimal(v)
            if k in {"gross", "net", "returns", "aov", *inv.MONTHS}
            and isinstance(v, str)
            else v
            for k, v in d.items()
        },
    )
    if data != expected:
        raise ValueError("Reference mismatch")
    print(
        "PASS independent CSV checks. Sales = net revenue. November 2026 minus October 2026."
    )
    print(inv.explain(report))
    print(json.dumps(report, default=str, indent=2))
    print(
        "Order volume uses October average order value. Gross and return changes are an alternative breakdown. Causes remain unverified."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groq", action="store_true")
    try:
        asyncio.run(main(parser.parse_args().groq))
    except llm.ModelUnavailable as exc:
        parser.exit(1, exc.reason + "\n")
    except (ValueError, RuntimeError, ArithmeticError, ExceptionGroup, TimeoutError):
        parser.exit(1, "Stopped. Check plan, reader and snapshot. No partial report.\n")
