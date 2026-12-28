"""Bounded, private MCP sessions for the public analysis workspace."""

import asyncio
import os
import re
from functools import partial
from time import perf_counter
from typing import Literal

import httpx
from fastapi import HTTPException
from mcp.shared.memory import create_connected_server_and_client_session as session
from pydantic import BaseModel, ConfigDict, Field

from app import diagnostics, hybrid, investigate, llm, parallel, planner261
from app.mcp_server import server
from app.router import Rules
from app.routing_features import extract


class Analysis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    mode: Literal["investigate", "regional", "counts"]
    question: str = Field(default="", max_length=500)


# Curated requests remain usable even when model quota is exhausted.
REGIONAL = {
    "Which region led in net revenue and what was its top store?": (
        "net revenue",
        "november",
        1,
    ),
    "Compare gross margin across regions.": ("gross margin", "november", 0),
    "Where did gross sales increase the most and which three stores gained the most there?": (
        "gross sales",
        "increase",
        3,
    ),
    investigate.QUESTION: ("net revenue", "decline", 3),
}
COUNTS = [
    "Count stores and regions and subtract the second count from the first.",
    "Count stores and regions using separate queries.",
    "Count stores and regions sequentially.",
]
busy = asyncio.Lock()


async def plan(body):
    q = body.question
    if body.mode == "investigate":
        if q:
            raise ValueError
        return investigate.decline_plan(), None, 0
    if not q:
        raise ValueError
    if body.mode == "regional" and q in REGIONAL:
        m, r, n = REGIONAL[q]
        return planner261.Plan(metric=m, ranking=r, stores=n), None, 0
    if body.mode == "counts":
        match = re.fullmatch(
            r"(?:how many|count) ([a-z, ]+?)(?: do we have| are there)?[?.]?",
            q.casefold(),
        )
        if match:
            names = [
                value.replace(" ", "_")
                for value in re.split(r",\s*(?:and )?| and ", match[1])
            ]
            if len(names) >= 2 and set(names) <= parallel.CATALOG.keys():
                return parallel.Plan(reads=names, calculations=[]), None, 0
    if body.mode == "counts" and q in COUNTS:
        ops = (
            [
                {
                    "id": "difference",
                    "op": "subtract",
                    "left": "stores",
                    "right": "regions",
                }
            ]
            if q == COUNTS[0]
            else []
        )
        return parallel.Plan(reads=["stores", "regions"], calculations=ops), None, 0
    tier = Rules().decide(extract(q)).tier
    model = os.getenv("ROUTER_FAST_MODEL") if tier == "fast" else None
    target = llm.Target(
        "groq",
        (model or os.environ["ROUTER_STRONG_MODEL"]).strip(),
        os.environ["GROQ_API_KEY"].strip(),
    )
    async with httpx.AsyncClient() as http:
        choose = partial(llm.tool_turn, http, target, json_actions=True)
        if body.mode == "regional":
            chosen, tokens = await planner261.plan_question(q, choose)
        else:
            chosen, _, tokens = await parallel.plan_question(q, choose)
    if chosen is None:
        raise ValueError
    return chosen, target.model, tokens


class Evidence:
    """Keep SQL for the current response only. Never forward rows to the model."""

    def __init__(self, client, queries):
        self.client = client
        self.queries = queries

    async def call_tool(self, name, args):
        result = await self.client.call_tool(name, args)
        if name == "run_retail_sql" and not result.isError:
            self.queries.append(args["sql"])
        return result


async def execute(body, region_name=None):
    start = perf_counter()
    chosen, model, tokens = await plan(body)
    diagnostics.record("provider" if model else "route", "groq" if model else "local")
    queries = []
    async with session(server) as first, session(server) as second:
        a, b = Evidence(first, queries), Evidence(second, queries)
        if body.mode == "investigate":
            result = await investigate.investigate(
                chosen, a, b, region_name=region_name
            )
            if not result:
                raise RuntimeError
            _, data = result
            if "actual" in data:
                actual = data["actual"]
                summary = f"{region_name} did not decline. Net revenue changed by {actual['change']:+,.2f} INR. No store investigation was needed."
            else:
                summary = investigate.explain(data)
                if not region_name:
                    summary = "Showing the largest regional decline. " + summary
            trace = data.pop("trace")
        elif body.mode == "regional":
            data, trace = await planner261.execute(chosen, a)
            summary = {
                "november": "Regions ranked by November total",
                "increase": "Regions with the largest monetary increases",
                "decline": "Regions with the largest monetary declines",
            }[chosen.ranking]
            if not data["regions"]:
                summary = "No regions matched this direction of change."
        else:
            result = await hybrid.execute(chosen, [a, b], body.question)
            data = result["values"]
            trace = result["trace"]
            trace["steps"] = ["validate_plan", trace["strategy"]] + (
                ["calculate"] if chosen.calculations else []
            )
            summary = "Retail counts across the full dataset"
    diagnostics.record(trace.get("strategy", body.mode))
    return {
        "queries": queries,
        "mode": body.mode,
        "plan": chosen.model_dump(),
        "model": model,
        "tokens": tokens,
        "summary": summary,
        "data": data,
        "trace": trace,
        "elapsed_ms": round((perf_counter() - start) * 1000),
    }


async def run(body, region_name=None):
    if busy.locked():
        raise HTTPException(429, "Busy")
    async with busy:
        try:
            async with asyncio.timeout(45):
                return await execute(body, region_name)
        except ValueError:
            raise HTTPException(422, "Unsupported request or invalid plan") from None
        except llm.ModelUnavailable as exc:
            raise HTTPException(
                429 if "429" in exc.reason else 503, "Planner unavailable"
            ) from None
        except Exception:  # noqa: BLE001 - keep reader and tool details private
            raise HTTPException(503, "Could not verify results") from None
