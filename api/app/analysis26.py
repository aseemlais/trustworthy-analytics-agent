"""Local two-period retail analysis with an optional dependent store query."""

import asyncio
import re
from decimal import Decimal
from time import perf_counter

from app import metrics, sql_guard

REGIONS = {"East", "West", "North", "South"}
PERIODS = "from 2026-10-01 to before 2026-11-01 and 2026-11-01 to before 2026-12-01"
REQUEST = re.compile(
    r"rank regions by (net revenue|sales|gross sales|gross margin) in november 2026 (?:versus|vs|compared with) october 2026( and show the top store in the leading region)?[.?]?"
)


def parse(question):
    match = REQUEST.fullmatch(" ".join(question.lower().split()))
    if not match:
        raise ValueError("Unsupported request")
    metric, detail = match.groups()
    return ("net revenue" if metric == "sales" else metric), bool(detail)


async def fetch(client, metric, region=None):
    dimension = "region" if region is None else "store id"
    sql = metrics.comparison_sql(
        f"compare {metric} by {dimension} {PERIODS}", region=region
    )
    if not sql:
        raise ValueError("No template")
    return await guarded_rows(client, sql)


async def guarded_rows(client, sql):
    normal = sql_guard.validate_sql(sql, require_retail=True)
    args = {"sql": sql}
    preview = await client.call_tool("validate_retail_sql", args)
    if preview.isError or preview.structuredContent["normalized_sql"] != normal:
        raise ValueError("Guard mismatch")
    result = await client.call_tool("run_retail_sql", args)
    if result.isError or result.structuredContent["at_row_cap"]:
        raise RuntimeError("Incomplete query")
    return result.structuredContent["rows"]


def rank(rows, dimension):
    seen = set()
    ranked = []
    for row in rows:
        key = row[dimension]
        valid = (
            key in REGIONS if dimension == "region" else type(key) is int and key > 0
        )
        if not valid or key in seen:
            raise ValueError("Unexpected group")
        seen.add(key)
        amounts = [row[k] for k in ("period_1", "period_2")]
        if not all(
            isinstance(v, str) and re.fullmatch(r"-?\d{1,18}(?:\.\d{1,2})?", v)
            for v in amounts
        ):
            raise ValueError("Missing or invalid amount")
        old, new = map(Decimal, amounts)
        ranked.append(
            {dimension: key, "october": old, "november": new, "change": new - old}
        )
    if not ranked or (dimension == "region" and seen != REGIONS):
        raise ValueError("Incomplete groups")
    return sorted(ranked, key=lambda r: (-r["november"], r[dimension]))


async def analyze(question, client):
    metric, detail = parse(question)
    start = perf_counter()
    async with asyncio.timeout(25):
        regions = rank(await fetch(client, metric), "region")
        answer = {"metric": metric, "year": 2026, "regions": regions}
        steps = ["compare_months", "rank_by_november"]
        if detail:
            winner = regions[0]
            stores = rank(await fetch(client, metric, winner["region"]), "store_id")
            for month in ("october", "november"):
                if sum(r[month] for r in stores) != winner[month]:
                    raise ValueError("Totals disagree")
            answer["top_store"] = {"region": winner["region"], **stores[0]}
            steps.extend(
                ["read_leading_region_stores", "verify_both_totals", "rank_stores"]
            )
    return {
        **answer,
        "trace": {
            "steps": steps,
            "reads": 1 + int(detail),
            "execution_ms": round((perf_counter() - start) * 1000, 1),
        },
    }
