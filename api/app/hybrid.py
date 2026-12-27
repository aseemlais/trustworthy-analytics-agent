"""Execution policy for the private retail MCP count planner."""

import asyncio
import re
from graphlib import TopologicalSorter
from time import perf_counter

from app import parallel


def strategy(plan, question="", capacity=2):
    if capacity < 1:
        raise ValueError("Reader required")
    if len(plan.reads) == 1:
        return "single"
    text = " ".join(question.casefold().split())
    if re.search(
        r"\b(sequentially|in sequence|one at a time|first\b.*\bthen|before|after|in order)\b",
        text,
    ):
        return "sequential"
    if re.search(
        r"\b(separate(?:ly)?|independent(?:ly)?|parallel|concurrently|do not combine|don't combine)\b",
        text,
    ):
        return "dag" if capacity >= 2 else "sequential"
    return "combined"


async def combined(plan, client):
    # Only catalog identifiers enter SQL. Model-defined arithmetic stays local.
    sql = "SELECT " + ", ".join(f"({parallel.CATALOG[n]}) AS {n}" for n in plan.reads)
    normal = parallel.sql_guard.validate_sql(sql, require_retail=True)
    args = {"sql": sql}
    preview = await client.call_tool("validate_retail_sql", args)
    if preview.isError or preview.structuredContent["normalized_sql"] != normal:
        raise ValueError("Validation failed")
    result = await client.call_tool("run_retail_sql", args)
    if result.isError:
        raise RuntimeError("Read failed")
    (row,) = result.structuredContent["rows"]
    if set(row) != set(plan.reads) or any(
        type(v) is not int or v < 0 for v in row.values()
    ):
        raise ValueError("Invalid counts")
    values = dict(row)
    ops = {op.id: op for op in plan.calculations}
    for node in TopologicalSorter(plan.graph()).static_order():
        if node in ops:
            op = ops[node]
            a, b = values[op.left], values[op.right]
            values[node] = a + b if op.op == "add" else a - b
    return {"values": values, "reads": 1, "peak_in_flight": 1}


async def execute(plan, clients, question="", *, trace=None):
    start = perf_counter()
    event = {"strategy": "unselected", "status": "error"}
    try:
        plan = parallel.Plan.model_validate(plan.model_dump())
        mode = strategy(plan, question, len(clients))
        event.update(
            strategy=mode, counts=len(plan.reads), calculations=len(plan.calculations)
        )
        async with asyncio.timeout(25):
            if mode == "combined":
                result = await combined(plan, clients[0])
            else:
                result = await parallel.execute(
                    plan, clients[: 2 if mode == "dag" else 1]
                )
        event.update(
            status="ok", reads=result["reads"], peak_in_flight=result["peak_in_flight"]
        )
        return {"values": result["values"], "trace": event}
    except TimeoutError:
        event["status"] = "timeout"
        raise
    finally:
        event["execution_ms"] = round((perf_counter() - start) * 1000, 1)
        if trace is not None:
            trace(event.copy())
