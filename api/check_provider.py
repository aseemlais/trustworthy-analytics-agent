"""Optional one-case smoke test for the integrated local evaluation path."""

import argparse
import json
import os
import warnings
from getpass import GetPassWarning, getpass

import psycopg

import evaluate
from app import llm


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=llm.PROVIDERS)
    parser.add_argument("--no-thinking", action="store_true", help="NVIDIA only")
    args = parser.parse_args()
    warnings.simplefilter("error", GetPassWarning)
    prefix = args.provider.upper()
    model = os.getenv(prefix + "_MODEL")
    if not model:
        raise SystemExit(f"Set {prefix}_MODEL first.")
    print("Selected", args.provider, model)
    key = (
        os.getenv(prefix + "_API_KEY")
        or getpass(f"{prefix} API key (hidden): ").strip()
    )
    target = llm.Target.configured(
        args.provider, key=key, thinking=not args.no_thinking
    )
    evaluate.configure_reader()
    case = next(
        c
        for c in map(json.loads, evaluate.DATA.read_text().splitlines())
        if c["id"] == "q002" and c["split"] == "dev"
    )
    result = evaluate.evaluate([case], target=target)["results"][0]
    print(json.dumps(result, indent=2))
    if not result["passed"] or not result["requests"]:
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (
        GetPassWarning,
        EOFError,
        ValueError,
        psycopg.Error,
        TimeoutError,
        PermissionError,
    ):
        raise SystemExit(
            "Check model configuration, private terminal and reader connection."
        ) from None
