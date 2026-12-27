"""Run the private regional analysis or its fixed snapshot checks."""

import argparse
import asyncio
import json
import os
from getpass import getpass
from pathlib import Path

from app.analysis26 import analyze, parse
from check_mcp import READER, session


async def main(url, question):
    async with session(url) as (client, _):
        if question:
            print(json.dumps(await analyze(question, client), default=str, indent=2))
            return
        cases = json.loads(
            Path(__file__).with_name("task26-reference.json").read_text()
        )
        for q, expected in cases.items():
            result = await analyze(q, client)
            trace = result.pop("trace")
            if json.loads(json.dumps(result, default=str)) != expected:
                raise RuntimeError("Snapshot mismatch")
            print("PASS", q, trace)
        print(len(cases), "checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?")
    args = parser.parse_args()
    if args.question is not None:
        try:
            parse(args.question)
        except ValueError:
            parser.error("Use the regional ranking format in the guide.")
    try:
        asyncio.run(
            main(
                os.getenv(READER) or getpass("Reader URL (hidden): ").strip(),
                args.question,
            )
        )
    except (ExceptionGroup, ValueError, RuntimeError, TimeoutError):
        parser.exit(
            1,
            "Stopped. Check the reader, snapshot and query validation. No partial answer.\n",
        )
