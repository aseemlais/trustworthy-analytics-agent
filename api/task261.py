"""Task 26.1. Run scripted checks or opt into Groq JSON planning."""

import argparse
import asyncio
import json
import os
from functools import partial
from getpass import getpass
from pathlib import Path

import httpx

from app import llm
from app.planner261 import Plan, execute, plan_question, prepare
from check_mcp import READER, session


def cases():
    return json.loads(Path(__file__).with_name("task261.json").read_text())


async def main(args):
    items = [{"question": args.question}] if args.question else cases()
    for item in items:
        prepare(item["question"])
    url = os.getenv(READER) or getpass("Reader URL (hidden): ").strip()
    choose = None
    async with httpx.AsyncClient() as http, session(url) as (client, _):
        if args.groq:
            target = llm.Target(
                "groq",
                os.getenv("ROUTER_STRONG_MODEL", "openai/gpt-oss-120b"),
                os.getenv("GROQ_API_KEY")
                or getpass("Free Groq key (hidden): ").strip(),
            )
            choose = partial(llm.tool_turn, http, target, json_actions=True)
        passed = 0
        for i, item in enumerate(items):
            print(item["question"], flush=True)
            if choose:
                if i:
                    await asyncio.sleep(8)
                plan, tokens = await plan_question(item["question"], choose)
            else:
                plan, tokens = Plan.model_validate(item["plan"]), 0
            print("Plan", plan, "tokens", tokens)
            if plan is None or ("plan" in item and plan.model_dump() != item["plan"]):
                print("Declined or unexpected plan. Skipped read.")
                continue
            data, trace = await execute(plan, client)
            if "expected" in item:
                if json.loads(json.dumps(data, default=str)) != item["expected"]:
                    print("FAIL result mismatch")
                    continue
                print("PASS", trace)
            else:
                print(
                    json.dumps(
                        {
                            "period": "November 2026 vs October 2026",
                            "plan": plan.model_dump(),
                            **data,
                            "trace": trace,
                        },
                        default=str,
                        indent=2,
                    )
                )
            passed += 1
    if not args.question:
        print(passed, "of", len(items), "checks passed")
    return int(passed != len(items))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groq", action="store_true")
    parser.add_argument("question", nargs="?")
    args = parser.parse_args()
    if args.question is not None and (not args.groq or not args.question.strip()):
        parser.error("Use --groq with a nonempty synthetic question")
    try:
        raise SystemExit(asyncio.run(main(args)))
    except llm.ModelUnavailable as exc:
        parser.exit(1, f"{exc.reason} retry after {exc.wait or 'provider cooldown'}\n")
    except ValueError:
        parser.exit(
            1,
            "Unsupported scope or failed validation. Check dates, metric and direction.\n",
        )
    except (ExceptionGroup, RuntimeError, TimeoutError):
        parser.exit(1, "Stopped. Check reader or provider.\n")
