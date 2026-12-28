"""Follow the largest regional decline with two independent guarded reads."""

import asyncio
from decimal import ROUND_HALF_UP, Decimal
from time import perf_counter

from app import analysis26 as base
from app import metrics, planner261

MONTHS = ("2026-10", "2026-11")
QUESTION = "Which region had the largest sales decline and which three stores contributed most to that decline?"


def decline_plan():
    return planner261.Plan(metric="net revenue", ranking="decline", stores=3)


def store_sql(region):
    if region not in base.REGIONS:
        raise ValueError("Unknown region")
    return f"""WITH refunds AS (
    SELECT order_item_id,sum(quantity) AS qty FROM returns GROUP BY order_item_id)
    SELECT o.store_id AS store_id,
      CASE WHEN o.order_date < DATE '2026-11-01' THEN '2026-10' ELSE '2026-11' END AS sale_month,
      {metrics.METRICS["completed orders"]} AS completed_count,
      {metrics.METRICS["gross sales"]} AS gross,
      {metrics.TOTALS["returned value at paid prices"]} AS refunded
    FROM orders o JOIN stores s USING(store_id) JOIN regions r USING(region_id)
    JOIN order_items i USING(order_id) LEFT JOIN refunds f USING(order_item_id)
    WHERE o.status='completed' AND r.name='{region}'
    AND o.order_date >= DATE '2026-10-01' AND o.order_date < DATE '2026-12-01'
    GROUP BY o.store_id, sale_month"""


def money(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def summary(rows):
    n = sum(r["orders"] for r in rows)
    gross = sum(r["gross"] for r in rows)
    returns = sum(r["returns"] for r in rows)
    net = gross - returns
    return {
        "orders": n,
        "gross": gross,
        "returns": returns,
        "net": net,
        "aov": money(net / n),
    }


def reconcile(region, stores, financial, categories):
    by_id = {str(row["store_id"]): {} for row in stores}
    for r in financial:
        key, month, n = str(r["store_id"]), r["sale_month"], r["completed_count"]
        if (
            key not in by_id
            or month not in MONTHS
            or month in by_id[key]
            or type(n) is not int
            or n < 1
        ):
            raise ValueError("Invalid store period")
        gross, refund = Decimal(r["gross"]), Decimal(r["refunded"])
        if not 0 <= refund <= gross:
            raise ValueError("Invalid return")
        by_id[key][month] = summary([{"orders": n, "gross": gross, "returns": refund}])
    groups = {}
    for row in categories:
        name = row["category"]
        if not isinstance(name, str) or not name or name in groups:
            raise ValueError("Bad category")
        groups[name] = {m: Decimal(row[f"period_{i}"]) for i, m in enumerate(MONTHS, 1)}
    totals = {}
    for month, label in zip(MONTHS, ("october", "november"), strict=True):
        for row in stores:
            entry = by_id[str(row["store_id"])].get(month)
            if not entry or entry["net"] != row[label]:
                raise ValueError("Store mismatch")
        totals[month] = summary([s[month] for s in by_id.values()])
        if (
            not groups
            or totals[month]["net"] != region[label]
            or sum(g[month] for g in groups.values()) != region[label]
        ):
            raise ValueError("Region mismatch")
    return {"region": region["region"], "stores": by_id, "categories": groups}, totals


def findings(data, totals):
    first, last = MONTHS
    a, b = totals[first], totals[last]
    delta = b["net"] - a["net"]
    # Hold October's unrounded AOV constant, then attribute the residual to AOV.
    volume = money((b["orders"] - a["orders"]) * a["net"] / a["orders"])

    def ranked(groups):
        return dict(sorted(groups.items(), key=lambda item: (item[1], item[0])))

    stores = ranked(
        {k: v[last]["net"] - v[first]["net"] for k, v in data["stores"].items()}
    )
    categories = ranked({k: v[last] - v[first] for k, v in data["categories"].items()})
    return {
        "monthly_totals": totals,
        "net_change": delta,
        "order_volume_component": volume,
        "aov_component": delta - volume,
        "gross_change": b["gross"] - a["gross"],
        "return_offset": a["returns"] - b["returns"],
        "store_changes": stores,
        "category_changes": categories,
    }


async def investigate(plan, first, second, *, region_name=None):
    if plan != decline_plan() or first is second:
        raise ValueError("Invalid investigation")
    start = perf_counter()
    async with asyncio.timeout(35):
        regions = base.rank(await base.fetch(first, plan.metric), "region")
        declines = planner261.ordered(regions, "region", plan.ranking)
        if region_name:
            declines = [r for r in declines if r["region"] == region_name]
            if not declines:
                actual = next(r for r in regions if r["region"] == region_name)
                return None, {
                    "region": region_name,
                    "actual": actual,
                    "trace": {
                        "reads": 1,
                        "steps": ["rank_regions", "check_decline"],
                        "execution_ms": round((perf_counter() - start) * 1000, 1),
                    },
                }
        if not declines:
            return None
        region = declines[0]
        name = region["region"]
        stores = base.rank(await base.fetch(first, plan.metric, name), "store_id")
        category_sql = metrics.comparison_sql(
            f"compare net revenue by category {base.PERIODS}", region=name
        )
        async with asyncio.TaskGroup() as group:
            amounts = group.create_task(base.guarded_rows(first, store_sql(name)))
            categories = group.create_task(base.guarded_rows(second, category_sql))
        data, totals = reconcile(region, stores, amounts.result(), categories.result())
        report = findings(data, totals)
        report["region"] = name
        report["largest_store_declines"] = {
            str(s["store_id"]): data["stores"][str(s["store_id"])]
            for s in planner261.ordered(stores, "store_id", "decline")[: plan.stores]
        }
        report["trace"] = {
            "reads": 4,
            "steps": [
                "rank_regions",
                "read_stores",
                "parallel_store_financials_and_categories",
                "reconcile",
            ],
            "execution_ms": round((perf_counter() - start) * 1000, 1),
        }
        return data, report


def explain(report):
    """Describe reconciled changes without guessing the operational cause."""
    old, new = (report["monthly_totals"][month] for month in MONTHS)
    lines = [
        f"{report['region']} net revenue changed by {report['net_change']:+,.2f}.",
        f"Completed orders went from {old['orders']:,} to {new['orders']:,}. Average order value went from {old['aov']:,.2f} to {new['aov']:,.2f}.",
    ]
    top = list(report["largest_store_declines"].items())[:2]
    if top:
        ids = ", ".join(k for k, _ in top)
        pair = sum(v[MONTHS[1]]["orders"] - v[MONTHS[0]]["orders"] for _, v in top)
        lines.append(
            f"Order change for store IDs {ids} combined was {pair:+,}. All other stores together changed by {new['orders'] - old['orders'] - pair:+,}."
        )
    category = next(iter(report["category_changes"]))
    lines.append(
        f"The largest category decline was {category} ({report['category_changes'][category]:+,.2f})."
    )
    return " ".join(lines)
