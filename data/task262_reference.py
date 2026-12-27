"""Independent store and category checks from the fixed retail CSVs."""

import json
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal

from data.task26_reference import ROOT, rows


def build():
    names = {r["region_id"]: r["name"] for r in rows("regions")}
    stores = {r["store_id"]: names[r["region_id"]] for r in rows("stores")}
    categories = {r["product_id"]: r["category"] for r in rows("products")}
    refunded = Counter()
    for r in rows("returns"):
        refunded[r["order_item_id"]] += int(r["quantity"])
    orders = {}
    counts = Counter()
    for r in rows("orders"):
        month = r["order_date"][:7]
        if r["status"] == "completed" and month in ("2026-10", "2026-11"):
            key = (r["store_id"], month)
            orders[r["order_id"]] = key
            counts[key] += 1
    gross, returns, net, groups = Counter(), Counter(), Counter(), Counter()
    for r in rows("order_items"):
        if r["order_id"] not in orders:
            continue
        key = orders[r["order_id"]]
        store, month = key
        unit = Decimal(r["unit_price"])
        sale = int(r["quantity"]) * unit
        refund = refunded[r["order_item_id"]] * unit
        gross[key] += sale
        returns[key] += refund
        net[stores[store], month] += sale - refund
        groups[stores[store], categories[r["product_id"]], month] += sale - refund
    region = min(
        names.values(), key=lambda n: (net[n, "2026-11"] - net[n, "2026-10"], n)
    )
    out = defaultdict(dict)
    for key, n in sorted(counts.items()):
        store, month = key
        if stores[store] != region:
            continue
        value = gross[key] - returns[key]
        out[store][month] = {
            "orders": n,
            "gross": f"{gross[key]:.2f}",
            "returns": f"{returns[key]:.2f}",
            "net": f"{value:.2f}",
            "aov": str((value / n).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        }
    return {
        "region": region,
        "stores": out,
        "categories": {
            c: {m: f"{groups[region, c, m]:.2f}" for m in ("2026-10", "2026-11")}
            for c in sorted(set(categories.values()))
        },
    }


if __name__ == "__main__":
    (ROOT / "api/task262-reference.json").write_text(
        json.dumps(build(), indent=2) + "\n"
    )
