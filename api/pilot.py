"""Private, resumable provider check. Run one free-tier provider at a time."""

import argparse
import json
import os
import re
import time
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path

import httpx
import psycopg

import evaluate
from app import agent, llm, sql_guard

IDS = ("q002", "q004", "q001", "q019", "q024")


def assess(case, plan, reference):
    if plan.status != "answerable" or case["type"] != "answerable":
        return "match" if plan.status == case["type"] else "classification_mismatch"
    try:
        sql_guard.validate_sql(plan.sql, require_retail=True)
        rows = sql_guard.execute_sql(plan.sql)
    except sql_guard.UnsafeQuery:
        return "guard_rejected"
    except (psycopg.ProgrammingError, psycopg.DataError):
        return "sql_error"
    return (
        "match"
        if evaluate.matches(reference, rows, case["order_matters"])
        else "row_mismatch"
    )


def run(client, provider, model, key, path):
    state = {"provider": provider, "model": model, "results": [], "interruptions": []}
    if path.exists():
        state = json.loads(path.read_text())
        if state["model"] != model or state["provider"] != provider:
            raise SystemExit("Different model. Use a fresh extraction.")
    done = {r["id"] for r in state["results"]}
    if state.get("resume_after", 0) > time.time():
        raise SystemExit(
            f"Wait {int(state['resume_after'] - time.time()) + 1} seconds before resuming."
        )
    cases = {
        c["id"]: c
        for c in map(json.loads, evaluate.DATA.read_text().splitlines())
        if c["split"] == "dev"
    }
    pending = [cases[i] for i in IDS if i not in done]
    if pending:
        # Reuse reader validation without requesting any Groq credentials.
        evaluate.configure_reader()
    for case in pending:
        ref = sql_guard.execute_sql(case["gold_sql"]) if case.get("gold_sql") else None
        time.sleep(max(0, state.get("next_call", 0) - time.time()))
        plan, info = llm.pilot_call(
            client, provider, model, key, case["question"], agent.DEFINITIONS
        )
        state["next_call"] = time.time() + 6
        info["id"] = case["id"]
        info["valid_plan"] = plan is not None
        if plan:
            info["status"] = assess(case, plan, ref)
        pause = info["status"] in {"http_error", "network_error", "timeout"}
        if pause:
            state["resume_after"] = time.time() + max(
                info.get("retry_after") or 0, 60 if info.get("http") == 429 else 6
            )
        state["interruptions" if pause else "results"].append(info)
        state["remaining"] = len(IDS) - len(state["results"])
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(path)
        print(info["id"], info.get("http", "-"), info["status"], info["ms"], "ms")
        if pause:
            break
    print(path, "Remaining", len(IDS) - len(state["results"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=["nvidia", "gemini", "nvidia-check"])
    provider = parser.parse_args().provider
    warnings.simplefilter("error", GetPassWarning)
    key = getpass(f"{provider} free-tier API key (hidden): ").strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise SystemExit("Check the API key.")
    with httpx.Client(timeout=90, follow_redirects=False) as client:
        if provider == "gemini":
            models = [
                m
                for m in llm.lite_models(client, key)
                if re.fullmatch(r"gemini-[a-z0-9.-]+", m)
            ]
            if not models:
                raise SystemExit(
                    "No Flash Lite model found. Check your project's model list."
                )
            for i, m in enumerate(models, 1):
                print(i, m)
            choice = input(
                "Select the number for your free 3.5 Flash Lite model (Enter to exit): "
            ).strip()
            if choice not in map(str, range(1, len(models) + 1)):
                return
            model = models[int(choice) - 1]
        else:
            model = os.environ["NVIDIA_MODEL"].strip()
            if not re.fullmatch(r"nvidia/nemotron[a-z0-9.-]+", model):
                raise SystemExit("Check NVIDIA_MODEL.")
            if provider == "nvidia-check":
                report = llm.nvidia_check(client, model, key)
                report["model"] = model
                Path("pilot-nvidia-check.json").write_text(json.dumps(report, indent=2))
                print(
                    "Saved pilot-nvidia-check.json",
                    {k: v for k, v in report.items() if k != "related"},
                )
                return
        print("Testing", model)
        run(client, provider, model, key, Path(f"pilot-{provider}.json"))


if __name__ == "__main__":
    try:
        main()
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        psycopg.Error,
        PermissionError,
        TimeoutError,
        GetPassWarning,
        EOFError,
    ):
        raise SystemExit(
            "Check terminal privacy, reader connection, model configuration and provider access. No raw errors displayed."
        ) from None
