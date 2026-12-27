"""Rebuild private Task 26 fixtures from the generated CSVs without SQL."""

import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rows(table):
    with (ROOT / "data/generated/benchmark" / (table + ".csv")).open(
        encoding="utf8"
    ) as f:
        yield from csv.DictReader(f)


def build(*, movements=False):
    regions = {r["region_id"]: r["name"] for r in rows("regions")}
    stores = {int(r["store_id"]): regions[r["region_id"]] for r in rows("stores")}
    costs = {r["product_id"]: Decimal(r["unit_cost"]) for r in rows("products")}
    orders = {
        r["order_id"]: (int(r["store_id"]), r["order_date"][5:7])
        for r in rows("orders")
        if r["status"] == "completed" and "2026-10" <= r["order_date"] < "2026-12"
    }
    returns = Counter()
    for r in rows("returns"):
        returns[r["order_item_id"]] += int(r["quantity"])
    totals = Counter()
    for r in rows("order_items"):
        if r["order_id"] not in orders:
            continue
        store, month = orders[r["order_id"]]
        units = int(r["quantity"])
        kept = units - returns[r["order_item_id"]]
        price = Decimal(r["unit_price"])
        for key in (store, stores[store]):
            totals["gross sales", key, month] += units * price
            totals["net revenue", key, month] += kept * price
            totals["gross margin", key, month] += kept * (
                price - costs[r["product_id"]]
            )
    out = {}

    def item(metric, dimension, key):
        old, new = (totals[metric, key, m] for m in ("10", "11"))
        return {
            dimension: key,
            "october": f"{old:.2f}",
            "november": f"{new:.2f}",
            "change": f"{new - old:.2f}",
        }

    for metric in ("net revenue", "gross sales", "gross margin"):

        def ranked(keys, metric=metric):
            return sorted(keys, key=lambda key: (-totals[metric, key, "11"], key))

        names = ranked(regions.values())
        leader = names[0]
        store = ranked([s for s in stores if stores[s] == leader])[0]
        q = f"Rank regions by {metric} in November 2026 versus October 2026"
        out[q] = {
            "metric": metric,
            "year": 2026,
            "regions": [item(metric, "region", n) for n in names],
        }
        out[q + " and show the top store in the leading region"] = {
            **out[q],
            "top_store": {"region": leader, **item(metric, "store_id", store)},
        }
        if movements:
            for direction, sign in (("decline", 1), ("increase", -1)):

                def moved(keys, dimension, sign=sign, metric=metric):
                    changes = {
                        k: sign * (totals[metric, k, "11"] - totals[metric, k, "10"])
                        for k in keys
                    }
                    return [
                        item(metric, dimension, k)
                        for k in sorted(keys, key=lambda k: (changes[k], k))
                        if changes[k] < 0
                    ]

                selected = moved(names, "region")
                if selected:
                    name = selected[0]["region"]
                    out[metric + " " + direction] = {
                        "regions": selected,
                        "store_region": name,
                        "stores": moved(
                            [k for k in stores if stores[k] == name], "store_id"
                        )[:3],
                    }
    return out


if __name__ == "__main__":
    (ROOT / "api/task26-reference.json").write_text(
        json.dumps(build(), indent=2) + "\n"
    )


def verify_planner_cases():
    reference = build(movements=True)
    for item in json.loads((ROOT / "api/task261.json").read_text()):
        plan = item["plan"]
        metric = plan["metric"]
        if plan["ranking"] == "november":
            q = f"Rank regions by {metric} in November 2026 versus October 2026"
            expected = {"regions": reference[q]["regions"], "stores": []}
            if plan["stores"]:
                store = reference[q + " and show the top store in the leading region"][
                    "top_store"
                ].copy()
                expected["store_region"] = store.pop("region")
                expected["stores"] = [store]
        else:
            expected = reference[metric + " " + plan["ranking"]]
        if expected != item["expected"]:
            raise ValueError("Fixture mismatch")
